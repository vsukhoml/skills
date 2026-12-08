# Control-plane hardening: cloud account, DNS and certificates, source repository

Everything else in this suite hardens the server. Three systems sit *above* the
server and bypass all of it. Whoever controls one of them does not need an
exploit:

| Control plane | What its owner can do without touching your host firewall or sshd |
| --- | --- |
| Cloud/provider account | Open the console (root shell), boot rescue mode, snapshot and download the disk, edit user-data, detach the provider firewall, reset the root password |
| DNS zone and registrar | Point the domain elsewhere, pass ACME validation and get a valid certificate, read mail (password resets), take over dangling subdomains |
| Source repository and CI | Push code that the release pipeline builds, signs with the genuine identity, and deploys |

Audit these with the user. `audit.sh` cannot see any of them, so list each one
under **Not assessed** until it has been checked.

## 1. Cloud / provider account

- **MFA on every human login,** hardware key or passkey where the provider
  offers it. The account's root or owner user is used for nothing day to day
  and has no API keys.
- **API tokens are scoped and expiring.** One token per tool (Terraform, DNS
  updater, backup job), limited to the project and to the verbs it needs.
  Read-only where possible. No account-wide token on a server or in CI: use
  OIDC federation from CI (see the supply-chain security guidance on CI/CD).
- **The instance's own role** (AWS instance profile, GCP service account, Azure
  managed identity) is the credential an SSRF or RCE inherits. Give it only
  the buckets, queues and secrets this host uses. No `*` actions, no IAM
  write, no access to the backup bucket's delete operations.
- **Object-store & snapshot public-access blocks (account-wide):** Enforce AWS
  S3 Block Public Access at the account level, GCS
  `storage.publicAccessPrevention = enforced` + uniform bucket-level access, and
  Azure `allowBlobPublicAccess = false`. Require TLS-only bucket policies
  (`aws:SecureTransport`) and VPC-endpoint scoping on internal buckets. Enable
  **EBS and RDS Snapshot Block Public Access** (`block-all-sharing`) and prune
  obsolete snapshots once retention expires so forgotten snapshots never leak
  rotated credentials.
- **Backups and snapshots live in a separate cloud account under `COMPLIANCE`
  WORM lock:** Same-account S3 Object Lock in `GOVERNANCE` mode and same-account
  customer KMS keys **fail against a compromised cloud admin** —
  `s3:BypassGovernanceRetention` deletes `GOVERNANCE` objects immediately, and
  `kms:ScheduleKeyDeletion` / `DisableKey` crypto-bricks every backup encrypted
  under that key in 7 days. Replicate backups to a dedicated vault account with
  **`COMPLIANCE`** Object Lock (or GCP Locked Retention / Azure Immutable WORM),
  independent KMS keys, SCPs denying `kms:ScheduleKeyDeletion`, and immediate
  alerts on `ScheduleKeyDeletion` or `DisableKey`.
- **Audit log on, digest-validated, and exported to WORM storage** (CloudTrail
  with `EnableLogFileValidation`, GCP Audit Logs, Azure Activity Log, or the
  provider's event log) in a separate log-archive account under `COMPLIANCE`
  Object Lock. Alert on `StopLogging`/`DeleteTrail`, KMS key disable/deletion,
  console login, firewall or security-group change, snapshot creation or share,
  new API key, and user-data change.
- **Console and rescue access is root.** Know who has it. Removing a person
  from `authorized_keys` does not remove their provider login.
- **Billing alert** as a cheap detector: cryptomining with stolen cloud keys
  shows up as cost before anything else.

Check (examples; use the provider's own equivalents):

```sh
aws iam get-account-summary --query 'SummaryMap.[AccountMFAEnabled,AccountAccessKeysPresent]'
aws s3control get-public-access-block --account-id "$(aws sts get-caller-identity --query Account --output text)"
aws ec2 get-snapshot-block-public-access-state
aws cloudtrail describe-trails --query 'trailList[].[Name,IsMultiRegionTrail,LogFileValidationEnabled,S3BucketName]'
aws ec2 describe-instances --query 'Reservations[].Instances[].[InstanceId,IamInstanceProfile.Arn,MetadataOptions.HttpTokens,MetadataOptions.HttpPutResponseHopLimit]'
gcloud compute instances list --format='table(name,serviceAccounts[].email,serviceAccounts[].scopes)'
gcloud resource-manager org-policies describe storage.publicAccessPrevention --organization=ORG_ID
az storage account list --query '[].[name,allowBlobPublicAccess,enableHttpsTrafficOnly,minimumTlsVersion]'
hcloud firewall list; hcloud server list -o columns=name,ipv4,ipv6     # is every server attached to a firewall?
```

## 2. DNS, registrar and certificates

- **Registrar account:** MFA, registrar lock (`clientTransferProhibited`), and
  a contact address that is not on the domain it protects.
- **DNS provider:** MFA, and API tokens scoped to one zone and to the record
  types needed.
- **ACME DNS-01 tokens on the server are zone-wide write access.** A web RCE
  that reads the proxy's DNS token can repoint the whole domain. Prefer
  HTTP-01 or TLS-ALPN-01 when the host is publicly reachable. If DNS-01 is
  required (wildcards, internal hosts), delegate `_acme-challenge` by CNAME to
  a separate throwaway zone and scope the token to that zone only.
- **CAA records** limit which CAs may issue, and with `accounturi` (RFC 8657)
  which ACME *account* may:
  ```
  example.com.  CAA 0 issue "letsencrypt.org; accounturi=https://acme-v02.api.letsencrypt.org/acme/acct/<id>"
  example.com.  CAA 0 issuewild ";"
  ```
  Then an attacker who hijacks a DNS record or an HTTP path still cannot get a
  certificate from another CA or account.
- **Certificate Transparency monitoring** (crt.sh feed, Cert Spotter, the
  CA's or CDN's CT alerts): an unexpected certificate for your name is the
  earliest sign of DNS or validation abuse.
- **Dangling records are subdomain takeover.** A CNAME or A record that still
  points at a released IP, deleted bucket, or removed SaaS tenant lets the
  next owner of that resource serve content, read cookies scoped to the
  parent domain, and pass ACME validation. Remove the DNS record *before*
  releasing the resource. Inventory:
  ```sh
  # every name in the zone, then what each resolves to and whether you still own the target
  dig +short AXFR example.com @<primary> 2>/dev/null || echo "export the zone from the DNS provider"
  for h in $(cat names.txt); do printf '%s -> %s\n' "$h" "$(dig +short "$h" | tr '\n' ' ')"; done
  ```
- **DNSSEC** where the registrar and DNS host both support it. It is required
  for SSHFP to mean anything (`references/ssh.md` §8).
- **Mail on the domain** (SPF, DKIM, DMARC `p=reject`) matters here because
  password resets for the registrar and cloud account arrive by mail.

## 3. Source repository and CI

The supply-chain security guidance covers what CI *runs*. This is about who
can change what CI builds. A signature proves which pipeline built an
artifact. It says nothing about whether the commit should have been built.

- **Organization:** require 2FA (passkeys or hardware keys for owners), SSO
  where available, and few owners. Review outside collaborators, deploy keys,
  installed GitHub Apps and OAuth grants.
- **Branch, tag, and push rulesets** on the default branch and on release tags
  (`v*`): pull request required, at least one review that the author cannot
  give themselves, no force-push, no deletion, no bypass for admins. On the
  branch and tag rulesets also enable **Require signed commits** and
  committer-email metadata restrictions. GitHub marks only GPG, SSH or S/MIME
  signatures from keys registered on the account as Verified, so use SSH or GPG
  signing keys there; Sigstore `gitsign` (keyless Fulcio) signatures are not
  shown as Verified, so that rule rejects them; if you sign with `gitsign`,
  verify in a required CI check (`gitsign verify`) instead. Add **push rulesets** that block secret file
  extensions (`.pem`, `.key`, `.p12`, `.pfx`, `.env`, `.kdbx`). Tag rules stop
  a stolen token from pushing `v9.9.9` straight into the release workflow.
- **Workflow permissions & fork-PR approval:** Set default `GITHUB_TOKEN`
  workflow permissions to **`read`**, set **`can_approve_pull_request_reviews =
  false`** (preventing compromised workflows from self-approving PRs), and
  require approval for fork-PR workflows from **`all_external_contributors`**
  (not only first-time contributors).
- **CODEOWNERS on the paths that grant power:** `.github/`, Dockerfiles,
  deploy scripts, lockfiles, IaC. A change to a workflow file is a change to
  what holds the secrets.
- **Tokens & org secret scanning:** fine-grained personal access tokens with an
  expiry and per-repository scope. No classic `repo`-scoped tokens. Prefer
  GitHub Apps or OIDC for automation. Enable secret scanning + push protection
  **and auto-enable both on all new repositories at the organization level**.
- **Protected environments** for release and deploy, with required reviewers
  and a tag pattern (see the GitHub Actions workflow hardening in the
  supply-chain security guidance).

Check:

```sh
gh api orgs/ORG --jq '{two_factor_requirement_enabled, default_repository_permission, secret_scanning_enabled_for_new_repositories, secret_scanning_push_protection_enabled_for_new_repositories}'
gh api repos/ORG/REPO/actions/permissions/workflow --jq '{default_workflow_permissions, can_approve_pull_request_reviews}'
gh api repos/ORG/REPO/actions/permissions/fork-pr-contributor-approval
gh api repos/ORG/REPO/rulesets --jq '.[] | {name, target, enforcement}'
gh api repos/ORG/REPO/keys --jq '.[] | {title, read_only, created_at}'          # deploy keys
gh api repos/ORG/REPO/collaborators --jq '.[] | {login, role_name}'
gh api repos/ORG/REPO/environments --jq '.environments[] | {name, protection_rules}'
scorecard --repo=github.com/ORG/REPO --show-details
```

## 4. People: joiners, movers, leavers

Access is granted in many places and has to be removed from all of them. Keep
one list per person of where they hold access, and run it on departure, on a
lost device, and on a suspected credential theft:

1. Cloud/provider account, registrar, DNS provider, CDN.
2. Git hosting organization, CI, package registries (npm, PyPI, container
   registry).
3. SSH: `authorized_keys` on every host or the principal list; add the key or
   certificate to the KRL (`references/ssh.md` §3).
4. VPN: remove the WireGuard peer or expire the Tailscale node key
   (`references/vpn-admin-plane.md`).
5. sudo and root-equivalent groups, DB admin roles, admin UI accounts.
6. Shared secrets the person could read: rotate them. A shared secret cannot
   be revoked for one person.

A shared account or a shared key makes steps 3 to 6 impossible to do for one
person, which is why `references/host.md` §3 requires one named account per human.

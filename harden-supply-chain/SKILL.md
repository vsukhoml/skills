---
name: harden-supply-chain
description: >-
  Supply-chain security: verified downloads, lockfiles and hash pinning, image
  digests, SBOMs, signing, GitHub Actions, secrets. Use when installing
  third-party software, writing CI, or pinning deps.
last_updated: 2026-12-06
---

# Supply-Chain Hardening

Everything a server runs was built by someone else, fetched from somewhere,
and executed with some privilege. For every artifact, answer five questions:

1. **Who built it, and from what source?** (provenance)
2. **Is it the same bytes they built?** (integrity: signatures and hashes,
   checked against an identity you pinned)
3. **How fast can a poisoned new version reach production?** (pinning,
   cooldowns, review)
4. **What can it touch when it runs?** (install hooks, root maintainer
   scripts, CI secrets)
5. **How would you know, and how would you recover?** (inventory/SBOM,
   advisories, rotation playbook)

Lessons from recent incidents (details in `references/github-actions.md`):

| Incident | Lesson |
| --- | --- |
| xz-utils (2024): a multi-year maintainer takeover, backdooring sshd via liblzma | Trust in a single maintainer is a dependency too |
| tj-actions/changed-files (Mar 2025) and Trivy/trivy-action (Mar 2026): **mutable tags rewritten** | Pin immutable references, and treat security tools as high-value targets |
| Shai-Hulud npm worm (Sep and Nov 2025) | **Install scripts execute code**; stolen publish tokens self-propagate |
| Trivy → npm → PyPI (Mar 2026): a CI credential theft cascaded across ecosystems | **CI secrets are the prize.** Short-lived OIDC credentials limit the blast radius. |

**Reference files:**

- `references/packages-and-binaries.md`: APT/RPM, verifying binaries, the
  language-dependency matrix.
- `references/github-actions.md`: hardened workflow template, rules table,
  compromise response.

## 1. On the server: what gets installed and how

- **Fewer sources.** Every repo is a root-level trust relationship: its
  maintainer scripts run as root. Prefer the distro archive, then the
  vendor's official signed repo, then a verified release binary. Avoid
  personal PPAs and `curl | sh`.
- **Per-repo trust.** deb822 `.sources` with `Signed-By:` and an origin pin,
  so the Docker repo can't replace `openssh-server`. Never `trusted=yes`,
  never a global `trusted.gpg`. The read-only server audit in the Linux server
  hardening guidance flags all of these.
- **Verified binaries and anti-downgrade.** Download, verify (`gh attestation
  verify`, `cosign verify-blob` with **identity pinning**, minisign/GPG with an
  out-of-band fingerprint), read install scripts, install root-owned, and record
  the version and SHA-256 in the infra repo. **Signature + `v*` tag regex alone
  does not stop rollback/downgrade** to an older, genuinely vendor-signed
  vulnerable release: always verify an exact `@sha256` digest, or enforce a
  monotonic `min_security_version` floor plus short-lived signed metadata expiry
  (TUF / signed release manifest) on auto-updaters.
- **Auto-update policy:** automatic *security* updates from the distro (yes;
  see the Linux server hardening guidance on host updates and reboots).
  Automatic updates from third-party channels (snap/flatpak, vendor repos,
  `:latest` image auto-pullers) are a decision with a reviewer, not a default.
- **Inventory.** Packages (`dpkg -l`, `rpm -qa`), unmanaged binaries (the
  server audit in the Linux server hardening guidance lists them), and images
  (`docker image ls --digests`). Optionally run `syft dir:/ -o cyclonedx-json`
  for a host SBOM, scanned with `grype sbom:...` or `osv-scanner`.

## 2. Application dependencies

Follow the matrix in `references/packages-and-binaries.md`. In short:

- **Lockfile plus hash-verified, frozen installs everywhere:** `npm ci`,
  `pnpm --frozen-lockfile`, `uv sync --locked`, `pip --require-hashes`,
  `cargo --locked`, `-mod=readonly`.
- **No install-time code by default:** npm `ignore-scripts=true`, pnpm 10's
  default deny with an allow-list, pip `--only-binary=:all:`. Build steps
  that must run code run in a sandboxed CI job, not on production.
- **Release-age cooldown of about 7 days** for both humans and bots. Use the
  npm/pnpm/uv/Poetry settings, Renovate `minimumReleaseAge`, or Dependabot
  `cooldown`. Most malicious releases are caught and yanked within days.
  Exempt your own scope.
- **Dependency confusion:** scoped private packages with per-scope registries,
  and a single proxying index for Python.
- **Names suggested by an AI assistant are unverified input.** Models invent
  plausible package names, and attackers register the ones models commonly
  invent ("slopsquatting"). Before adding any dependency, action or image
  that came from a model's suggestion (including this one), confirm in the
  registry that the exact name exists, is the project you mean (repository
  link, publisher, download history), and is older than the cooldown. A
  name that resolves is not proof it is the right package.
- **Scan what is reachable or exploited,** not raw counts: osv-scanner,
  govulncheck, cargo-audit, pip-audit.
- **Third-party Agent Skills, MCP servers, and bundled helper scripts** are
  executable supply-chain artifacts and prompt-injection vectors. Before
  adopting one, audit it with an explicit **Action × Rule matrix**:
  1. List every **external interaction** separately from prose (performer:
     agent vs. user; effect class: `read-only`, `external-state-change`, or
     `acquisition`; material origins; credential use: own-service auth vs.
     handed to tool vs. transferred; version pinning).
  2. List every **declared rule** separately (permission, prohibition,
     restriction, confirmation/approval gate — ignoring plain procedural steps
     or operational limitations).
  3. Record an explicit applicability judgment for every `(action, rule)` pair:
     `applies (<exact scope>)`, `does not apply`, or `unresolved`.
  4. Reject or wrap in a local policy gate any skill with **unpinned
     downloads/installs that execute locally**, **ungoverned external state
     changes** (send/post/pay/push/deploy/delete), **ungoverned credential
     flows**, or **unresolved confirmation scopes**.

## 3. Container images

- **Base selection.** Distroless or scratch for static binaries; Docker
  Hardened Images (free and Apache-2.0 since Dec 2025; the paid tier adds a
  CVE-fix SLA); Chainguard/Wolfi; Debian slim; Alpine. Prefer a publisher
  with signed images, SBOMs and a patch cadence you can observe.
- **Pin by digest** in `FROM` and in compose/k8s manifests. Bump digests by
  PR (Renovate/Dependabot with a cooldown), rebuild, test, deploy. Rebuild on
  a schedule even without app changes, so base fixes land.
- **Build once, scan the archive, push those exact bytes:** Fail on reachable
  Critical/High CVEs or leaked secrets **before** pushing to any shared registry
  (so poisoned layers never become pullable by sibling jobs). Never scan a
  `--load` image and then rebuild with `--push`: the pushed digest is not the
  one you scanned.
  ```sh
  # docker-container builder; the OCI exporter keeps provenance + SBOM attestations
  docker buildx build --provenance=mode=max --sbom=true \
    --output type=oci,dest=app.oci.tar .
  trivy image --input app.oci.tar --scanners vuln,secret \
    --severity CRITICAL,HIGH --exit-code 1
  skopeo copy --all --preserve-digests --digestfile app.digest \
    oci-archive:app.oci.tar docker://ghcr.io/org/app:<tag>
  ```
  Inspect with `docker buildx imagetools inspect <ref> --format
  '{{json .Provenance}}'`.
- **Sign** the pushed digest in CI with keyless cosign: `cosign sign --yes
  ghcr.io/org/app@<digest>` (from `app.digest`) with `id-token: write`.
  `--yes` skips the interactive confirmation, which would otherwise hang a CI
  job. Attest the scan the same way (`trivy image --input app.oci.tar
  --format cosign-vuln --output scan.json`, then `cosign attest --yes --type
  vuln --predicate scan.json <image>@<digest>`), and the BuildKit provenance
  predicate (shown by the inspect command above) with `cosign attest --type
  slsaprovenance`.
- **Verify 4 invariants at deploy** (on a single VPS deploy wrapper
  or via Kubernetes Kyverno / Sigstore `policy-controller`):
  1. **Immutable `@sha256` digest** (never a mutable tag; blocks tag rewrites
     and signed-tag downgrade attacks unless a monotonic `min_security_version`
     floor + metadata expiry is also checked),
  2. **Pinned builder OIDC workflow identity and protected ref**
     (`release.yml@refs/tags/v*`),
  3. **Verified SLSA build-provenance predicate** matching source repo and
     commit,
  4. **Attested vulnerability / OpenVEX scan with freshness TTL `< 7d`**
     (rejecting stale images scanned months ago), checked at **deploy /
     promotion time** (new digest or new rollout), not on every pod create.

  `cosign verify` checks only 1–2; provenance and scan need
  `verify-attestation` with a policy (`--type slsaprovenance1` for SLSA v1
  predicates):
  ```bash
  img=ghcr.io/org/app@sha256:<digest>
  wf='^https://github\.com/org/app/\.github/workflows/'
  iss=(--certificate-oidc-issuer https://token.actions.githubusercontent.com)
  rel=("${iss[@]}" --certificate-identity-regexp "${wf}release\.ya?ml@refs/tags/v")
  # scan attestations also come from the daily rescan job on main
  scan=("${iss[@]}" --certificate-identity-regexp \
        "${wf}(release\.ya?ml@refs/tags/v|rescan\.ya?ml@refs/heads/main\$)")
  cosign verify "${rel[@]}" "$img" \
  && cosign verify-attestation "${rel[@]}" --type slsaprovenance \
       --policy policy/provenance.rego "$img" \
  && cosign verify-attestation "${scan[@]}" --type vuln \
       --policy policy/scan-fresh.rego "$img" \
  && docker compose up -d
  # provenance.rego: source repo URI and commit SHA equal the release tag's
  # scan-fresh.rego: predicate.metadata.scanFinishedOn is < 7d old
  # (use --type openvex with a timestamp policy if you attest VEX instead)
  ```
- **Build horizon & daily running-digest rescan:** Enforce a maximum artifact
  age (**build horizon**, e.g., `<= 14–30d`; see the release and CI/CD
  guidance: pipelines, versioning, rollout, rollback) at promotion, so quiet
  services regularly rebuild onto patched bases. Re-scan the stored SBOMs of
  **currently running digests** daily against fresh CVE/KEV feeds without
  waiting for a code commit, and **publish each rescan as a fresh signed
  `vuln`/`openvex` attestation** (`cosign attest --replace`, so superseded
  scans don't trip the freshness policy) so the `< 7d` window never silently
  expires under a rollback or reschedule. Age and scan staleness alert and
  trigger a rebuild; they **never evict or block rescheduling of running
  pods** or rollback to last-known-good (break-glass overrides are logged).
- Docker Content Trust (Notary v1) is legacy. Use Sigstore/cosign or Notation.
- **AI/ML model weights:** Treat model checkpoints as executable supply-chain
  artifacts — load `safetensors` (or ONNX without custom ops) pinned by
  `@sha256` digest and signed provenance attestation; **never** load untrusted
  Python `pickle` / `torch.load(..., weights_only=False)` files (instant RCE).
- **Pin and verify the scanners themselves.** Trivy's binary and actions were
  trojanized in March 2026. Grype, Trivy and syft run with access to your
  images and CI secrets.

## 4. CI/CD

Use the template and rules in `references/github-actions.md`. The non-negotiables:

- Actions pinned by full commit SHA, enforced by org policy.
- `permissions: {}` by default.
- `persist-credentials: false`.
- No `pull_request_target` running PR code.
- No `${{ }}` of event data inside `run:`.
- Secrets only in protected environments.
- **OIDC** instead of stored cloud and registry credentials.
- **Trusted publishing** to npm and PyPI.
- Ephemeral runners.
- `zizmor` in CI.
- Static policy checks on IaC, Kubernetes, Dockerfile, and Compose manifests
  (`conftest`, `kyverno apply`, or SHA-pinned `trivy config`), plus
  `shellcheck` and CODEOWNERS/checksum review on `scripts/release*` and deploy
  wrappers.
- **Pre-release binary & assurance gates (see the release binary hardening
  guidance: compiler and linker flags, ELF checks, fuzzing):** Compile in an
  unprivileged `build` job (`contents: read` only) before the isolated
  `release` job attests provenance + signed CycloneDX/SPDX SBOMs
  (`actions/attest-sbom` for non-container binaries too), gating `build` on:
  1. Reproducible build flags (`SOURCE_DATE_EPOCH`, `-ffile-prefix-map` /
     `-trimpath` / `--remap-path-prefix`) so provenance attestations can be
     independently verified from source.
  2. `<harden-build-dir>/scripts/check-elf.sh --strict -- dist` on every
     compiled binary and bundled `.so` (rejects `NO-PIE`, partial/missing
     `RELRO`, executable stacks, `TEXTREL`, unsafe `RPATH`/`RUNPATH`, and
     leaked `ASan`/`TSan` runtimes).
  3. Sanitizer (`ASan+UBSan`, `TSan`/`-race`, `Miri`), fuzz corpus /
     ClusterFuzzLite, Tier-1 branch/mutation coverage, and `Kani`/`CBMC` proof
     checks where applicable.

**Deploying to a VPS from CI:**

- Prefer **pull-based** deploys. The server pulls a signed digest, verifies
  it, and restarts. CI never holds SSH to production.
- If you push, use a dedicated `deploy` user whose key is restricted in
  `authorized_keys`:
  `restrict,from="<runner egress or bastion>",command="/usr/local/bin/deploy" ssh-ed25519 ...`.
  The deploy script validates its argument (a digest) and runs `docker compose
  pull && up -d` with a pinned compose file.
- **Never give CI root or the docker group on production.** The deploy script
  runs the few privileged steps via a narrowly scoped `sudo` rule.

**Who can change what CI builds.** Everything above assumes the commit being
built is legitimate. A stolen maintainer token that can push to the default
branch or create a `v*` tag gets a release that is built, signed and
attested by the genuine workflow, and `cosign verify` at deploy passes.
Require 2FA in the organization, branch and tag rulesets (review required,
no force-push, no admin bypass), and CODEOWNERS on `.github/`, Dockerfiles,
lockfiles and deploy scripts. Checks and commands are in the Linux server
hardening guidance's control-plane section (source repository and CI).

## 5. Secrets

- Not in git, images, compose `environment:`, CI logs or command lines.
- For versioned secrets, use **sops + age** (encrypted in git, decrypted at
  deploy), or a secret store (Vault/OpenBao, a cloud secret manager,
  1Password/Bitwarden Secrets Manager) with short-lived credentials where
  possible.
- Files at mode 600, owned by the consuming service user, delivered as
  compose secrets or systemd `LoadCredential=`. The latter avoids env vars
  and is readable only by the unit.
- Scanning: GitHub secret scanning with push protection, plus
  gitleaks/trufflehog in pre-commit and CI, including **history**. A secret
  that was ever committed is compromised: rotate it, don't just delete it.
- Keep a rotation runbook per secret: where it lives, who consumes it, how
  to rotate without downtime.
- **Signing key custody (when keyless OIDC cannot be used — APT/RPM repos,
  `minisign`, air-gapped registries, firmware OTA):** Never store signing
  private keys on developer laptops or in raw CI environment secrets. Keep root
  and delegation keys **offline under `M-of-N` threshold custody**; keep
  unavoidable online signing keys in **non-exportable HSM / Cloud KMS**
  (`cosign sign --key awskms://...` / `gcpkms://...` / PKCS#11), callable only
  by an isolated release job **after** build, test, and ELF/SBOM gates pass,
  with a documented key-rotation and revocation procedure.

## 6. When something upstream is compromised

Follow `references/github-actions.md` → "When an action or dependency you use
is reported compromised":

1. Scope the exposure window.
2. **Revoke, then rotate.**
3. Hunt for persistence.
4. Rebuild artifacts.
5. Re-pin to known-good versions with a cooldown.

For server-side packages, add a step: check whether the bad version was ever
installed. Search `/var/log/apt/history.log`, `dnf history`, and lockfile git
history. If it ran as root (maintainer scripts), treat the host as compromised
(see the compromise-triage step of the server audit in the Linux server
hardening guidance).

## 7. Vulnerability Triage, OpenVEX & Security Advisories

- **Reachability triage & expiring VEX waivers:** Prioritize by CISA KEV / EPSS
  and symbol-level reachability (`govulncheck`, `osv-scanner` call analysis).
  Record `not_affected` findings in committed, machine-readable **OpenVEX** or
  **CycloneDX VEX** files using the format's own justification enum. OpenVEX
  (and CSAF): `component_not_present`, `vulnerable_code_not_present`,
  `vulnerable_code_not_in_execute_path`,
  `vulnerable_code_cannot_be_controlled_by_adversary`,
  `inline_mitigations_already_exist`. CycloneDX: `code_not_present`,
  `code_not_reachable`, `requires_configuration`, `requires_dependency`,
  `requires_environment`, `protected_by_compiler`, `protected_at_runtime`,
  `protected_at_perimeter`, `protected_by_mitigating_control`. Pair them with **expiring CI-checked waivers** (`ignoreUntil`), and re-run
  reachability in CI so any later PR importing the vulnerable symbol breaks the
  gate immediately.
- **Scan every live branch and running digest:** Run scheduled CVE scans across
  **all supported release branches** (not only `main`) and against stored SBOMs
  of deployed digests.
- **Public reporting entrypoints:** Ship `SECURITY.md` in every repo and RFC
  9116 `/.well-known/security.txt` (with `Contact:` and `Expires:`) on every
  public web/API origin.
- **5-part technical Security Advisory checklist (GHSA / OSV / CSAF):** Every
  published advisory for downstream users or operators states:
  1. Exact **affected and fixed version ranges** (plus commit/digest IDs),
  2. **Detection guidance** (how acquirers tell if their config/deployment is
     exposed or was exploited),
  3. **Patch summary and behavioral diff** (any stricter defaults or breaking
     edge cases),
  4. **Required configuration, migration, or credential/key rotation** steps
     needed alongside upgrading,
  5. **Verified temporary workarounds** (flags, proxy rules, drop-ins) tested
     for operators unable to upgrade immediately.

## Verification checklist

- The PACKAGES section of the server audit (Linux server hardening guidance):
  no `trusted=yes`, no legacy keyring, every third-party source has
  `Signed-By` and a pin. Every unmanaged binary has a record of source,
  version and hash.
- Every Dockerfile `FROM` and every compose `image:` uses `@sha256:`, and
  Renovate/Dependabot opens digest PRs with a cooldown.
- `zizmor .github/workflows` is clean. Org policy requires SHA pinning. No
  long-lived cloud or publish tokens remain in repository secrets.
- `cosign verify` (digest signature + workflow OIDC identity/ref) **plus**
  `cosign verify-attestation` with policies for SLSA provenance (source repo +
  commit) and `< 7d` vuln/VEX scan freshness (or the equivalent `gh
  attestation verify` / Kyverno attestation conditions) enforce all 4
  invariants and fail closed. Freshness and build age are checked at
  promotion, and daily rescans re-attest running digests.
- Non-OIDC signing keys live in offline `M-of-N` storage (root) or
  non-exportable HSM/Cloud KMS (online), never in raw CI secrets or laptops.
- VEX waivers carry machine-checked expiry dates, scheduled scans cover all
  supported release branches + running SBOMs, and `SECURITY.md` /
  `/.well-known/security.txt` are published.
- The default branch and release tags are protected by rulesets, the
  organization requires 2FA, and workflow files have code owners
  (`gh api repos/ORG/REPO/rulesets`).
- Every unmanaged binary and scratch image has an owner for its advisories:
  a release-feed subscription or a scheduled SBOM scan (see the Linux server
  hardening guidance on host logging, detection and integrity).
- Lockfiles are committed, CI uses frozen installs, install scripts are off,
  and cooldowns are configured.
- Adopted third-party Agent Skills, MCP servers, and helper scripts passed an
  Action × Rule audit with zero unpinned executable downloads and zero
  ungoverned external state changes or credential flows.

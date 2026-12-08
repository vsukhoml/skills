# Threat model: adversaries and scope

Part of the `harden` skill. `SKILL.md` picks priorities by *target* (Threat Model
Quick-Pick). This file checks coverage by *attacker*, and lists what the skill
does not assess.

## Adversaries (who you are defending against)

A host can be closed to scanners and wide open to the next row.

| Adversary | Starts with | Typical next move | Where the suite answers |
| --- | --- | --- | --- |
| Opportunistic scanner or bot | An IP address | Default creds, exposed DB or Docker API, known CVE | `references/audit.md` outside view, `references/firewall.md`, `references/services.md`, `references/ssh.md` |
| Attacker with code execution in the app | The app's UID, its network position, every secret it can read | Read credentials, reach metadata and internal services, fetch tools, pivot | `references/host.md` §6, `references/firewall.md` egress tiers, `references/docker.md` §4 and §5, `references/audit.md` attack paths |
| Malicious or compromised neighbor (same L2, VPC or bridge) | A private address | Unauthenticated internal services, plaintext sniffing | `references/services.md` rules 3 and 6, `references/firewall.md` |
| Thief of an admin credential or laptop | An SSH key, VPN peer key, or session | Log in as the admin, wait for sudo | `references/ssh.md` §3 and `references/vpn-admin-plane.md`, `references/host.md` §3 |
| Control-plane attacker | A cloud, DNS, registrar or Git account | Console, snapshot, certificate issuance, signed malicious release | `references/control-plane.md` |
| Supply-chain attacker | A dependency, action, image or installer you pull | Runs with your privileges at build or install time | supply-chain security guidance (verified downloads, lockfiles, signing, CI), release binary hardening guidance (compiler and linker flags, ELF checks, fuzzing) |
| Web attacker with an account | A login and the app's HTTP API | Other users' objects, SSRF, session and cache tricks | web-app security guidance (headers, CSP, CSRF, sessions) |
| Former insider | Access nobody removed | Uses it | `references/control-plane.md` §4 |
| Hostile content on the target | Text the agent reads | Steers the agent | `SKILL.md` Operator Safety |

State in the report which adversaries were considered and which were out of
scope. "Hardened" without that list means only the first row.

## Out of scope (say so; do not imply coverage)

These skills do not assess the following. If one is present, list it under
**Not assessed** with a pointer, not silence:

- **Kubernetes** (k3s, kubeadm, managed): API server, kubelet (10250), etcd,
  RBAC, admission policy, NetworkPolicy, NodePorts (which bypass the host
  input chain the same way Docker-published ports do), and CNI overlay ports
  (flannel VXLAN UDP 8472 must not be public). Use the CIS Kubernetes
  Benchmark (`kube-bench`) and the NSA/CISA Kubernetes Hardening Guide.
  `scripts/audit.sh` still shows the node's listeners and firewall.
- **Bare-metal boot chain and physical access:** firmware passwords, Secure
  Boot, measured boot, BMC/IPMI exposure, evil-maid. `references/host.md` covers only
  kernel lockdown and disk encryption.
- **Windows, macOS and BSD hosts,** network appliances, and hypervisor
  hardening (libvirt/Proxmox/ESXi) beyond what the audit script reports.
- **Application logic** beyond what the web-app security guidance and the
  release binary hardening guidance cover. A penetration test or code review
  is a different engagement.

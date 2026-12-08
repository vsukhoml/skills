# Host Baseline Hardening

Part of the `harden` skill. Read `SKILL.md` first: Operator Safety, the Change
Safety Protocol and the findings format there apply to everything below.

**Scope:** the operating system underneath everything else. SSH, firewall,
containers and data services each have their own skill. This one makes them
sit on a minimal, patched, sandboxed and observable OS. Follow the Change
Safety Protocol from `SKILL.md` for anything lockout-prone: PAM, sudoers, fstab,
kernel cmdline, MAC mode switches.

**Reference files** (copy, then edit the lines marked `[WORKLOAD]`):

- `assets/host/sysctl-hardening.conf` → `/etc/sysctl.d/90-hardening.conf`
- `assets/host/modprobe-hardening.conf` → `/etc/modprobe.d/90-hardening.conf`
- `assets/host/systemd-sandbox.conf` → per-unit drop-in via `systemctl edit`
- `assets/host/audit.rules` → `/etc/audit/rules.d/50-harden.rules`

**Baselines as cross-checks, not scripts.** CIS Benchmarks (L1/L2), DISA STIG,
OpenSCAP (`oscap xccdf eval --profile ...`), Ubuntu Pro `usg` and Lynis
(`lynis audit system`) are good at finding gaps. Applied blindly they break
things: CIS L2 on a Docker host, or a STIG that turns off IPv6 forwarding a
VPN needs. Use them to find gaps, then decide each item with this skill.

## 1. Minimize what is installed and running

The cheapest hardening is a smaller system: fewer packages, fewer CVEs, fewer
update reboots, less RAM.

- **Start minimal.** Use the provider's minimal or cloud image, and set
  `APT::Install-Recommends "false";` in `/etc/apt/apt.conf.d/90norecommends`.
  On RHEL-family, use `dnf --setopt=install_weak_deps=False`.
- **Inventory:**
  - `systemctl list-units --type=service --state=running`
  - `systemctl list-sockets` (socket units listen even while the service is "inactive")
  - `systemctl list-timers`
  - `ss -tulpn`
- **Usual suspects on servers.** Purge if unused, otherwise `systemctl mask --now`:

  | Service | Why it goes |
  | --- | --- |
  | `avahi-daemon` | mDNS on 5353 |
  | `cups`, `cups-browsed` | Printing. cups-browsed was the 2024 UDP 631 RCE chain. |
  | `rpcbind`, `nfs-*` | NFS/RPC on servers that don't use it |
  | `ModemManager`, `bluetooth`, `wpa_supplicant` | No hardware on a VPS |
  | `multipathd`, `iscsid`/`open-iscsi` | No SAN on a VPS |
  | `fwupd` | No firmware updates on a VM |
  | `udisks2`, `packagekit`, `accounts-daemon` | Desktop plumbing |
  | `apport`, `whoopsie`, `popularity-contest` | Crash reports and telemetry |
  | `motd-news.timer` | Outbound fetch on every login |
  | `snapd` | Only if no snaps are used. Note it auto-refreshes from the store, which is a supply-chain channel. |
  | `exim4`/`postfix` listening beyond loopback | Set `inet_interfaces = loopback-only` |
  | `telnet`, `ftp`, `rsh`, `xinetd`, `tftp`, `nis`, `talk` | Legacy cleartext services |
- **Keep, but understand.**
  - `qemu-guest-agent`: the hypervisor can run commands in the guest
    (`guest-exec`). The provider is already trusted, but it is a channel.
  - `cloud-init`: some providers need it for networking on every boot. Don't
    disable it blindly. Do clean secrets out of user-data (section 7).
- **Compilers and network tools** (`gcc`, `make`, `nc`, `nmap`, `tcpdump`) on
  production hosts help attackers more than operators. Remove them from
  immutable/app hosts and keep them on a bastion.
- **Bare-metal BMC / IPMI (`623/udp`, Redfish).** Never expose a Baseboard
  Management Controller to production or public networks: disable IPMI-over-LAN
  if unused, or isolate the BMC on a dedicated out-of-band management VLAN
  reachable only via VPN/bastion. Disable IPMI `Cipher 0` (authentication
  bypass) and anonymous/default accounts, and factory-wipe BMC configs and user
  slots before decommissioning hardware.
  - **In-band BMC access from host root** (reset BMC credentials, reflash):
    unless local hardware monitoring needs them, add `install ipmi_si
    /bin/false`, `install ipmi_devintf /bin/false` and `install
    ipmi_msghandler /bin/false` to `/etc/modprobe.d/`. A `blacklist` line only
    stops auto-loading; root can still `modprobe ipmi_si`. Or set
    `kernel.modules_disabled=1` after boot (§4). Residual risk: root can still
    reach the BMC through other paths (`/dev/mem`, raw I/O ports, another
    driver) unless kernel lockdown (`lockdown=integrity`) is on, so the BMC
    network isolation above remains the real control.

## 2. Updates and reboots

A patched kernel that has not been rebooted into is not patched. Decide the
reboot policy explicitly.

- **Debian/Ubuntu:** install `unattended-upgrades` (and `needrestart`). Keep
  the distro's `50unattended-upgrades` origin list. It selects the security
  origins (on Debian, also stable point releases). Put only overrides in
  `/etc/apt/apt.conf.d/52unattended-upgrades-local`:
  ```
  Unattended-Upgrade::Remove-Unused-Kernel-Packages "true";
  Unattended-Upgrade::Remove-Unused-Dependencies "true";
  Unattended-Upgrade::Automatic-Reboot "true";          // or "false" + monitored reboot-required
  Unattended-Upgrade::Automatic-Reboot-Time "04:30";
  ```
  `/etc/apt/apt.conf.d/20auto-upgrades` needs `APT::Periodic::Update-Package-Lists "1";`
  and `APT::Periodic::Unattended-Upgrade "1";`. Check with
  `unattended-upgrade --dry-run -d`.
- **RHEL/Fedora:** use `dnf-automatic` (dnf5: the `dnf5-plugin-automatic`
  package). Set `upgrade_type = security` and `apply_updates = yes`, and
  enable its timer. Use `needs-restarting -r` for the reboot decision.
- **Services after library updates:** `needrestart` restarts services using
  replaced libraries. Set `$nrconf{restart} = 'a';` for unattended hosts.
- **Livepatch** (Ubuntu Pro, kpatch, kernelcare) shrinks the reboot window. It
  does not remove reboots.
- **Containers are separate.** Host updates never patch images. See
  `references/docker.md` for rebuild cadence.
- **Rate the risk of auto-updates honestly.** Security-only origins from the
  distro are low-risk and high-value. Auto-updating third-party repos is a
  supply-chain decision (see the supply-chain security guidance on
  auto-update policy).

## 3. Users, root, sudo

- **One named admin account per human, with key-only SSH.** No shared accounts.
  Service accounts get `--system --shell /usr/sbin/nologin --no-create-home`.
- **Root:** disable SSH login (`references/ssh.md`). Locking the root *password*
  (`passwd -l root`) is a trade-off. It blocks console recovery unless the
  provider's rescue mode works. Confirm the recovery path before locking it.
- **sudo** (validate every edit with `visudo -cf FILE`; never edit without it):
  ```
  # /etc/sudoers.d/10-hardening
  Defaults use_pty
  Defaults timestamp_timeout=5
  Defaults !visiblepw
  Defaults passwd_tries=3
  %sudo ALL=(ALL:ALL) ALL
  ```
  - Remove cloud-init's `90-cloud-init-users` `NOPASSWD:ALL` for humans. With
    NOPASSWD, a stolen SSH key equals root at once. A sudo password (the user
    must have one; it is only usable for sudo, since SSH is key-only) turns
    that into a user shell, which **buys time, not a boundary**: whoever holds
    an admin's shell can alias `sudo` in `~/.bashrc` and capture the password
    at the admin's next login, or guess it locally. Treat every sudo-capable
    account as root-equivalent over time, and put the real control where it
    cannot be replayed from the host:
    - FIDO2 SSH keys with `verify-required` (`references/ssh.md` §3), so the key
      itself cannot be stolen from the laptop.
    - For high-value hosts, sudo gated by a hardware touch: `pam_u2f` in
      `/etc/pam.d/sudo` (`auth required pam_u2f.so cue`), tested from a second
      session first. PAM edits are lockout-prone.
    - Lock out local guessing of the sudo password with `pam_faillock`
      (`deny=5 unlock_time=900` in `/etc/security/faillock.conf`). Enable it
      with `authselect enable-feature with-faillock` (RHEL) or the distro's
      `pam-auth-update` faillock profile (Ubuntu ≥ 24.04; on Debian add the
      profile from the CIS benchmark), then confirm a lockout with
      `faillock --user <admin>`. `passwd_tries=3` limits one invocation, not
      an attacker's loop.
  - Automation accounts that need NOPASSWD get **specific commands**, not `ALL`.
  - **Ubuntu ≥ 25.10 ships `sudo-rs` as `sudo`.** It implements a subset of
    sudoers and **rejects unknown settings, which invalidates the whole
    file**. A broken sudoers file means no sudo at all.
    - `Defaults logfile=...` is one such setting: sudo-rs logs to the journal
      instead. Add `logfile` only with classic sudo (`sudo.ws`).
    - Always run `visudo -cf` with the *installed* implementation, then test
      with `sudo -l -U <user>` from a second session before closing the first.
- **Leavers and lost devices.** Removing an account here is one step of
  several (cloud console, VPN peer, Git, shared secrets). Run the checklist
  in `references/control-plane.md` §4. On this host: `usermod -L
  -e 1 <user>`, remove their `authorized_keys` and add the key to the KRL
  (`references/ssh.md` §3), check for cron jobs, user systemd units and running
  processes they own, then delete the account once nothing depends on it.
- **Root-equivalent groups.** Membership in `docker`, `lxd`/`incus-admin`,
  `libvirt` or `disk` is root. Keep these groups empty or limited to admins.
- **Hygiene:**
  - `umask 027` in `/etc/login.defs` (`UMASK 027`)
  - `/etc/security/limits.d/` (`* hard core 0`)
  - delete unused default users (`ubuntu`, `debian`, `admin`) once your own
    account works
  - `pam_faillock` matters wherever a password is accepted, and that
    includes sudo and `su` on a key-only SSH host (see sudo above)
  - restrict `su` with `auth required pam_wheel.so use_uid group=sudo` in
    `/etc/pam.d/su`

## 4. Kernel: sysctl, cmdline, modules

- **sysctl:** start from `assets/host/sysctl-hardening.conf`. Every line states
  its cost. The `[WORKLOAD]` items need a decision:
  - io_uring
  - unprivileged user namespaces (rootless containers need them)
  - `rp_filter` on multi-homed hosts
  - `accept_ra` (SLAAC VPSes need RA)
  - `kexec` (kdump)

  Apply with `sysctl --system` and check with `references/audit.md`'s sysctl section.
- **Kernel cmdline** (`/etc/default/grub` `GRUB_CMDLINE_LINUX`, then
  `update-grub`; or `grubby --update-kernel=ALL --args=...`). Test on a
  snapshot first.

  | Parameter | Effect | Cost |
  | --- | --- | --- |
  | `init_on_alloc=1` | Zero heap on allocation (default on Ubuntu/Fedora kernels) | ~1% |
  | `init_on_free=1` | Zero heap on free | Several % on alloc-heavy loads. Skip on busy DB hosts. |
  | `slab_nomerge` | Harder heap exploitation | Small RAM cost |
  | `page_alloc.shuffle=1` | Randomizes page allocator | ~0 |
  | `randomize_kstack_offset=on` | Randomizes kernel stack offset | ~0 |
  | `vsyscall=none` | Removes a fixed-address gadget | Breaks only ancient static binaries |
  | `debugfs=off` | Removes debugfs attack surface | No debugfs-based tracing |
  | `lockdown=integrity` | Root can't modify the running kernel | Blocks unsigned modules (DKMS without MOK), hibernation, `/dev/mem` |
  | `module.sig_enforce=1` | Only signed modules load | Same as above for DKMS |
  | `oops=panic` | Stop instead of continuing after a kernel oops | Availability. Pair with `panic=10` for auto-reboot. |

  - **Never** set `mitigations=off` on a VPS or any multi-tenant hypervisor.
  - Linux ≥ 6.17 supports attack-vector controls for narrowly disabling
    mitigations on single-tenant bare metal, if perf demands it (see the
    kernel's `attack_vector_controls` docs).
  - Verify with `cat /proc/cmdline`, `cat /sys/kernel/security/lockdown`
    and `grep . /sys/devices/system/cpu/vulnerabilities/*`.
- **Hardware userspace CFI & memory tagging (see the compiler and linker flags
  in the release binary hardening guidance):** Compiler flags
  (`-fcf-protection=full`, `-mbranch-protection=standard`) only emit ELF notes
  and instructions; the CPU, kernel, and glibc enforce them at runtime:
  - **x86-64 CET Shadow Stack (`user_shstk`):** Active on Linux ≥ 6.6 + glibc
    ≥ 2.39 (Zen 3+, Tiger Lake+) when the executable and every linked `.so`
    carry the `SHSTK` note. Confirm on a running daemon via
    `grep x86_Thread_features /proc/<pid>/status` (`shstk`). One unannotated
    plugin loaded via `dlopen` disables `shstk` unless locked via
    `GLIBC_TUNABLES=glibc.cpu.hwcaps=...` / `cet` tunable.
  - **AArch64 PAC + BTI + MTE:** Kernel enforces `BTI` and `PAC-RET`
    transparently on v8.3+/v8.5+ silicon; on MTE-capable ARMv8.5+ hosts, enable
    heap tag checks on exposed C/C++ daemons via systemd
    `Environment="GLIBC_TUNABLES=glibc.mem.tagging=3"`.
- **Modules:** use `assets/host/modprobe-hardening.conf` to block auto-loading
  of rare protocol and filesystem modules. Unprivileged users can trigger
  auto-loading just by opening a socket, which is how many LPEs start.
  - For immutable app hosts: load everything needed at boot (`overlay`,
    `br_netfilter`, `nf_*`, `wireguard`), then set `kernel.modules_disabled=1`
    from a late boot unit. It is one-way until reboot.

## 5. Filesystems and mounts

- **`/tmp`:** a tmpfs with `nosuid,nodev`. Debian 13, Ubuntu 26.04 and Fedora
  already use tmpfs. On Debian 12 / Ubuntu 24.04 the unit ships disabled in
  `/usr/share/systemd/`: run
  `cp /usr/share/systemd/tmp.mount /etc/systemd/system/ && systemctl enable --now tmp.mount`.
  - Add `noexec` only after testing. Some installers and package maintainer
    scripts execute from `/tmp`. Use `noexec` together with
    `APT::ExtractTemplates::TempDir` pointing elsewhere, or skip it.
  - Prefer `PrivateTmp=yes` per service (section 6). It is stronger than
    mount flags.
- **`/dev/shm`:** `nosuid,nodev,noexec`. Use a systemd `dev-shm.mount` drop-in
  or fstab: `tmpfs /dev/shm tmpfs defaults,nosuid,nodev,noexec 0 0`.
- **`/proc` `hidepid=invisible`:** users can't see others' processes.
  systemd-logind and polkit need an exemption group: use
  `gid=proc` plus `SupplementaryGroups=proc` in a `systemd-logind` drop-in.
  Test before relying on it. `ProtectProc=` per service is the safer
  alternative.
- **Validate fstab** with `findmnt --verify` before rebooting. A bad fstab
  means an emergency-shell boot.
- **SUID inventory.** `references/audit.md` lists the SUID files. Remove SUID from
  tools no one uses, persistently and package-aware with
  `dpkg-statoverride --update --add root root 0755 /usr/bin/<tool>`.
- **Core dumps:** `fs.suid_dumpable=0`, plus `Storage=none` in
  `/etc/systemd/coredump.conf.d/` on production. Dumps contain secrets.
- **Network client mounts (when shared storage is genuinely required):**
  - **NFSv4.2:** mount with `nfsvers=4.2,nosuid,nodev,_netdev,nofail` (add
    `noexec` on `ro` and data shares) and enforce wire encryption + peer
    authentication via `xprtsec=tls` / `xprtsec=mtls` (`tlshd`, Linux ≥ 6.4) or
    `sec=krb5p`. Default `sec=sys` sends data in cleartext and trusts whatever
    `uid`/`gid` a rogue client asserts.
  - **SMB / CIFS:** mount with `vers=3.1.1,seal,nosuid,nodev,noexec,_netdev,nofail`
    and `credentials=/etc/samba/creds/<share>` (`0600`, `root:root`) — **never**
    put inline `password=` in world-readable `/etc/fstab`.
  - **iSCSI & NVMe-oF initiators:** isolate traffic on a dedicated non-routed
    storage VLAN. Require iSCSI mutual CHAP (`0600` `/etc/iscsi/iscsid.conf`)
    **plus** WireGuard/IPsec or host `LUKS2` (**CHAP only authenticates session
    login — disk blocks still cross the network in cleartext!**). On NVMe/TCP,
    require bidirectional `DH-HMAC-CHAP` plus TLS 1.3 PSK (`tlshd`).
- **Encryption at rest (`LUKS2`) & SSD/cloud sanitization:**
  - Full-disk encryption protects against disk/snapshot theft and RMA leaks, not
    a running-host compromise (Ubuntu 26.04 makes TPM-backed FDE standard on
    bare metal). Format volumes with
    `cryptsetup luksFormat --type luks2 --cipher aes-xts-plain64 --key-size 512 --pbkdf argon2id`
    (cap a single XTS key at `<= 256 TiB`), apply **`Compress -> Encrypt`**
    ordering (ciphertext is incompressible), and use `zram` or ephemeral
    encrypted swap so plaintext secrets never spill to unencrypted disk swap.
  - Store `cryptsetup luksHeaderBackup` off-host (a damaged LUKS header makes
    the entire volume unrecoverable), and **keep retired encryption keys in the
    vault until every immutable backup encrypted under them expires**.
  - **Why `shred` and `dd` fail on modern media:** file-level `shred`, `dd`, and
    `blkdiscard` leave recoverable plaintext in SSD FTL wear-leveled spare
    blocks, CoW filesystems (`btrfs`/`zfs`), and thin-provisioned cloud volumes.
    Encrypt from day 0 with `LUKS2` so retirement is instant crypto-erase
    (`cryptsetup erase` + `nvme sanitize -a 2` or `-a 4` on bare-metal NVMe),
    and purge orphaned cloud volume snapshots and AMIs on decommission.

## 6. systemd service sandboxing: the best value per effort

For any service you run directly (not in a container), a drop-in from
`assets/host/systemd-sandbox.conf` gives namespace, seccomp, capability and
cgroup isolation at essentially zero runtime cost.

1. Measure with `systemd-analyze security <unit>`. Exposure 9+ is "UNSAFE".
   Aim for under 4 on internet-facing units.
2. Run `systemctl edit <unit>` and add one block at a time from the template.
   Then restart, exercise the service, and watch `journalctl -u <unit> -f`.
   EPERM, EACCES or read-only errors tell you which line to relax
   (`ReadWritePaths=`, drop `MemoryDenyWriteExecute=` for JITs, and so on).
3. **Egress control per service** without a firewall daemon:
   `IPAddressDeny=any` + `IPAddressAllow=localhost 10.0.0.0/24`. Use
   `SocketBindAllow=` to restrict binds. This blocks the "download a miner /
   open a reverse shell" step after an RCE.
4. **Resource containment** (`MemoryMax=`, `TasksMax=`, `CPUQuota=`) turns a
   compromised or runaway service from a host outage into a service restart.
   It is also the efficiency win on small boxes.
5. **Pair with binary hardening (see the release binary hardening guidance):**
   `MemoryDenyWriteExecute=yes` and `LockPersonality=yes` enforce kernel-side
   W^X alongside `-Wl,-z,noexecstack`. For high-risk internet-facing C/C++
   daemons you cannot recompile, you can also preload a hardened allocator
   (`Environment="LD_PRELOAD=..."` with `libhardened_malloc` or
   `mimalloc-secure`) per unit after measuring its RAM overhead.

A single app on a VPS often needs no container at all. A sandboxed systemd unit
is lighter, and as isolated for that threat model.

## 7. Cloud and VM specifics

- **Metadata endpoint** (`169.254.169.254`, AWS also `fd00:ec2::254`). Any
  process or container that can reach it can read instance credentials and
  user-data. SSRF bugs target it first.
  - AWS: enforce IMDSv2 with hop limit 1. That blocks bridged containers.
  - Everywhere: block non-root and container access with nftables
    (`references/firewall.md` has the rules, including Azure WireServer
    `168.63.129.16` and Alibaba `100.100.100.200`).
  - **The firewall block limits who can read the credentials. The instance
    role decides what they are worth.** Review the role, service account or
    managed identity attached to the VM: no wildcard actions, no account-wide
    storage or IAM permissions, scoped to the buckets, queues and secrets this
    host uses. See `references/control-plane.md`.
- **cloud-init user-data often contains secrets** (passwords, tokens, keys)
  and stays readable via the metadata service for the instance's lifetime.
  Deliver secrets another way, and rotate any that were ever in user-data.
  Check `/var/lib/cloud/instance/user-data.txt`.
- **The provider account sits above everything in this skill.** Console
  access, rescue mode, snapshots and user-data edits bypass sshd, sudo and
  the firewall. MFA, scoped API tokens, audit-log export and
  delete-protected backups are in `references/control-plane.md`.
- **Provider firewall** as the outer layer (`references/firewall.md`), plus
  provider-side **snapshots/backups**. See below for why backups are a
  security control.
- **Backups are part of hardening (cyber-recovery ≠ disaster recovery).** Against
  ransomware, wipers, and slow-dwell intruders, ordinary HA replication and
  rolling delta snapshots are not enough:
  - **Encrypted, off-host, and immutable/append-only:** push restic to
    `rest-server --append-only --private-repos --tls`, borg to `borg serve
    --append-only`, or cross-account S3
    `COMPLIANCE` Object Lock (`references/control-plane.md` §1). **Never leave a
    backup target mounted (`/mnt/backup`) on production hosts** — pull from an
    isolated backup host or push over an append-only channel where `prune` and
    retention run out-of-band, so host root cannot delete history.
  - **Independent full baselines + long GFS retention:** local or same-account
    incremental snapshots that depend on a live base volume are DR tools, not
    cyber-recovery backups, and short `7-day` rolling windows lose clean copies
    when an attacker dwells before detonating. Keep periodic independent full
    off-host baselines with grandfather-father-son (`GFS`) retention.
  - **Clean-room restore:** restore-test on a schedule onto **clean, freshly
    rebuilt or staged hosts**. After a suspected compromise, restore *validated
    application data only* — never restore backed-up OS binaries, container
    images, or `/etc` over an untrusted system.

## 8. Mandatory access control

- **AppArmor** (Debian/Ubuntu/SUSE): `aa-status`. Keep shipped profiles in
  enforce mode. Profile internet-facing custom services (`aa-genprof`, then
  enforce). Ubuntu 26.04 also enforces profiles for more system services.
- **SELinux** (RHEL family): stay in Enforcing (`getenforce`). When something
  is denied, read `ausearch -m avc -ts recent` and fix with booleans or
  file-context labels (`semanage fcontext`, `restorecon`). Use
  `audit2allow` only for small, understood policy modules. **Never** "fix" a
  denial by switching to permissive.

## 9. Time, logging, detection, integrity (efficient by design)

- **Time:** use chrony with NTS where supported
  (`server time.cloudflare.com iburst nts`). Correct time matters for TLS,
  TOTP, logs and Kerberos. chrony serves no clients unless `allow` is set;
  keep it that way.
- **journald:** `Storage=persistent`, `SystemMaxUse=500M` (or about 5% of
  disk), `RateLimitBurst=` defaults. Forward off-host with
  `systemd-journal-upload`, rsyslog over TLS, or a light shipper (vector,
  fluent-bit). Local logs are the first thing a root attacker deletes.
- **auditd** with `assets/host/audit.rules`: focused watches on identity,
  sudo, sshd, keys, cron, systemd units, `ld.so.preload`, module loads, and
  exec from temp dirs. Log *these*, not every `execve`. Full exec logging
  costs real CPU and disk on a 1 vCPU VPS and buries the signal.
- **Integrity:**
  - `dpkg --verify` / `rpm -Va` cover packaged files for free
    (`audit.sh --deep`).
  - AIDE with a *narrow* config (`/etc`, `/usr/local`, `/boot`, `/root/.ssh`)
    on a weekly timer with `Nice=19` and `IOSchedulingClass=idle`.
  - rkhunter and chkrootkit are noisy and low-signal. Skip them.
- **Runtime detection** (Falco, Tetragon, Wazuh) earns its RAM on fleets and
  multi-tenant container hosts. On a single small VPS, auditd + remote logs +
  external uptime and port monitoring is the proportionate choice.
- **Someone must read alerts.** A daily digest (logwatch-style, or a query in
  your log backend) beats a SIEM nobody opens.
- **A minimum alert set, tied to what attackers must do.** Each is one query
  on logs you already ship. Send these to a channel a person sees, and keep
  everything else in the digest:

  | Alert | Source | Attacker step it catches |
  | --- | --- | --- |
  | SSH login from a new source address or with a new key fingerprint | `sshd-session` `Accepted publickey` lines (`LogLevel VERBOSE`) | Stolen key in use |
  | Change under `identity`, `privilege`, `ssh-keys`, `pam`, `pam-modules` | auditd keys | New account, sudo rule, key or PAM backdoor |
  | Change under `cron`, `systemd`, `preload`, `motd`, `apt-hooks`, `profile` | auditd keys | Persistence |
  | `modules`, `bpf-load`, `exec-tmp`, `exec-fd` events outside deploys | auditd keys | Rootkit load, staged or fileless payload |
  | `audit-config` or `log-config` change, or the log stream going silent | auditd keys; a heartbeat (`logger` from a timer) missing off-host | Covering tracks |
  | New listening socket or new published container port | `references/audit.md` Step 6 drift timer | Backdoor listener, accidental exposure |
  | `host_fw` egress reject counters rising for a service user | nft counters or `host_fw out:` log lines | Blocked download or callback after an RCE: the exploit already worked |
  | Privileged container started, or `docker.sock` opened by an unexpected process | Docker events, auditd `docker-sock` | Escalation to host root |

- **Canary tokens: the cheapest high-signal detector.** Plant credentials
  that have no legitimate use and alert when anyone uses them. A hit means a
  person or tool is reading secrets on this host, with almost no false
  positives and no agent to run:
  - A cloud API key with **no permissions** in `~/.aws/credentials` of the app
    user or in an `.env.backup` file, with an alert on any use of that key
    (CloudTrail, or a hosted canary service).
  - A DB role or Redis ACL user that can log in and do nothing, with its
    password in a plausible config file, and an alert on its login.
  - A DNS name that only a decoy config file mentions.

  Tell the user where each one is and record it in the audit report, so the
  next audit does not report the decoy as a leaked secret. Never give a
  canary real permissions.
- **Software the package manager does not track still gets CVEs.** Binaries
  in `/usr/local` and `/opt`, static Go and Rust binaries, and `FROM scratch`
  images receive no unattended upgrade and no distro advisory. For each one
  recorded in the infra repo (per the supply-chain security guidance on
  verified binaries), subscribe to the project's release or security feed, or
  scan a host SBOM on a weekly timer
  (`syft dir:/usr/local -o cyclonedx-json | grype`). An inventory nobody
  rechecks is a list of future findings.

## 10. Efficiency knobs that cost no security

- **zram swap** (`systemd-zram-generator`) instead of disk swap on small VPSes.
  No swap file with secrets on disk, and it is faster.
- **fq + BBR** congestion control. Right-sized `nf_conntrack_max`: a full
  conntrack table drops new connections under scan floods.
- **Disable** apt/dnf "download updates" timers that duplicate the
  unattended-upgrades run. Disable `motd-news` and telemetry timers.
- **journald caps, and `log-driver local` for Docker.** Disk-full is the most
  common self-inflicted VPS outage.
- **Sandboxed systemd units over containers** for single-binary services
  (section 6).

## Verification checklist (record before/after in the audit report)

- `references/audit.md` re-run: SYSCTL shows no `!!` lines except deliberate ones,
  the SERVICES section shows only intended units, and the flags are cleared.
- `systemd-analyze security` for each internet-facing unit is under 4.
- `sudo -l -U <each human>` shows exactly the intended rules.
  `getent group docker sudo` shows exactly the intended members.
- `cat /proc/cmdline` shows the intended params. `findmnt /tmp /dev/shm`
  shows the flags.
- `unattended-upgrade --dry-run -d` (or `dnf-automatic --timer` logs) shows
  security updates being selected.
- Remote log shipping: generate a test entry with `logger harden-test`, then
  confirm it arrives off-host.
- Alerts fire: touch a watched file (`touch /etc/cron.d/harden-test`, then
  remove it) and confirm a person receives the alert, not only that a log
  line exists. If canary tokens are planted, use one once and confirm the
  alert.
- `faillock --user <admin>` shows failures after wrong sudo passwords, and
  the account locks at the configured count (test with a second admin logged
  in).

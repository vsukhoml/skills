# VPN as the admin plane: WireGuard, Tailscale, Headscale

Putting SSH behind a VPN removes port 22 from the internet. It also creates a
new first credential (the VPN key on every admin device) and a new
configuration to get wrong. This file hardens that layer.

**Status:** commands follow the tools' documentation. They were not
runtime-tested for this suite. Check option names against the installed
version before relying on one.

## What changes in the threat model

| Before (public SSH) | After (VPN-only SSH) |
| --- | --- |
| Anyone can attempt SSH auth | Only holders of a valid peer key reach port 22 |
| One credential: the SSH key | Two: VPN key, then SSH key. Two layers only if SSH stays hardened behind the VPN. |
| A stolen laptop needs the SSH key passphrase or FIDO touch | A stolen laptop usually has the VPN key unencrypted on disk and the tunnel up |
| Lockout risk: sshd, firewall | Also: VPN daemon, its port, the coordination server (Tailscale/Headscale), key expiry |

The rule that follows: **the VPN interface is an authenticated network, not a
trusted one.** Do not bind unauthenticated admin UIs or databases to it on the
grounds that "only we are on the VPN". Every peer device that is compromised is
on the VPN too.

## WireGuard

- **Keys are generated on the device that uses them** and never leave it.
  Exchange public keys only.
  ```sh
  umask 077; wg genkey | tee /etc/wireguard/wg0.key | wg pubkey > /etc/wireguard/wg0.pub
  ```
  `/etc/wireguard` is mode 700 and config files 600, root-owned. On laptops and
  phones, use the platform client, which keeps the key in the OS keystore.
- **One peer per device, never per team.** A shared peer key cannot be revoked
  for one person and makes handshake logs meaningless. Name each peer in a
  comment: owner, device, date added.
- **`AllowedIPs` is the access control.** On the server, give each peer exactly
  its tunnel address (`10.8.0.2/32`, `fd00:8::2/128`). A wider range lets that
  peer spoof other peers' source addresses. On the client, list only the
  server's tunnel address (or the specific admin subnets), not `0.0.0.0/0`,
  unless you intend a full tunnel.
- **Add a `PresharedKey` per peer** (`wg genpsk`). It adds a symmetric layer,
  so traffic recorded today is not decryptable by a future quantum attack on
  Curve25519.
- **Firewall: allow ports, not the interface.** In `host_fw.nft`:
  ```
  udp dport 51820 accept
  iifname "wg0" tcp dport 22 accept            # not: iifname "wg0" accept
  ```
  Per-peer rules are possible because the source address is cryptographically
  bound to the peer: `iifname "wg0" ip saddr 10.8.0.2 tcp dport 22 accept`.
  The forward chain's default drop keeps peers from reaching each other
  through the server. Enable `ip_forward` only if the server must route peers
  somewhere, and then write explicit forward rules.
- **Revocation is manual and immediate:**
  ```sh
  wg set wg0 peer '<peer-public-key>' remove      # live
  # and delete the [Peer] block from /etc/wireguard/wg0.conf, or the next restart restores it
  wg show wg0 peers                               # the key is gone
  ```
  WireGuard has no expiry, no user identity and no MFA. A stolen device key
  works until someone removes it. So: full-disk encryption and screen lock on
  admin devices, and removing the peer is step one of the lost-device
  procedure (`references/control-plane.md` §4).
- **Inspect without printing secrets.** `wg show` hides private keys.
  `wg showconf`, `wg show <if> dump` and `cat wg0.conf` print them. Use:
  ```sh
  wg show wg0 allowed-ips; wg show wg0 latest-handshakes; wg show wg0 endpoints
  stat -c '%a %U %n' /etc/wireguard /etc/wireguard/*
  ```
  A peer whose `allowed-ips` is wider than a host route, a peer nobody can
  name, and a handshake from an unexpected endpoint are findings.
- **Lockout.** Moving SSH behind the VPN is a lockout-prone change: do it with
  the dead-man switch (`references/ssh.md` §7, `references/firewall.md` §6), confirm the
  provider console works, and keep one break-glass peer whose key is stored
  offline. `wg-quick` units must start before the firewall rule that depends
  on `wg0` matters. `iifname` matches by name, so the rule loads even when the
  interface does not exist yet.

## Tailscale / Headscale

- **The default policy allows every device to reach every other device on
  every port.** Replace it. Admin users reach tagged servers on SSH only:
  ```jsonc
  {
    "tagOwners": { "tag:server": ["group:admins"] },
    "grants": [
      { "src": ["group:admins"], "dst": ["tag:server"], "ip": ["tcp:22"] }
    ]
  }
  ```
  Servers are owned by a tag, not by the person who enrolled them, so they
  survive that person leaving and do not inherit that person's access.
- **Key expiry stays on for user devices.** Disabling expiry on a laptop turns
  a stolen node key into permanent access. Tagged servers have expiry off by
  default, which is acceptable because a policy change removes them.
- **Auth keys for enrolling servers:** single-use, pre-tagged, short expiry.
  Never a reusable key in cloud-init user-data, which stays readable from the
  metadata service (`references/host.md` §7).
- **The identity provider is now the admin credential.** The tailnet trusts
  whoever the IdP says is `alice`. MFA on the IdP account, and few tailnet
  admins. This is control plane (`references/control-plane.md`).
- **Tailnet Lock** makes new nodes require a signature from a node you
  designate, so a compromised coordination server or admin account cannot
  silently add a device. Enable it for high-value tailnets, and store the
  disablement secrets offline.
- **Tailscale SSH replaces sshd's authentication** on the tailnet address:
  the tailnet policy decides who logs in, and `sshd_config` hardening no
  longer applies to those sessions. Either leave it off and keep the hardened
  sshd, or adopt it deliberately with `"action": "check"` (periodic
  re-authentication) for privileged users. Audit which one is in effect:
  `tailscale debug prefs | grep -i RunSSH`.
- **Serve and Funnel bypass the host firewall's intent.** Funnel publishes a
  local port to the public internet through Tailscale's relays, with no
  inbound rule to notice. Check `tailscale serve status` and
  `tailscale funnel status`, and deny the `funnel` node attribute in policy
  unless it is used.
- **Subnet routers and exit nodes** extend the tailnet into other networks.
  An approved route is a firewall rule: review `tailscale status` for
  advertised routes and approve them explicitly.
- **Host firewall still applies.** tailscaled enforces the tailnet policy on
  arriving packets and adds its own netfilter chains (`ts-input`), but a drop
  in `host_fw` is final. Allow `iifname "tailscale0" tcp dport 22 accept`
  there, not the whole interface, so the two policies agree.
- **Headscale** means you run the coordination server, and it is the control
  plane for every node: patch it promptly, keep its API and admin UI off the
  public internet apart from the endpoints clients need, expire API keys, and
  back up its database and noise key.

## Verification

- From a device that is **not** a peer: `nmap -Pn -p 22 <public-ip>` shows
  filtered, over IPv4 and IPv6.
- From a peer: SSH works. A connection to any other port on the tunnel address
  is refused or dropped (`nc -vz <tunnel-ip> 5432`).
- Every peer or node maps to a named person and device. Remove one test peer
  and confirm it can no longer complete a handshake.
- The VPN private key files are mode 600 root-owned, and no VPN private key
  or reusable auth key appears in user-data, a repo, or a shared document.
- The provider console login still works with the VPN down.

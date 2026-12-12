# Hermetic builds, sandboxing, and project scripts

Load this reference during Grill or `DEC-0001` drafting when selecting a
project's hermetic build contract, agent sandboxing profile, and operational
scripts.

> [!IMPORTANT]
> Enforce safety in the execution environment, not in prompt rules. Keep the
> agent's isolated build sandbox free of secrets, and hold credentials or
> external side effects behind a proxy or host broker.

## Threat model and isolation tiers

An agent sandbox must contain both inward threats and outward threats. Inward
threats come from prompt injection in fetched docs, issues, or dependencies.
Outward threats come from an agent bypassing checks, changing host config, or
leaking keys. Table 1 matches isolation layers to workload risk.

| Isolation layer | Mechanism | Best fit |
| --- | --- | --- |
| OS namespaces | Linux `bwrap`, Landlock, seccomp, or macOS Seatbelt | Trusted local CLIs and libraries that mask host dotfiles and SSH keys |
| Container or user kernel | Unprivileged Incus, rootless containers, or gVisor | Web apps, third-party toolchains, untrusted parsers, or multi-service tests |
| MicroVM | Firecracker or Kata with a dedicated guest kernel | Unreviewed code, untrusted repos, sensitive data, or cloud runners |

*Table 1: Choose the lightest isolation boundary that contains the workload's
blast radius.*

## Sandboxing and script profile by product type

Select the row matching the product in `DEC-0001` or `SPEC-0000` (Table 2).

| Product type | Sandbox and network policy | Secret and side-effect boundary | Project scripts |
| --- | --- | --- | --- |
| Library or local CLI | Namespaces or container with network denied during build and test | Zero secrets in sandbox and host dotfiles masked | `scripts/build`, `scripts/test`, `scripts/lint` |
| Web app or API | Container or MicroVM with default-deny egress and local test DB | Out-of-sandbox credential proxy, brokered staging deploy, human-gated prod | `scripts/build`, `scripts/test`, `scripts/deploy-staging` |
| Embedded or OpenWrt | Offline cross-compile container with no host devices or LAN access | Host-brokered wrappers holding keys and devices outside the sandbox | `scripts/build-image`, `scripts/test-qemu`, `scripts/flash-lab` |
| Data or ML pipeline | MicroVM or container with network denied and synthetic fixtures only | Out-of-sandbox read-only redacted query proxy and zero raw keys | `scripts/build`, `scripts/test-fixtures`, `scripts/eval` |
| Desktop or mobile app | Hermetic build container with a headless emulator inside the sandbox | Signing keystores and store tokens stay outside the sandbox | `scripts/build-debug`, `scripts/test-ui`, `scripts/package-check` |

*Table 2: Route every external side effect through a narrow, checked boundary
instead of putting raw credentials inside the sandbox.*

For embedded and OpenWrt targets, run emulated tests first before touching real
hardware. The host-side flash wrapper must pin the exact lab target address or
USB serial. It must verify the board model and SHA-256 digest before flashing,
and keep a safe recovery path.

## Project script imperative

Identify repeated build, test, smoke, deploy, and hardware sequences during
specification and `brake` setup. Turn them into self-contained, idempotent
scripts under `scripts/` so humans, CI, and `docs/gates.json` call the same
entrypoints.

1. Run hermetic build and test scripts offline inside the sandbox. Pin
   toolchain versions and locked dependencies with zero ambient host state.
2. Treat a writable script as a workflow aid, not a security boundary. If an
   agent can edit a deploy script or read its secrets, prompt injection can
   bypass every check.
3. Protect privileged deploy and flash scripts in `docs/gates.json` under
   `escalate.paths`, and mount them read-only inside the agent sandbox.
4. Broker secrets and hardware outside the sandbox. The sandbox produces a
   hashed artifact and invokes the narrow wrapper, which validates target and
   checksum rules and returns only logs and exit status.
5. Keep irreversible targets human-gated with plan-and-apply workflows. Require
   operator approval for production deploys, destructive migrations, and store
   publishing even when staging or lab loops run automatically.
6. Bound runtime, memory, and log volume inside `scripts/test`. Pass a short
   timeout (`30 s`) and memory cap (`GOMEMLIMIT`, container limit, or cgroup)
   so runaway loops fail without an OOM kill. Emit summary lines plus one line
   per unique failure, cap output at `8000` characters, and write full logs to
   a temp file on failure.
7. Budget shared external APIs through one broker. Parallel agents will exhaust
   shared rate limits such as GitHub or cloud APIs when each worker calls them
   directly. Route shared API calls through a rate-limited host wrapper and cap
   concurrent workers with `max_parallel_slices`.

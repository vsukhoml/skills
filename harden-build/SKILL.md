---
name: harden-build
description: >-
  Release binary hardening: compiler and linker flags, ELF, Mach-O and PE
  checks, sanitizers, fuzzing, coverage gates, reproducible builds. Use when
  preparing a production build or auditing build flags.
last_updated: 2026-12-06
---

# Build-Time Binary Hardening & Software Assurance

Host, firewall, and container controls limit **blast radius after a bug fires**.
This skill eliminates the bug before deploy — or turns memory corruption and
invariant violations into immediate, unexploitable traps (`SIGILL`/`SIGABRT`)
at ~1–3% CPU cost and zero extra daemons.

Three rules govern everything below:

1. **Separate production exploit mitigations from CI bug-finding sanitizers.**
   Production builds get hardware/trap mitigations (`PIE`, `Full RELRO`, stack
   canaries, stack-clash, `_FORTIFY_SOURCE=3`, `CET` / `PAC+BTI`, trap-mode
   `CFI`, stdlib bounds checks, Rust `overflow-checks = true`). **Never ship
   `ASan`, `MSan`, `TSan`, or `LSan` runtimes to production**: they cost 2×–3×
   CPU/RAM, weaken ASLR, and parse `ASAN_OPTIONS` environment variables (a
   classic local privilege-escalation primitive on setuid/privileged binaries).
2. **Verify the compiled ELF, never the `Makefile`.** Subprojects, CMake
   `ExternalProject`, Rust `-sys` crates (`cc-rs`), `CGO`, prebuilt Python/Node
   `.so` wheels, and hand-written `.S` assembly files routinely drop `CFLAGS`
   or silently mark the stack executable (`GNU_STACK RWE`). Gate CI on the
   bundled `<skill-dir>/scripts/check-elf.sh --strict`.
3. **Match assurance depth to consequence.** Every untrusted parser gets
   coverage-guided fuzzing; security gates get branch/MC/DC + mutation
   coverage; the 1–5% core of critical loops, framing parsers, fixed-point
   math, and concurrency/consensus protocols gets bounded model checking or
   formal proof.

**Bundled tool:** `<skill-dir>/scripts/check-elf.sh` (read-only; uses only GNU `readelf`).

**Reference files:**

- [references/compiler-flags-and-platforms.md](references/compiler-flags-and-platforms.md):
  hardware + compiler CFI detail, `-Werror` and Clippy baselines, Rust / Go /
  native-extension flags, reproducible builds, Mach-O and PE gates.
- [references/fuzzing-coverage-and-mutation.md](references/fuzzing-coverage-and-mutation.md):
  per-ecosystem fuzz recipes, logic-bug fuzz oracles, ClusterFuzzLite, coverage
  commands, mutation testing.
- [references/formal-methods-and-tooling.md](references/formal-methods-and-tooling.md):
  the 4-step verification ladder (Z3/Lean, Kani/CBMC, Frama-C/Verus, TLA+/Loom),
  constant-time checks, supply-chain-safe tool installs.

---

## 1. Compiler & Linker Hardening (Production Builds)

### C & C++ Production Baseline (GCC ≥ 13, Clang ≥ 17)

| Flag(s) | What it stops | Runtime cost / caveat |
| --- | --- | --- |
| `-O2 -D_FORTIFY_SOURCE=3` | Buffer overflows in `memcpy`, `snprintf`, `fgets`, etc., using dynamic object-size expressions (`__builtin_dynamic_object_size`) | ~0.5%. **Requires `-O1` or higher**; `-O0` silently disables fortification. Undefine first (`-U_FORTIFY_SOURCE`) if distro defaults set `=2`. |
| `-fstack-protector-strong` | Stack buffer overflows overwriting the return address | <1%. Protects functions with arrays, address-taken locals, or `alloca`. |
| `-fstack-clash-protection` | Large stack frames or `alloca` jumping over the kernel stack guard page into the heap ( paired with `-Werror=vla`) | <0.5%. Probes each stack page on allocation. |
| `-fPIE -pie` (exec) / `-fPIC -shared` (lib) | Fixed-address ROP/JOP gadgets; enables full ASLR for code and data | <1% on x86-64 / AArch64. |
| `-Wl,-z,relro,-z,now` | GOT overwrite attacks (resolves all PLT symbols at startup and mmaps `.got` read-only) | Small startup cost on binaries linking >100 shared libraries; 0 steady-state cost. |
| `-Wl,-z,noexecstack` | Shellcode execution on the stack (needed because one `.S` file missing `.note.GNU-stack` flips the whole binary to `RWE`) | 0. Pair with systemd `MemoryDenyWriteExecute=yes` (see the systemd service sandboxing in the Linux server hardening guidance). |
| `-ftrivial-auto-var-init=zero` | Uninitialized stack variable info leaks and deterministic UAF/wild-pointer values | ~1%. (Not a substitute for `MSan` in CI.) |
| `-D_GLIBCXX_ASSERTIONS` (libstdc++) or `-D_LIBCPP_HARDENING_MODE=_LIBCPP_HARDENING_MODE_FAST` (libc++) | Spatial out-of-bounds in `std::vector::operator[]`, `std::span`, `std::string_view`, `std::optional` — the largest real bug class in modern C++ | ~0.5–1.5%. Aborts cleanly on OOB instead of corrupting heap. |
| `-fno-delete-null-pointer-checks -fno-strict-overflow` | Compiler deleting null checks after an earlier deref, or optimizing away signed-overflow checks as UB | ~0.5%. Add `-fno-strict-aliasing` on legacy C/C++ that type-puns via pointers instead of `memcpy`. |

**Control-flow integrity:** enable **both** hardware CFI (`-fcf-protection=full`
for x86-64 CET IBT + shadow stack; `-mbranch-protection=standard` for AArch64
PAC + BTI) and, where LTO is feasible, Clang forward-edge CFI
(`-flto -fvisibility=hidden -fsanitize=cfi`) **always in trap mode**
(`-fsanitize-trap=cfi`, or Clang links the UBSan runtime). Internet-facing C
parsers also get `-fsanitize=bounds,signed-integer-overflow,shift,null
-fsanitize-trap=all`. Details, `dlopen`-plugin caveats and MTE are in
`references/compiler-flags-and-platforms.md`.

Canonical hardened C/C++ production invocation (Clang):

```sh
CFLAGS="-O2 -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3 \
  -fPIE -fstack-protector-strong -fstack-clash-protection \
  -ftrivial-auto-var-init=zero -fno-delete-null-pointer-checks -fno-strict-overflow \
  -fcf-protection=full -flto=thin -fvisibility=hidden \
  -fsanitize=cfi -fsanitize-trap=cfi -fno-sanitize-recover=all"
CXXFLAGS="$CFLAGS -D_GLIBCXX_ASSERTIONS"
LDFLAGS="-pie -flto=thin -fvisibility=hidden -fsanitize=cfi -fsanitize-trap=cfi -fno-sanitize-recover=all -Wl,-z,relro,-z,now,-z,noexecstack"
```

*(On `aarch64`, replace `-fcf-protection=full` with `-mbranch-protection=standard`.)*

**Other languages and build settings** (all in
`references/compiler-flags-and-platforms.md`):

- **Warnings:** C/C++ `-Wall -Wextra -Wformat=2 -Wconversion -Wsign-conversion`
  plus `-Werror=` for format-security, implicit declarations and incompatible
  pointers; Rust `RUSTFLAGS="-D warnings"` and a crate-root
  `#![deny(clippy::undocumented_unsafe_blocks)]` (or `[workspace.lints.clippy]`).
- **Rust:** `overflow-checks = true`, `panic = "abort"`, `cargo auditable`, and
  hardened `CFLAGS` exported so vendored `-sys` crates inherit them.
- **Go:** prefer `CGO_ENABLED=0 go build -trimpath`; with cgo, `-buildmode=pie`
  plus hardened `CGO_CFLAGS`/`CGO_LDFLAGS`.
- **Native extensions** (wheels, Node addons, JNI): audit `.venv` /
  `node_modules` with `check-elf.sh`. Python interpreter entrypoint flags: see
  the Python coding standards.
- **Reproducible builds:** digest-pinned toolchains, `SOURCE_DATE_EPOCH`, path
  remapping, deterministic `build-id`; re-run functional and failure-path tests
  against the final stripped, LTO, CFI-trapped binary, not the sanitizer build.

### ELF verification with `check-elf.sh`

Verify every built binary and `.so` in CI, inside `Dockerfile` builder stages,
and locally via standalone direct `<skill-dir>/scripts/check-elf.sh` calls
(`#!/usr/bin/env bash`, `+x` — zero `VAR=val` or shell variables, zero `bash`
prefix, zero `&&`/`;`/`|` chaining). `--strict` rejects executable stacks, `RWX`
segments, `TEXTREL` text relocations, dynamically linked `NO-PIE`,
missing/partial `RELRO`, unsafe `DT_RPATH`/`DT_RUNPATH` entries (empty `:`
segments, relative paths outside `$ORIGIN`, or leaked `/tmp`, `/var/tmp`,
`/home`, and build-tree paths), and leaked dev sanitizer runtimes, while
reporting `buildid` (`.note.gnu.build-id`) in `META`:

```sh
# Scope --require-cfi (CET IBT+SHSTK / AArch64 BTI+PAC) to C/C++ and nightly -Z build-std Rust:
<skill-dir>/scripts/check-elf.sh --strict --require-cfi -- /out/c_or_cpp_app
```

```sh
# Use --strict (without --require-cfi) for stable Rust and prebuilt Python wheels:
<skill-dir>/scripts/check-elf.sh --strict -- /out/rust_app /venv
```

**macOS Mach-O and Windows PE** artifacts need their own gates (`otool -hv` +
`codesign` entitlements; `cl /GS /guard:cf`, `link /DYNAMICBASE
/HIGHENTROPYVA /NXCOMPAT /CETCOMPAT` checked with `dumpbin /headers`): see
`references/compiler-flags-and-platforms.md`.

---

## 2. Sanitizers & Continuous Fuzzing

Unit tests check inputs the author imagined. Coverage-guided fuzzing mutates
inputs guided by edge/comparison instrumentation to find the inputs nobody
imagined.

### Mandatory Fuzzing Scope

Write a fuzz target before exposing **any** of these to untrusted bytes:

- Wire framing, RPC/protobuf/JSON/CBOR/YAML/MsgPack/ASN.1 decoders
- HTTP headers, cookies, URL/path normalizers, query/filter DSL parsers
- Auth tokens (JWT/PASETO/macaroons), cryptographic envelopes, X.509/SSH keys
- File, image, PDF, archive (`tar`/`zip` zip-slip & decompression-bomb caps!),
  and compression wrappers
- Stateful protocol machines (feed a fuzzed *sequence of commands/frames*, not
  just single packets)
- **Your integration wrappers around third-party parsers & C libraries**
  (`libxml2`, `libarchive`, `openssl`, `sqlite`, `ffmpeg`, YAML/JSON SDKs) —
  upstream fuzzing tests the library in isolation, not the dangerous option
  flags you left enabled (DTD/XXE, symlink extraction, duplicate keys), missing
  input-size caps, or lifetime/ownership bugs across your FFI wrapper

### Sanitizer Matrix (CI & Fuzzers Only — Never Production)

| Sanitizer | Catches | Where to run |
| --- | --- | --- |
| **ASan + LSan** (`-fsanitize=address`) | Heap/stack/global OOB, use-after-free, double-free, memory leaks (`detect_leaks=1`) | Every PR test run + primary fuzz build (`-O1 -fno-omit-frame-pointer`) |
| **UBSan** (`-fsanitize=undefined,integer` or narrow set) | Signed overflow, null/misaligned deref, shift OOB, enum/bool out-of-range, vptr type confusion | Paired in the same build as ASan (`UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1`) |
| **MSan** (`-fsanitize=memory -fsanitize-memory-track-origins=2`) | Reads of uninitialized heap/stack memory (requires instrumented libc++/deps; Clang only) | Nightly C/C++ CI + dedicated fuzz target |
| **TSan** (`-fsanitize=thread` / `go test -race`) | Data races and lock-order inversions | Every PR concurrency suite |
| **Miri** (`cargo +nightly miri test`) | Rust `unsafe` UB: Tree/Stacked Borrows aliasing violations, uninit reads, misaligned pointers, FFI layout mismatches | Every crate containing `unsafe` |

*(Want ultra-cheap production heap UAF/OOB sampling without ASan's risks? Use
**GWP-ASan** in Scudo/TCMalloc at <0.5% overhead.)*

Harness recipes (libFuzzer/AFL++ `CMPLOG`, `bolero`, Go `testing.F`,
Atheris/Hypothesis, Jazzer) and the oracles that catch logic bugs in
memory-safe parsers (bounded time/memory, round-trip, idempotent
canonicalization, differential) are in
`references/fuzzing-coverage-and-mutation.md`. Run **ClusterFuzzLite** on PRs
and nightly; every crasher becomes a permanent regression file in git.

---

## 3. High Code Coverage & Mutation Testing

### Why Line Coverage Alone Lies

90% **line** coverage routinely hides:
- Unchecked `err != nil` / `NULL` / overflow rollback branches on multi-clause
  lines
- Short-circuit boolean bypasses in security checks (`if is_internal ||
  verify_hmac(req)` tested only with `is_internal = true` gives 100% line
  coverage while `verify_hmac` is broken!)
- "Assertion-free" tests that execute code for coverage numbers without checking
  the output or post-failure state

### Tiered Coverage Standard

Measure **branch coverage** everywhere, and **MC/DC** (Modified
Condition/Decision Coverage — every atomic boolean condition independently
shown to affect the decision outcome) on security gates:

| Code tier | Minimum gate | Extra verification |
| --- | --- | --- |
| **Tier 1 — Security & correctness core:** auth/ACL/session gates, parsers, crypto/token logic, billing/ledger math, state machines | **≥ 90–95% branch coverage** + **100% error/rejection-path coverage** | **MC/DC** on multi-condition gates + **mutation testing** |
| **Tier 2 — Domain & service handlers** | **≥ 80–85% branch coverage** | Integration tests covering rollback/timeout rows |
| **Tier 3 — CLI glue, generated code, thin wiring** | Exclude generated code from denominator; smoke-test wiring | Do not write assertion-free filler tests |

Coverage commands (Clang `-fcoverage-mcdc`, GCC `-fcondition-coverage`,
`cargo llvm-cov --branch`, Go `-covermode=atomic`, `pytest --cov-branch`) and
mutation tools (`cargo mutants`, `mutmut`, `mull`, `gremlins`) are in
`references/fuzzing-coverage-and-mutation.md`. Treat any surviving mutant in an
auth check, bounds guard, or ledger invariant as a missing test assertion.

---

## 4. Formal Methods: Proving Critical Loops, Algorithms & Protocols

Fuzzing explores millions of inputs; **formal verification exhausts all `2^64`
inputs or all interleavings mathematically**. Applied to whole CRUD apps it
drowns in effort; applied to the **small, load-bearing core** (50–500 lines) it
eliminates entire classes of catastrophic bugs permanently.

This section covers the release-gate view: which proofs to wire into CI next to
sanitizers and fuzzers. For writing the specification itself, choosing a tool,
templates, non-vacuity and saboteur gates, and the `proof_gate.py` loophole
check, use the formal-verification guidance (model checking and proofs: TLA+,
Alloy, Lean, Dafny, Kani).

### Target Selection (Where Formal Methods Pay Off)

Prove code that sits on one of these five boundaries:

1. **Critical loops & framing parsers:** Length-prefixed packet/TLV/ring-buffer
   loops where an off-by-one or non-advancing cursor causes OOB read/write or
   infinite-loop DoS.
2. **Fixed-point, financial, quota & fee arithmetic:** Proving zero overflow,
   monotonicity, and conservation (`sum(splits) == total`) across all valid
   64/128-bit bounds.
3. **Access-control, rate-limiter & token-bucket evaluators:** Proving no
   sequence of timestamps/requests grants tokens above capacity or bypasses a
   deny rule.
4. **Concurrent, lock-free & distributed state machines:** Retry/idempotency
   keys, lease/fencing tokens, WAL crash recovery, and replication protocols.
5. **Constant-time cryptographic / secret-handling routines.**

### The 4-Step Verification Escalation Ladder

Start at Step 1 (hours) and climb only as far as the component's reversal/blast
cost warrants (examples and commands in `references/formal-methods-and-tooling.md`):

1. **Bit-vector & symbolic equivalence:** Z3, Lean 4 `bv_decide`, CrossHair.
2. **Bounded model checking on production source:** `cargo kani`, `cbmc
   --unwinding-assertions` (never `--no-unwinding-assertions`).
3. **Deductive proofs & executable reference models:** Lean 4 (Cedar-style
   model + differential fuzzing, Aeneas extraction), Frama-C WP (invariant,
   `loop assigns`, variant), Verus/Creusot, SAW.
4. **Concurrency & distributed protocols:** TLA+/Apalache/Quint/Alloy models;
   `loom` or `shuttle` for in-process interleavings.

**Constant-time code:** use audited primitives (`subtle`, `crypto/subtle`,
`hmac.compare_digest`, `CRYPTO_memcmp`) and verify the compiled binary
(`objdump -d`, `ctgrind`, `dudect`), because optimizers turn branchless masks
back into branches.

---

## 5. High-Expected-Value Tool Discovery & Safe Installation

Before running build/assurance gates — or when reviewing a high-consequence
codebase — **probe what is already installed** and recommend missing tools
**only where Expected Value (`EV`) is clearly positive**:

$$\text{EV} = P(\text{subtle high-impact bug}) \times \text{Blast Radius} - \text{Setup \& CI Cost}$$

1. **Inventory locally first (read-only):**
   ```sh
   for t in gcc clang lld llvm-cov readelf valgrind afl-fuzz \
            cargo-fuzz cargo-llvm-cov cargo-mutants cargo-kani cargo-auditable \
            cbmc frama-c z3 lean lake tlc apalache quint; do
     printf '%-16s %s\n' "$t" "$(command -v "$t" 2>/dev/null || echo MISSING)"
   done
   ```
2. **Apply the EV filter:**
   - **High EV (proactively suggest tool + offer to install):** Untrusted
     network/file parsers, C/C++/CGO/`unsafe` Rust memory paths, authorization
     or policy engines, financial/quota/ledger fixed-point math, cryptographic or
     secret-handling code, and lock-free, WAL, or distributed retry/consensus
     protocols.
   - **Low EV (stay quiet):** Internal CRUD glue, CLI wrappers, or stateless
     formatting code where compiler flags + unit tests + standard linters suffice.
3. **Ask before installing, and use supply-chain-safe install commands (see
   the supply-chain security guidance on verified downloads):**
   - Never install packages without explicit user consent, and **never suggest
     unverified `curl ... | sh`**.
   - Prefer signed OS packages (`apt` / `dnf`), `--locked` Cargo installs, or
     release archives verified with `sha256sum -c` / `gh attestation verify`.
     The per-gap tool and install table is in
     `references/formal-methods-and-tooling.md`.

---

## Verification Checklist (Record in Audit / Release Gate)

- `<skill-dir>/scripts/check-elf.sh --strict` passes on **every** production
  binary and bundled `.so` extension (plus `--require-cfi` on x86-64/AArch64
  C/C++ and nightly `-Z build-std` Rust builds; use `--strict` without
  `--require-cfi` for stable Rust and prebuilt Python wheels), with **zero**
  `SANITIZER!`, `NO-PIE`, `partial-relro`, `executable-stack`, `TEXTREL`, or
  unsafe `RPATH`/`RUNPATH` flags (and `buildid` present when archiving detached
  `.debug` symbols; Mach-O / PE equivalents checked on macOS/Windows targets).
- Functional **and failure-path** tests run against the final stripped,
  CFI-trapped release binary built by a digest-pinned toolchain.
- CI runs `ASan + UBSan + LSan` and `TSan` / `-race` (plus `Miri` on Rust
  `unsafe`), and replays the fuzz regression corpus on every PR.
- Every untrusted parser/decoder has an active fuzz target with size/time caps
  and round-trip or differential assertions.
- Tier-1 security/invariant modules meet ≥ 90% **branch** coverage (and MC/DC on
  compound auth/policy decisions) with zero surviving critical mutants.
- Critical loops, framing parsers, fixed-point math, and stateful concurrency
  protocols carry `Lean 4` (`lake build` / `bv_decide`, zero `sorryAx`) / `Kani`
  / `CBMC --unwinding-assertions` / `Frama-C WP` / `TLA+` / `Loom` checks wired
  into CI so code drift breaks the proof gate.

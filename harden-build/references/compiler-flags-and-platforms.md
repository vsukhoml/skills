# Compiler Flags by Language & Platform

Detail behind `SKILL.md` §1: control-flow integrity, warning baselines, Rust/Go
and native-extension flags, reproducible builds, and Mach-O / PE gates.

## Control-Flow Integrity (CFI): Hardware + Compiler

Enable **both** architectural hardware CFI (backward + coarse forward edge,
works across shared libraries) and compiler type-based forward-edge CFI where LTO
is feasible:

1. **x86-64 Intel CET / AMD Shadow Stack (`-fcf-protection=full`):**
   - Emits `ENDBR64` landing pads (**IBT**, forward-edge) and marks ELF
     `.note.gnu.property` with `IBT, SHSTK` (**Shadow Stack**, hardware
     backward-edge return-address protection).
   - Safe on older x86-64 CPUs (`ENDBR64` decodes as a `NOP`). Enforced in
     userspace on Linux ≥ 6.6 + glibc ≥ 2.39 when **every** linked `.so` carries
     the `SHSTK` note — one unannotated `.so` loaded at startup or via `dlopen`
     downgrades the process unless glibc CET tunables lock it (see the
     hardware userspace CFI notes in the Linux server hardening guidance).
2. **AArch64 PAC + BTI (`-mbranch-protection=standard`):**
   - Cryptographically signs return addresses on entry and verifies before `ret`
     (**PAC-RET**, backward-edge) and enforces `BTI` landing pads on indirect
     jumps/calls (forward-edge). Also uses `HINT`/NOP-space instructions for
     backward compatibility.
   - On ARMv8.5-A+ hardware with Memory Tagging Extension (**MTE**), add
     `-march=armv8.5-a+memtag` and enable sync/async heap tag checks via glibc
     tunables (`GLIBC_TUNABLES=glibc.mem.tagging=3`) on internet-facing C/C++
     daemons to catch spatial OOB and use-after-free in hardware.
3. **Clang LTO Forward-Edge CFI (`-flto -fvisibility=hidden -fsanitize=cfi -fsanitize-trap=cfi`):**
   - Validates every C++ virtual call and indirect C function-pointer call
     against the exact compile-time signature/class hierarchy.
   - **Critical production detail:** Always pair `-fsanitize=cfi` with
     **`-fsanitize-trap=cfi`** (and `-fno-sanitize-recover=all`). Without
     `-fsanitize-trap=cfi`, Clang links the UBSan diagnostic runtime. With trap
     mode, violations emit a 2-byte `ud2` / `brk` instruction: zero runtime
     library, no symbol leaks, ~1% CPU overhead.
   - Requires `-fvisibility=hidden` (or explicit export maps). If your binary
     calls function pointers into uninstrumented `dlopen` plugins, either use
     `-fsanitize=cfi-nvcall,cfi-vcall,cfi-derived-cast,cfi-unrelated-cast`
     (skipping `cfi-icall`) or `-fsanitize=kcfi` for freestanding/plugin ABIs.
4. **Trap-mode integer & bounds hardening on exposed C parsers:**
   - For internet-facing C parsers (TLS, DNS, HTTP, media, wire framing), add
     `-fsanitize=bounds,signed-integer-overflow,shift,null -fsanitize-trap=all`.
     Undefined overflows and array overruns abort immediately instead of
     computing a wrapped `malloc(len)` size.

## Compiler Security-Warning & `-Werror` Baseline

Catch memory-unsafety and truncation bugs at compile time before sanitizers even run:

- **C / C++:** Add `-Wall -Wextra -Wformat=2 -Wformat-security -Wconversion
  -Wsign-conversion -Wvla -Werror=format-security
  -Werror=implicit-function-declaration -Werror=incompatible-pointer-types`
  (plus `-Werror=vla` and `-Werror=return-type`). `-Wconversion
  -Wsign-conversion` catches `size_t -> int` length-check truncations; explicit
  `-Werror=implicit-function-declaration` and
  `-Werror=incompatible-pointer-types` block legacy `-std=gnu89`/`gnu11`
  subprojects from truncating 64-bit pointers or mismatching function-pointer
  ABIs.
- **Rust:** Gate CI with `RUSTFLAGS="-D warnings"` and deny
  `clippy::undocumented_unsafe_blocks` crate-wide so every `unsafe` block states
  its `// SAFETY:` precondition invariants. Use a crate-root inner attribute
  `#![deny(clippy::undocumented_unsafe_blocks)]` in `lib.rs`/`main.rs` (an outer
  `#[deny(...)]` covers only the next item), or in a workspace put
  `[workspace.lints.clippy] undocumented_unsafe_blocks = "deny"` in the root
  `Cargo.toml` and `[lints] workspace = true` in every member.

## Rust, Go, and Native Extensions (`.so` Wheels / Addons)

- **Rust (`Cargo.toml` + `RUSTFLAGS`):**
  - Safe Rust prevents memory corruption, **not** silent release-build integer
    wraparound (`u32` wrap in size/fee math) or vulnerabilities inside `unsafe`
    blocks and C `-sys` crates (`openssl-sys`, `libsqlite3-sys`, `zstd-sys`).
  - Put in workspace `Cargo.toml`:
    ```toml
    [profile.release]
    overflow-checks = true   # trap integer wrap in prod (~1% cost; use wrapping_* when intended)
    panic = "abort"          # drop unwind tables/gadgets; smaller binary
    lto = "thin"
    codegen-units = 1
    strip = "symbols"
    ```
  - Enforce Full RELRO (`RUSTFLAGS="-C relro-level=full"`, default on Linux
    x86_64) and build container/server binaries with **`cargo auditable build
    --release`** so compressed dependency metadata lands in `.dep-v0` (readable
    by Trivy/Grype/`osv-scanner` even inside `FROM scratch`).
  - Export hardened `CFLAGS` (`SKILL.md` §1, minus `-fPIE`/`-pie` which `cc-rs`
    manages via `-fPIC`) during `cargo build` so vendored C `-sys` crates inherit
    `_FORTIFY_SOURCE=3`, `-fstack-protector-strong`, `-fstack-clash-protection`,
    and `-fcf-protection=full` / `-mbranch-protection=standard`!
  - On nightly toolchains for high-assurance targets, rebuild `std` with
    `-Z build-std --target <triple>` alongside `RUSTFLAGS="-Z cf-protection=full"`
    (x86-64) or `RUSTFLAGS="-Z branch-protection=bti,pac-ret"` (AArch64) — without
    `-Z build-std --target <triple>`, precompiled `libstd` lacks CET/BTI notes and
    the linker drops them from the final ELF — and add `-Z sanitizer=cfi -C lto`
    when FFI boundaries link with Clang LTO.
- **Go:**
  - **Prefer `CGO_ENABLED=0`** (`CGO_ENABLED=0 go build -trimpath -ldflags="-s -w -buildid="`).
    Pure Go removes libc, dynamic loaders, GOT/PLT, and C memory unsafety
    completely, while `-s -w` strips DWARF/symbol tables **without** removing
    `.go.buildinfo` (so `govulncheck` and SBOM scanners still work).
  - **When `CGO_ENABLED=1` is unavoidable** (SQLite, PKCS#11, hardware acceleration):
    build with `-buildmode=pie` and export `CGO_CFLAGS="-O2 -D_FORTIFY_SOURCE=3
    -fstack-protector-strong -fstack-clash-protection -fcf-protection=full"` and
    `CGO_LDFLAGS="-Wl,-z,relro,-z,now,-z,noexecstack"`.
  - When regulated cryptography is required, Go ≥ 1.24 supports native FIPS
    mode (`GOFIPS140=v1.0.0`) without pulling in OpenSSL via CGO.
- **Python, Node.js, Ruby, and JNI native extensions & interpreter flags:**
  - A Python or Node service loading prebuilt wheels/addons (`cryptography`,
    `pillow`, `lxml`, `numpy`, `sharp`, custom Cython/PyO3/N-API modules) runs
    native ELF shared libraries in-process. Audit the `.venv` / `node_modules`
    tree with `<skill-dir>/scripts/check-elf.sh` — prebuilt `manylinux` wheels
    compiled on old toolchains frequently lack Full RELRO, stack-clash, or CET,
    or leak build-host `RPATH`/`RUNPATH` entries!
  - Python interpreter entrypoint flags: see the Python coding standards. Run
    Node.js services with **`--disallow-code-generation-from-strings`** (blocks runtime
    `eval` / `new Function` gadgets) plus **`--permission`** (`--allow-fs-read`
    scoped to required paths) on bounded workers.

## Reproducible Builds, Toolchain Pinning & Release-Binary Verification

Make builds deterministic and pin compilers by cryptographic digest so anyone
(or a second independent CI runner) recomputes the exact SHA-256 of a signed
release (see the supply-chain security guidance on signing and provenance):

- **Pin toolchains by digest/checksum:** Pin builder container images by
  `FROM ...@sha256:...` and verify SHA-256 checksums on downloaded LLVM/Zig/Go
  archives or `rust-toolchain.toml` installers so floating compiler updates
  never silently alter codegen or drop mitigations.
- Export `SOURCE_DATE_EPOCH=$(git log -1 --pretty=%ct)`, `TZ=UTC`, `LC_ALL=C`.
- C/C++: `-ffile-prefix-map="$PWD"=. -fno-record-gcc-switches -Wl,--build-id=sha1`
  (keeps deterministic `.note.gnu.build-id` so stripped binaries link back to
  archived `.debug` symbols).
- Go: `-trimpath -ldflags="-buildid="`.
- Rust: `RUSTFLAGS="--remap-path-prefix=$PWD=. --remap-path-prefix=${CARGO_HOME:-$HOME/.cargo}=/cargo -C link-arg=-Wl,--build-id=sha1" cargo build --locked --release`.
- **Run functional + failure-path tests against the final hardened release
  binary:** Sanitizer runs test `-O1` debug builds, **not** what ships. Always
  re-run functional and error/rejection-path tests against the final stripped,
  `-O2`/LTO, `_FORTIFY_SOURCE=3`, `-fsanitize-trap=cfi`, `overflow-checks = true`
  artifact — LTO dead-check elimination and CFI indirect-call traps across
  FFI/`dlopen` boundaries frequently trip only in the production binary!

## macOS Mach-O & Windows PE Gates

When shipping **macOS or Windows** artifacts alongside Linux ELFs, enforce the
equivalent binary gates in CI (`check-elf.sh` reads only ELF):

- **macOS Mach-O:** Verify `PIE` and `NOUNDEFS` with `otool -hv <bin>`, and
  inspect hardened runtime + entitlements via `codesign -dv --entitlements -
  <bin>` (reject leaked `disable-library-validation` or unsigned-JIT entitlements).
- **Windows PE (`.exe`/`.dll`):** Compile with `cl.exe /GS /guard:cf` (`/GS` is
  a compiler flag; `link.exe` ignores it with `LNK4044`) and link with
  `/guard:cf /DYNAMICBASE /HIGHENTROPYVA /NXCOMPAT /CETCOMPAT`. Assert
  `DYNAMICBASE`, `HIGHENTROPYVA`, `NXCOMPAT`, `GUARD_CF`, and `CETCOMPAT` via
  `dumpbin /headers` or `llvm-readobj --coff-load-config`.

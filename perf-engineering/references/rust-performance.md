# Rust Performance Tuning (`perf-engineering`)

Load this file when tuning Rust: build profiles and target CPU, PGO, reading rustc's
assembly, auto-vectorization, and SIMD intrinsics. The language-neutral method (reading
a hot loop, `llvm-mca`, per-instruction samples, the SIMD ladder) is in
`asm-uarch-and-simd.md`; this file holds what is specific to rustc and Cargo. Allocation
and API-shape rules live in the Rust coding standards.

The `cargo`, `rustc`, `cargo asm`, `llvm-mca`, `llvm-profdata`, `perf`, and `valgrind`
commands were run on rustc/cargo 1.100.1 (LLVM 23), x86-64 Linux, 2026-12-02. Tools a
line marks "not run" were not, and vectorization results were checked on x86-64 only.

## Contents

1. Build configuration
2. Inspect the code rustc generated
3. Auto-vectorization in Rust
4. Explicit SIMD
5. Profile-guided optimization
6. Measure
7. Checklist

---

## 1. Build configuration

```toml
[profile.release]
opt-level = 3
lto = "fat"            # or "thin": most of the gain, faster links
codegen-units = 1
panic = "abort"
debug = "line-tables-only"   # keeps profiles and listings readable; no codegen change
```

* `opt-level = "s"`/`"z"` is for size-constrained targets; both turned loop
  vectorization off in a test loop that `3` vectorized. Measure against `3` before
  choosing.
* Benchmark the **same profile you ship**. A benchmark built without the release
  `lto`/`codegen-units` settings measures a different binary.
* **Target CPU.** The default x86-64 baseline has SSE2 only: no AVX, no FMA, no `popcnt`.
  Pick one policy and record it:
  * Fleet baseline: `RUSTFLAGS="-Ctarget-cpu=x86-64-v3"` (AVX2 + FMA + BMI2), set in
    `.cargo/config.toml` under `[build] rustflags` so every build agrees.
  * Runtime dispatch (§4) with the default baseline, for binaries that run anywhere.
  * `-Ctarget-cpu=native` only for a binary that never leaves the build host.
* `RUSTFLAGS` applies to dependencies and build scripts too, and changing it rebuilds
  everything. Use a separate `--target-dir` per configuration to keep both.
* Overflow checks cost a branch per arithmetic op when enabled in release
  (`overflow-checks = true`, the hardened default in the Rust coding standards). Keep them on unless a
  measured kernel needs them off; then use `wrapping_*`/`unchecked_*` in that kernel only.

---

## 2. Inspect the code rustc generated

```sh
cargo asm --lib --rust path::to::function        # cargo-show-asm; interleaves source
cargo asm --example drive --rust path::to::function
cargo asm --lib --target-cpu=znver4 --mca -M=-bottleneck-analysis path::to::function
cargo rustc --release --lib --config 'profile.release.lto=false' -- --emit asm -Ctarget-cpu=znver4
find target/release -name '*.s'                  # Cargo writes it under a hashed directory
```

Traps, each reproduced on 1.100:

* **`lto = "fat"` or `"thin"` hides optimization in library listings.** With LTO in the
  profile, the library's own assembly is the pre-link state and loop vectorization has
  not run yet: a loop that is vectorized in the final binary shows as scalar under
  `cargo asm --lib`. Inspect a **linked artifact** (`--bin`, `--example`, `--bench`), or
  run `llvm-objdump -d` on the binary, or pass `--config 'profile.release.lto=false'`
  for a quick look and confirm on the binary afterwards.
* **Small public functions vanish from a library listing.** rustc marks small functions
  as inlinable across crates and emits no standalone copy. Add `#[inline(never)]` to the
  function under study (and remove it after), or inspect the caller.
* **Generic functions exist only where instantiated.** Look in the crate that calls them
  with concrete types.
* **Prevent the benchmark from being folded away**: pass inputs and results through
  `std::hint::black_box`.
* `cargo asm --mca` needs an unversioned `llvm-mca` on `PATH`. The `llvm-tools` rustup
  component does **not** ship `llvm-mca`; install it from the system LLVM packages. A
  system `llvm-mca` older than rustc's LLVM can reject new directives (`.prefalign`):
  filter them (`grep -v '\.prefalign' k.s | llvm-mca -mcpu=…`).

**`llvm-mca` input.** Default to cutting the hot loop (label to backward jump) out of
the listing by hand. Region markers suit only a loop written with explicit intrinsics,
placed as the first and last statement of its body; on an auto-vectorized loop they
either block vectorization (inside) or enclose the preheader and remainder too
(around). Always read the marked region before trusting the report: the compiler can
move an instruction past a marker (`asm-uarch-and-simd.md` §5).

```rust
use core::arch::asm;
for b in blocks {
    // SAFETY: assembler comments only; no instructions are emitted.
    unsafe { asm!("# LLVM-MCA-BEGIN body", options(nomem, nostack, preserves_flags)) };
    let v = unsafe { _mm512_loadu_pd(b.as_ptr()) };
    acc = _mm512_fmadd_pd(v, v, acc);
    unsafe { asm!("# LLVM-MCA-END body", options(nomem, nostack, preserves_flags)) };
}
```

Markers are instrumentation: keep them on a branch or behind a `cfg`, not in shipped
code.

Other views: `cargo asm --llvm` (optimized IR; shows `noalias`, bounds-check branches,
and vector types before instruction selection), `cargo +nightly rustc -- -Zprint-type-sizes`
(layout and padding of every type), `cargo llvm-lines` and `cargo bloat` for
monomorphization and size (neither was run when this file was written).

---

## 3. Auto-vectorization in Rust

Ask the compiler what happened:

```sh
cargo rustc --release --lib --config 'profile.release.lto=false' -- -Cremark=loop-vectorize
```

`-Cremark` needs debug info for source locations (`debug = "line-tables-only"` or
`-Cdebuginfo=1`). Under an LTO profile it prints nothing for a library, because the
vectorizer has not run yet; hence the `lto=false` override. `-Cremark=all` adds SLP and
inlining remarks.

What rustc gives the vectorizer, and what it withholds:

* **Aliasing is already proven.** `&mut [T]` and `&[T]` arguments are `noalias`, so the
  runtime overlap check that C needs `restrict` for does not arise. Raw pointers and
  `UnsafeCell` lose this.
* **Floating-point reductions are not reordered**, so a plain float sum or dot product
  stays scalar on x86-64. Rust has no fast-math mode; the loop keeps strict
  left-to-right order ("cannot prove it is safe to
  reorder floating-point operations"). Options, in order:
  1. **Independent accumulators with a fixed lane count** (`chunks_exact(8)` into
     `[f64; 8]`, then combine). The order is defined by the source, so results are
     reproducible across targets.
  2. **`algebraic_add`/`algebraic_mul`/…** on `f32`/`f64` (stable since 1.98) permit
     reassociation for that operation only; a reduction written with them vectorizes.
     The result may differ between compiler versions and targets, so do not use them
     where bit-identical output is required.
* **FMA is never formed implicitly.** `a * x + y` compiles to a separate multiply and
  add even with `+fma`. `a.mul_add(x, y)` emits `vfmadd…` when the `fma` target feature
  is enabled, and **calls the libm `fma` function when it is not**, which is far slower
  than the unfused form. Use `mul_add` only in code compiled with the feature (a target
  baseline or a `#[target_feature]` function).
* **Bounds checks block vectorization** when they stay inside the loop (a
  `panic_bounds_check` call per iteration). Remove them without `unsafe`:
  * iterate (`iter().zip()`, `chunks_exact`, `as_chunks`) instead of indexing;
  * re-slice once before the loop (`let a = &a[..n]; let b = &b[..n];`);
  * take fixed-size arrays (`&[f64; 64]`, `first_chunk::<N>()`) so lengths are constants.
* **Integer loops vectorize**, including wrapping reductions. With overflow checks on,
  `+` carries a panic branch that blocks it; use `wrapping_add` where wrap is the
  intended meaning.
* **Iterator chains** usually vectorize as well as index loops, but `chain`, `flat_map`,
  and `step_by` often do not. Check the listing.
* **Branch hints:** `#[cold]` on error constructors, `std::hint::cold_path()` in a rare
  arm, `std::hint::select_unpredictable(cond, a, b)` to request a conditional move for a
  data-dependent choice.

---

## 4. Explicit SIMD

**Layout first.** Vector data lives in contiguous slices of plain numeric types. For
aligned blocks use `#[repr(C, align(64))] struct Block([f64; 8]);`. `Vec<f64>` is only
8-byte aligned, so either store `Vec<Block>` or use unaligned loads (no penalty on
aligned data on current cores).

**Stable `std::arch` intrinsics** with a `#[target_feature]` function and one runtime
check at the dispatch point:

```rust
use std::arch::x86_64::*;

#[target_feature(enable = "avx512f")]
fn sum_sq_avx512(xs: &[Block]) -> f64 {
    let mut acc0 = _mm512_setzero_pd();
    let mut acc1 = _mm512_setzero_pd();
    let mut pairs = xs.chunks_exact(2);
    for p in &mut pairs {
        // SAFETY: `Block` is 64 bytes, 64-byte aligned, and initialized.
        let (a, b) = unsafe { (_mm512_load_pd(p[0].0.as_ptr()), _mm512_load_pd(p[1].0.as_ptr())) };
        acc0 = _mm512_fmadd_pd(a, a, acc0);   // two accumulators cover the FMA latency
        acc1 = _mm512_fmadd_pd(b, b, acc1);
    }
    for b in pairs.remainder() {
        // SAFETY: as above.
        let a = unsafe { _mm512_load_pd(b.0.as_ptr()) };
        acc0 = _mm512_fmadd_pd(a, a, acc0);
    }
    _mm512_reduce_add_pd(_mm512_add_pd(acc0, acc1))
}

pub fn sum_sq(xs: &[Block]) -> f64 {
    if is_x86_feature_detected!("avx512f") {
        // SAFETY: the feature was detected at run time.
        unsafe { sum_sq_avx512(xs) }
    } else {
        sum_sq_scalar(xs)
    }
}
```

* A `#[target_feature]` function can be a **safe `fn`**; inside it, intrinsics that take
  values are safe calls. Only pointer-taking intrinsics (loads, stores, gathers) and the
  call *into* the function from code without the feature need `unsafe`. This keeps the
  `unsafe` surface to the dispatch point and the memory accesses.
* **Dispatch once, outside the hot loop**, and call a whole kernel per dispatch. A
  `#[target_feature]` function is not inlined into a caller that lacks the feature, so a
  per-element dispatch pays a call each time. Cache the choice in a function pointer or
  an enum when the check itself shows up.
* **Masked tail:** `_mm512_maskz_loadu_pd(k, ptr)` reads only the selected lanes;
  masked-off lanes do not fault. For `n` remaining elements with `n <= 8`, compute
  `k = ((1u16 << n) - 1) as __mmask8`; the shift must be done in a type wider than the
  mask, or `n == 8` overflows.
* **Portable SIMD:** `std::simd` (`f64x8`, `Simd<T, N>`) is nightly-only
  (`#![feature(portable_simd)]`). On stable, a wrapper crate (`wide`, `pulp`,
  `multiversion`, `safe_arch`) gives portable types or dispatch macros; none was run
  when this file was written, and a new dependency needs the usual review.
* **Every intrinsic kernel keeps a scalar reference and a test that compares them** over
  random and edge inputs (empty, one element, one short of a block, NaN and infinity
  where they can occur). Run the tests under Miri where it supports the intrinsics used,
  and on a CPU without the feature (or with the detection forced off) to exercise the
  fallback.

---

## 5. Profile-guided optimization

PGO feeds measured branch and call frequencies into inlining, block layout, and
hot/cold splitting. Typical gains are larger on branchy code (parsers, interpreters,
servers) than on tight numeric kernels. Apply it last, to an already-tuned binary.

```sh
PGO="$PWD/target/pgo-data"                      # absolute path
HOST=$(rustc -vV | sed -n 's/host: //p')
PROFDATA="$(rustc --print sysroot)/lib/rustlib/$HOST/bin/llvm-profdata"   # rustup component add llvm-tools

RUSTFLAGS="-Cprofile-generate=$PGO" cargo build --release --target-dir target/pgo-gen
./target/pgo-gen/release/app <representative workload 1>
./target/pgo-gen/release/app <representative workload 2>
"$PROFDATA" merge -o "$PGO/merged.profdata" "$PGO"
RUSTFLAGS="-Cprofile-use=$PGO/merged.profdata -Cllvm-args=-pgo-warn-missing-function" \
    cargo build --release --target-dir target/pgo-use
```

* **Use the `llvm-profdata` from the Rust toolchain**, not the system one. The raw
  profile format is tied to the LLVM version: a system `llvm-profdata` 20 refuses
  profiles from rustc's LLVM 23 ("raw profile version mismatch").
* **Use an absolute profile path.** A relative path is resolved against the working
  directory of the *instrumented process* at exit, so profiles land wherever the binary
  was run from.
* **The workload decides the result.** Profile the production mix, not the unit tests
  and not a single microbenchmark; a profile from the wrong workload moves the real hot
  path into cold sections. Keep the workload script in the repository and re-profile
  when the code or the mix changes; a stale profile silently loses its effect.
* The instrumented binary is slower and must exit normally to write its profile. A
  process that aborts (a panic under `panic = "abort"`, or a kill signal) writes
  nothing.
* Keep every other flag identical between the generate, use, and baseline builds, then
  compare baseline against PGO under the paired harness. Re-run the test suite on the
  PGO binary.
* `cargo pgo` (the `cargo-pgo` crate) wraps these steps and adds BOLT post-link layout;
  neither `cargo-pgo` nor BOLT was run when this file was written.

---

## 6. Measure

| Need | Tool |
| --- | --- |
| Statistical microbenchmarks | `criterion` or `divan`, with `black_box` on inputs and outputs and an asserted checksum |
| Deterministic instruction counts for CI | `valgrind --tool=cachegrind --cache-sim=no ./bin` (`I refs`), or the `iai-callgrind` harness (not run here) |
| On-CPU profile | `perf record -e cycles:pp --call-graph dwarf`, `samply`, `cargo flamegraph` (the last two not run here); needs `debug = "line-tables-only"` or more |
| Per-instruction events | `perf annotate` (`asm-uarch-and-simd.md` §6) |
| Allocation counts | `dhat` heap profiler crate, or a counting `#[global_allocator]` test (see the lints-and-profiles guidance in the Rust coding standards) |

Symbols in `perf` output are mangled unless `perf` was built with Rust demangling; pipe
through `rustfilt` when they are (not run here).

---

## 7. Checklist

| Smell | Fix |
| --- | --- |
| "It does not vectorize" judged from `cargo asm --lib` under an LTO profile | Inspect the linked binary or an `--example`/`--bench` artifact |
| Float sum or dot product expected to vectorize by itself | Fixed-lane accumulators, or `algebraic_*` where bit-identical output is not required |
| `mul_add` in code built for the default x86-64 baseline | Enable `fma` for that code path, or write `a * b + c` |
| `panic_bounds_check` inside the hot loop | Iterate, re-slice once, or take fixed-size arrays |
| `is_x86_feature_detected!` inside the loop | Dispatch once per kernel call |
| `-Ctarget-cpu=native` in a shipped build | Named baseline (`x86-64-v3`) or runtime dispatch |
| PGO merge fails or profiles are missing | Toolchain `llvm-profdata`; absolute `-Cprofile-generate` path; clean process exit |
| PGO profile gathered from tests or one benchmark | Scripted production-like workload, re-run when code changes |

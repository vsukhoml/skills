# Performance, SIMD, and Lock-Free Concurrency

Load this file when the task is on a measured hot path: SIMD vectorization, lock-free or multi-core data structures, branch and instruction-cache tuning, or low-latency numeric kernels. The layout and mutex rules that apply to all code stay in `references/c.md` §5.

## Contents

1. SIMD vectorization
2. Lock-free concurrency and parallel loops
3. Math, branches, and instruction-cache layout
4. Review questions

## 1. SIMD vectorization

- Prefer `SoA` (Struct-of-Arrays) layouts so vector loads (`_mm256_load_ps`, `_mm512_loadu_si512`, ARM NEON `vld1q_*`) fetch packed lanes directly without gather instructions.
- Pad allocated array capacities up to a multiple of the SIMD register width (e.g., 64 bytes) so hot loops can process full registers without scalar tail branches, or use masked operations (`_mm512_maskz_loadu_epi32`) for the tail.
- Prefer branchless masked blends (`_mm256_blendv_epi8`, `_mm512_mask_add_*`) over data-dependent branches inside vectorized loops.
- Verify codegen and auto-vectorization in assembly (`objdump -d -S -M intel`, Compiler Explorer); drop to intrinsics only when the compiler falls short. For the full method (vectorizer remarks, `llvm-mca` region markers and how to read the report, per-instruction `perf annotate`, tail and alignment rules), use the performance-engineering guidance on reading assembly, microarchitecture simulation, and the SIMD ladder.

## 2. Lock-free concurrency and parallel loops

- For single-producer/single-consumer paths, use a cache-line-padded SPSC ring buffer with `<stdatomic.h>` `atomic_load_explicit(..., memory_order_acquire)` and `atomic_store_explicit(..., memory_order_release)` (caching the remote index locally until full/empty to avoid cross-core cache-coherency traffic on every item).
- Under high multi-thread contention where CAS (`atomic_compare_exchange_weak_explicit`) loops would spin and waste cycles, use per-core sharding, batching, or wait-free `helping`.
- For data-parallel batch loops, use `OpenMP` when its barrier/thread-pool overhead is amortized across sufficient work; drop to pinned `pthreads` (`pthread_setaffinity_np`) for sub-microsecond real-time pipelines.
- In low-latency engines, back startup allocations with `mmap` + `MAP_HUGETLB` / `madvise(..., MADV_HUGEPAGE)` and `mlockall(MCL_CURRENT | MCL_FUTURE)` to eliminate page faults and TLB misses.

## 3. Math, branches, and instruction-cache layout

- **Fast bounded random / scaling without division:** Map a 32-bit value `rnd` into `[0, N)` via `((uint64_t)rnd * (uint64_t)N) >> 32` (Lemire's fast range) instead of `%`, and use multiplicative inverses (`libdivide` techniques) for runtime-invariant non-power-of-2 divisors.
- **Floating-point precision discipline:** Do not mix `float` and `double` (`1.0f` vs `1.0`, `-Wdouble-promotion`). Use `-fno-math-errno -ffp-contract=fast` for FMA generation when appropriate, but **never enable blanket `-ffast-math`** on code that checks `isnan()`/`isinf()` or requires deterministic IEEE 754 results (since `-ffinite-math-only` makes NaN/Inf checks undefined behavior).
- **Branch prediction & cold splitting:** Use `__builtin_expect(!!(cond), 0)` for rare error checks. When branching on random data, prefer conditional moves (`?:`); `__builtin_unpredictable(cond)` is Clang-only (GCC rejects it), so wrap it in a macro that expands to `(cond)` elsewhere. Extract slow error-reporting, logging, and fallback paths into `__attribute__((noinline, cold))` helper functions so the hot path stays dense in L1 instruction cache.

## 4. Review questions

- How does this translate to assembly? Can the compiler auto-vectorize the inner loop, or should explicit SIMD intrinsics / masked operations be used?
- Are `<stdatomic.h>` memory orders (`acquire`/`release`/`relaxed`) minimal and sound, and does the code pass ThreadSanitizer?
- Is there any false sharing across threads? Are hot structs packed into 64-byte cache lines without padding holes?

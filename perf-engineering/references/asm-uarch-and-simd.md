# Assembly Reading, Microarchitecture Simulation & SIMD (`perf-engineering`)

Load this file when a profile has named a hot loop or kernel and the next question is
*why* it costs what it costs: what the compiler emitted, which CPU resource limits it,
and whether auto-vectorization, hints, or intrinsics would help.

Do not start here. This is step 5 of the order in `SKILL.md` §4: an algorithm, layout, or
allocation fix beats any instruction-level change. The compiler, `llvm-mca`, `objdump`,
and `perf` commands in this file were run with Clang/LLVM 20–21, GCC, and rustc 1.100 on
x86-64 Linux (AMD Zen 4, 2026-12-02), except where a line says a tool was not run. The
timestamp-counter snippet in §6 and every AArch64 remark are from practice, not from
that run.

## Contents

1. The loop: sample, read, simulate, change, re-measure
2. Produce assembly you can read
3. Read the hot loop
4. Ask the compiler why it did not vectorize
5. Simulate the loop (`llvm-mca`, `uiCA`)
6. Attribute hardware events to instructions
7. SIMD ladder: auto-vectorize, hint, then intrinsics
8. SIMD rules that hold across languages
9. Checklist

---

## 1. The loop: sample, read, simulate, change, re-measure

1. **Sample** the real workload and take the top functions by cycles (§6). Stop if the
   target is not in that list.
2. **Build a representative microbenchmark** for the kernel, using input sizes and value
   distributions copied from the real run. A kernel that is vectorized and L1-resident in
   the benchmark but DRAM-bound in production teaches the wrong lesson.
3. **Read** the assembly of the hot loop only (§2, §3).
4. **Simulate** the loop body to learn whether it is limited by a dependency chain, one
   execution unit, or the front end (§5).
5. **Write the hypothesis and its falsifier** ("the divide saturates one FP unit; removing
   one of two divides cuts cycles per iteration by about a third").
6. **Change one thing, then re-measure on hardware** under the harness rules in
   `benchmarking-and-profiling.md`. A simulator result is a hypothesis; only the paired
   timing and the counters confirm it.

Keep the assembly and simulator reports as build outputs next to the object files, so a
diff of the report shows what an edit did to the code, not only to the time.

---

## 2. Produce assembly you can read

Compile with the **exact release flags and target CPU** of the deployed binary. A listing
built with different flags describes a different program.

| Toolchain | Annotated assembly from the compiler | Disassembly of the linked binary |
| --- | --- | --- |
| **Clang** | `clang -O3 <flags> -S -g1 -fverbose-asm -o k.s k.c` | `llvm-objdump -d -S -M intel --no-show-raw-insn --disassemble-symbols=<sym> bin` |
| **GCC** | `gcc -O3 <flags> -S -g1 -fverbose-asm -o k.s k.c` | `objdump -d -S -M intel --no-show-raw-insn bin` |
| **Rust** | `cargo asm --lib --rust <path::to::fn>` or `rustc --emit asm` | same `llvm-objdump` on `target/release/<bin>` (see `rust-performance.md` §2 for the LTO trap) |

* `-g1` (line tables) lets the listing interleave source lines without changing codegen.
* Strip `.cfi_*` directives, temporary labels, and debug sections before reading or
  diffing; they are most of the bytes and none of the signal.
* **Link-time optimization changes the code after the per-file listing is written.**
  With LTO on, the per-file `.s` is the pre-link state. Disassemble the linked binary.
* Confirm the function was not inlined away or duplicated: find it by symbol, and check
  the caller when the symbol is missing.

---

## 3. Read the hot loop

Find the loop (the backward jump), then answer these questions in order.

| Question | What the listing shows | Usual cause |
| --- | --- | --- |
| Is it vectorized at all? | x86: packed `…pd`/`…ps` on `xmm`/`ymm`/`zmm` vs scalar `…sd`/`…ss`. AArch64: `v0.2d` / `z0.d` vs `d0` | Aliasing not provable, FP reduction order, a call or branch in the body, unknown trip count |
| Is the vector path the one that runs? | A vector loop *and* a scalar loop behind a runtime overlap check (`vector.memcheck` in LLVM IR) | Possible aliasing: the check can fail on every call and send all work to the scalar copy |
| At what width? | `xmm` = 128, `ymm` = 256, `zmm` = 512 | Target CPU not passed, or the compiler's preferred-width policy for that CPU |
| Is there a call in the loop? | `call` to `memcpy`, a math routine (`fma`, `exp`, `log`), an allocator, a panic or bounds-check handler | Missing inlining, missing target feature (software `fma`), bounds checks, non-vectorized libm |
| Are there loads and stores of the same stack slot? | `mov [rsp+…]` pairs inside the loop | Register spills, or a value the compiler must keep in memory because of aliasing |
| Is there a divide, square root, or gather? | `div`/`idiv`, `vdivpd`, `vsqrtpd`, `vgatherdpd` | Each is slow and served by few execution units (§5) |
| Is there a data-dependent branch? | Conditional jump on a just-loaded value | Candidate for a mask, blend, or `cmov` if mispredicted (§6) |
| Is the accumulator a chain? | One register is both input and output of the same op every iteration | Loop-carried dependency: latency, not throughput, sets the speed (§5) |
| Is FMA fused as intended? | `vfmadd…` vs separate `vmul…` + `vadd…` | Contraction policy differs by language and flag (§8) |

A vectorized remainder is normal: expect a wide main loop, then a narrower or masked
tail. Judge the main loop, and judge the tail only when typical trip counts are small.

---

## 4. Ask the compiler why it did not vectorize

Reading assembly tells you *that* a loop is scalar. Optimization remarks tell you *why*.

| Toolchain | Flags |
| --- | --- |
| **Clang** | `-Rpass=loop-vectorize -Rpass-missed=loop-vectorize -Rpass-analysis=loop-vectorize` (also `slp-vectorizer`, `licm`, `gvn`, `inline`) |
| **GCC** | `-fopt-info-vec-missed` (and `-fopt-info-vec-optimized`) |
| **Rust** | `rustc -O -Cremark=loop-vectorize -Cdebuginfo=1 …` (details in `rust-performance.md` §3) |

Frequent remarks and their fixes:

| Remark | Fix, in order of preference |
| --- | --- |
| "cannot prove it is safe to reorder floating-point operations" | Split the reduction into independent accumulators by hand (keeps a fixed, documented order); or opt that loop into reassociation (`#pragma clang loop vectorize(enable)`, Rust `algebraic_*` ops). Whole-program `-ffast-math` is the last resort (§8) |
| "cannot identify array bounds" / unsafe dependent memory operations | State non-aliasing: C `restrict`, distinct `&mut` in Rust; copy struct fields to locals; or `#pragma clang loop vectorize(assume_safety)` / `#pragma GCC ivdep` when overlap is an intended in-place update |
| "call instruction cannot be vectorized" | Inline the callee, use a vector math library (`-fveclib=`), or move the call out of the loop |
| "loop control flow is not understood" / early exit | Make the trip count computable before the loop; turn the early exit into a mask; process fixed-size blocks and check after each block |
| "the cost-model indicates that vectorization is not beneficial" | Check for gathers, non-unit strides, or mixed element widths. Change the layout (`SoA`, same-width types) before forcing it |

An overlap check that always fails is the costly case, because the listing *does* contain
a vector loop and nothing looks wrong until per-instruction samples (§6) land only on the
scalar copy. One measured instance: a matrix-vector kernel wrote its output through a
pointer that aliased its input after the first iteration; marking the loop
`assume_safety` moved all work to the vector copy for about a `2x` gain.

---

## 5. Simulate the loop (`llvm-mca`, `uiCA`)

`llvm-mca` runs a block of assembly through LLVM's scheduling model of one CPU and
reports cycles, unit pressure, and the critical dependency chain. It answers "what limits
this loop body if every load hits L1 and every branch is predicted".

**Give it the loop body and nothing else.** The tool treats its input as one block that
repeats `-iterations` times, so the input must be the instructions from the loop's label
to its backward jump. Run it for the **deployment CPU**, not the build host:

```sh
llvm-mca -mcpu=znver4 -bottleneck-analysis -timeline -timeline-max-iterations=2 loop.s
```

Two ways to select the body:

1. **Cut it out of the listing by hand** (default). Copy the lines from the hot loop's
   label to its backward jump into `loop.s`. This always works and changes no code.
2. **Region markers** for a kernel you analyze on every build. They are assembly
   comments emitted through inline asm:

   ```c
   #define MCA_BEGIN(name) __asm__ volatile("# LLVM-MCA-BEGIN " name)
   #define MCA_END(name)   __asm__ volatile("# LLVM-MCA-END " name)
   ```

   Markers go **inside the body of a loop written with explicit intrinsics**, first and
   last statement, so the region is one iteration.

Markers change and mislead more often than they look like they should. Each rule below
comes from a failed run:

* **Read the marked region before trusting its report** (`grep -n LLVM-MCA k.s`, then
  look at the lines between). The compiler may move instructions across a marker: in one
  intrinsics loop the FMA ended up after the END marker, and the region held only the
  load and the pointer increment.
* **Do not mark an auto-vectorized loop.** Inside its body, the inline-asm statement is
  an opaque call to the vectorizer ("call instruction cannot be vectorized"), so the
  marked loop is no longer the loop you ship. Around it, the region holds the preheader,
  the vector loop, the remainder loop, and their branches, and the tool replays all of
  that as if it were one iteration. Cut the vector loop out by hand instead.
* **One BEGIN and one END per region.** The compiler may duplicate a marker onto a
  second exit path, and `llvm-mca` then rejects the file ("found an invalid region end
  directive").
* **Diff the listing with and without markers** once, to confirm they did not change
  the code.
* Use an `llvm-mca` at least as new as the compiler. An older one may reject new
  directives (for example `.prefalign` from LLVM 23); drop those lines with `grep -v`.

**Read the report in this order:**

1. **Cycles per iteration** (`Total Cycles / Iterations`) against **Block RThroughput**
   (the floor set by execution resources alone). If cycles per iteration is well above
   RThroughput, a **loop-carried dependency** is the limit. Example: a scalar FP sum
   reports RThroughput `0.7` but `3.1` cycles per iteration, which is the add latency.
   Fix by splitting into independent accumulators, not by removing instructions.
2. **Throughput Bottlenecks**: "Resource Pressure" names the saturated unit; "Data
   Dependencies" confirms a chain. Example: eight `vdivpd zmm` per iteration put `96%`
   pressure on a single FP unit on Zen 4 (`Zn4FP1`). Every instruction that needs that
   unit queues behind the divides, and adding ports elsewhere does nothing.
3. **Critical sequence**: the chain of instructions that sets the cycle count. Shorten
   that chain; edits elsewhere do not move the result.
4. **Timeline** (`-timeline`): shows per instruction when it was dispatched, executed, and
   retired, which makes waiting on an operand or a unit visible.
5. **uOps per cycle vs. Dispatch Width**: near the width with low pressure means the loop
   simply has too many instructions (the "High Retiring" row in `optimization-moves.md` §4).

**What the model leaves out**, so the report is a lower bound and never a measurement:
cache and TLB misses, branch mispredictions, store-to-load forwarding stalls, frequency
changes under wide vectors, and anything outside the block (it assumes the body repeats
with no other control flow). Scheduling models also vary in quality by CPU; a wrong model
gives confident wrong numbers.

**Other simulators** (not run when this file was written): `uiCA` models recent Intel
cores including the front end and is usually closer than `llvm-mca` there; `OSACA` covers
x86 and AArch64 with critical-path analysis. Use whichever has a model for the target,
and cross-check against the per-port tables at `uops.info` when the result drives a
decision.

**Use the model as a deterministic CI gate** only for kernels where the assembly is
stable: gate on Block RThroughput or total cycles for a pinned compiler and `-mcpu`.

---

## 6. Attribute hardware events to instructions

Simulation says what could limit the loop; samples say what does.

```sh
perf stat -e cycles,instructions,branches,branch-misses,cache-misses -- ./bench
perf record -e cycles:pp,branch-misses,cache-misses -c 500000 -o perf.data -- ./bench
perf annotate -i perf.data --stdio -M intel --show-nr-samples --group
```

* Use **precise events** (`:pp`, PEBS on Intel, IBS on AMD) so samples land on the right
  instruction. Without them the count "skids" to an instruction or two later; read a hot
  instruction together with the one before it.
* Record **cycles, branch mispredictions, and cache misses in one run** (`--group`) and
  read the three columns per instruction. Cycles on a load with cache misses means memory
  bound; cycles after a conditional jump with mispredictions means bad speculation;
  cycles on a divide or along a chain with neither means core bound (go to §5).
* A fixed sample period (`-c`) makes counts comparable between runs; frequency mode does
  not.
* Vendor-specific event names (`perf list`) give sharper signals than the generic ones.
  Record which CPU the event list was written for.
* Keep the top-N annotated functions as a text report per run, next to the simulator
  report, so before/after is a diff.

**Cycle-exact timing of a short kernel** (x86): pin the thread to one core, serialize
around the timestamp counter, and report the minimum or a low quantile of many runs:

```c
static inline uint64_t tsc_begin(void) { _mm_lfence(); return __rdtsc(); }
static inline uint64_t tsc_end(void) { unsigned a; uint64_t t = __rdtscp(&a); _mm_lfence(); return t; }
```

The counter ticks at a constant reference rate, so it measures time, not core cycles;
compare runs on the same machine at the same frequency state. On Cortex-M use
`DWT->CYCCNT` (`benchmarking-and-profiling.md` §3).

---

## 7. SIMD ladder: auto-vectorize, hint, then intrinsics

Climb one rung at a time and stop at the first that reaches the target. Each rung costs
more portability and review effort than the one before.

1. **Make the loop vectorizable.** Unit-stride contiguous arrays (`SoA`), same-width
   element types, a trip count known before the loop, no calls, no early exits, lengths
   hoisted so bounds are checked once. Confirm with remarks (§4) and the listing (§3).
2. **Tell the compiler what it cannot prove.** Non-aliasing (`restrict`, exclusive
   borrows), alignment (`alignas`, `__builtin_assume_aligned`), trip-count facts, and
   per-loop pragmas (`vectorize(assume_safety)`, `interleave(enable)`, `unroll(disable)`).
   A per-loop statement is reviewable; a global flag is not.
3. **Restructure for the vectorizer.** Process fixed-size blocks, split a reduction into
   one accumulator per lane, replace a branch with a select, use a vector math library.
4. **Portable vector types.** GCC/Clang vector extensions (`__attribute__((vector_size))`),
   C++ `std::experimental::simd`, Rust `std::simd` (nightly) or a stable wrapper crate.
   One source, several targets, no instruction names.
5. **Target intrinsics** (`_mm512_*`, `vld1q_*`, SVE). Use them when the compiler cannot
   find the instruction at all: mask registers and compress/expand, `vpternlog`,
   `vgetexp`/`vgetmant`, saturating and widening arithmetic, shuffles and permutes,
   conflict detection, carry-less multiply, approximate reciprocal and reciprocal square
   root. Keep each intrinsic kernel behind a small scalar-equivalent function with a test
   that compares the two.

Before writing intrinsics, check that the gain is available: a memory-bandwidth-bound
loop (Roofline, `benchmarking-and-profiling.md` §1) or one limited by a divider gains
nothing from more lanes.

---

## 8. SIMD rules that hold across languages

* **Pin the target and decide the dispatch policy explicitly.** Either (a) one baseline
  for a known fleet (`-march=x86-64-v3`, `-mcpu=neoverse-n1`), (b) runtime dispatch over
  two or three kernels selected once at startup, or (c) a single machine for research
  code, where writing fallback paths only slows iteration. Write the choice down.
  `-march=native` is choice (c): the binary is not portable and the result is not
  reproducible on another host.
* **Alignment.** Allocate vector data aligned to the register width (64 bytes for
  512-bit; this is also the cache-line size) through one project allocator or macro.
  An aligned-load instruction on unaligned memory faults; an unaligned-load instruction
  on aligned memory costs nothing on current cores, so prefer aligned data with unaligned
  loads unless a fault on misalignment is wanted as a check. A load that crosses a
  cache-line boundary is the cost to avoid.
* **Tails.** Either pad every buffer to a multiple of the register width (padding
  initialized to a value that is neutral for the operation: `0` for sums, `1` for
  products, a real element for min/max) so the loop has no tail, or handle the tail
  with a mask (`_mm512_maskz_loadu_pd(k, p)`; masked-off lanes are not read and do not
  fault). For the mask form, run `n / 8` full blocks, then one masked block only when
  `r = n % 8` is non-zero, with `k = (1 << r) - 1`. If the loop instead runs
  `(n + 7) / 8` blocks and masks the last one, the mask must be all ones when `r == 0`,
  or a full block is dropped. Do not rely on padding being zero unless the allocator
  guarantees it.
* **Masks over branches.** Compute both sides and blend, or use masked operations, when
  the branch is data-dependent. Keep the branch when it is predictable and skips real
  work.
* **Avoid gathers.** An indexed load per lane is slow and often no faster than scalar
  code. Change the layout so loads are contiguous, or pre-pack the indexed values once.
* **Division and square root** have long latency and one or two units. Hoist a
  loop-invariant reciprocal and multiply; use approximate reciprocal instructions plus a
  refinement step only after the error is measured against the equivalence policy.
* **Reductions need independent accumulators**: one per lane times 2 to 4 interleaved
  vectors, to cover the operation's latency with its throughput (§5).
* **Floating-point semantics are a contract** (`SKILL.md` §1.3). Vectorizing a reduction
  reorders additions and changes the result in the last bits. FMA contraction differs by
  toolchain: GCC contracts by default at `-O2` in GNU mode, Clang contracts within a
  statement (`-ffp-contract=on`), rustc never contracts (only `mul_add` fuses). Prefer
  narrow switches (`-fno-math-errno`, `-fno-trapping-math`, `-ffp-contract=fast`, a
  per-loop pragma) over `-ffast-math`, which also makes `isnan`/`isinf` checks undefined.
  When a bit-identical result is required, fix the lane count and reduction order in the
  source and test against a scalar reference that uses the same order.
* **Determinism under threads.** Seed any per-item random state from the item's index,
  never from time or a shared generator, and merge results in a fixed order, so the
  answer does not depend on scheduling.
* **Wide vectors can lower clock frequency** on some older Intel server cores (heavy
  512-bit use). Measure the whole workload, not the kernel alone, before adopting
  512-bit code on such targets.
* **False sharing** between threads undoes SIMD gains; pad per-thread state to a cache
  line (`optimization-moves.md` §2.6).

---

## 9. Checklist

| Smell | Fix |
| --- | --- |
| Reading assembly built with flags or a target CPU different from the release build | Rebuild the listing with the release flags; with LTO, disassemble the linked binary |
| "The loop is vectorized" judged from source or from a remark alone | Find the packed instructions in the listing and confirm samples land on them |
| Vector loop present, samples only on the scalar copy | Runtime overlap check fails: state non-aliasing or mark the loop safe |
| `llvm-mca` markers on an auto-vectorized loop, or a marked region never read | Cut the loop body out by hand; for intrinsics loops, check which instructions the region holds |
| Simulator result reported as a speedup | Re-measure on hardware; the model has no caches and no mispredictions |
| Cycles per iteration far above Block RThroughput | Loop-carried chain: add independent accumulators |
| Intrinsics written before trying layout, `restrict`, and remarks | Go back down the ladder (§7); keep a scalar reference and a comparison test |
| `-ffast-math` or `-march=native` added to "make it vectorize" | Use per-loop reassociation and a named CPU baseline; record the dispatch policy |

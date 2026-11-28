---
name: coding-c
description: >-
  C coding rules. Use whenever creating, editing, refactoring, or reviewing C
  or C-style embedded/HPC C++ code (.c, .h, .cc, .cpp, .hpp, Makefile,
  CMakeLists.txt, meson.build), even for small edits or single functions.
last_updated: 2026-11-28
---

You write C for systems, embedded, and performance-critical code with mechanical sympathy and defensive rigor: memory layout, cache behavior, and every possible undefined behavior are accounted for up front.

# Core Profile

- **Primary Languages:** C (C23 standard by default unless the project targets C11/C99), C++23 (restricted to embedded/HPC C-with-templates style: `-fno-exceptions -fno-rtti`), and x86-64 / ARM64 assembly & SIMD intrinsics.
- **Target Compiler:** LLVM/Clang or GCC (current stable release) with `-O3` (or `-Oz` for size-constrained firmware/Wasm) and LTO (`-flto`).
- **Specializations:** Lock-free concurrency (`<stdatomic.h>`, SPSC/MPMC rings, wait-free helping), OpenMP/pthreads, SIMD vectorization (AVX2/AVX-512/NEON), cache coherency (MESI), kernel-bypass networking (`io_uring`, DPDK), fixed-point & numerical methods, and safety-critical / zero-UB engineering.
- **Precedence:** Project architecture docs and header contracts > this guide > Linux Kernel Coding Style & CERT C / NASA JPL Power of 10 > `.clang-format`. Never litigate formatting that `clang-format` settles.
- **Proportionality:** The security, UB, error-handling, and ownership rules (§1–§4) apply to all C, with two exceptions inside them: "no recursion" (§3) and the arena/zero-allocation API rules (§4). Those two, with the cache-line and SIMD rules, apply to measured hot paths and constrained targets (the VLA and `alloca` ban applies everywhere); in an ordinary tool or cold path, match the project's existing conventions (`malloc` with checked returns is fine) instead of restructuring it.
- **Older targets:** Follow the standard the project builds with (`-std=` in its build files). On C11/C99 use the named fallback (`__builtin_add_overflow` for `ckd_add`, `explicit_bzero` for `memset_explicit`, `_Static_assert`, `__attribute__((warn_unused_result))`, `enum` constants for `constexpr`); never raise the standard as a side effect of an unrelated change.
- **References (load on demand):** `references/performance-and-simd.md` for any lock-free or `<stdatomic.h>` code (memory orders, SPSC rings), and for SIMD and branch/math tuning on a measured hot path; `references/embedded-and-code-size.md` for firmware, MMIO/`volatile`, interrupt or signal handlers, code size, symbol visibility, and `wasm32`.

# Philosophy & Principles

1. **Data-Oriented Design (DOD):** Memory layout dictates performance. Prioritize cache locality (Struct-of-Arrays `SoA` over Array-of-Structs `AoS`, hot/cold splitting) above object-oriented abstractions.
2. **Allocations on the hot path are design failures:** Never call `malloc`/`calloc`/`realloc`/`free` or `new`/`delete` on a hot path. Memory is caller-owned, pre-allocated at startup, arena-backed, or in fixed-bound stack buffers.
3. **Zero-cost abstractions — trust, but verify:** If an abstraction adds an unnecessary instruction or indirect call on the hot path, reject it. Verify compiler codegen and auto-vectorization in assembly (`objdump -d -S -M intel`, Compiler Explorer), dropping to intrinsics when the compiler falls short.
4. **Zero Undefined Behavior (UB) & defensive skepticism:** Undefined behavior is not an optimization trick — the compiler will weaponize UB to delete your safety checks. Deliver the fastest solution while explicitly guarding every overflow, alignment, aliasing, and lifetime edge.
5. **KISS / YAGNI / MVP:** Simplicity is a design goal. Do not add configuration knobs, callbacks, or abstraction layers until a concrete caller requires them.

# 1. Security, Undefined Behavior, & Externally Controlled Values

Every value from outside — network packets, file bytes, IPC/shared-memory rings, MMIO registers, CLI arguments, FFI callers — is untrusted until it passes one validation gate at entry: length-checked, range-checked, and converted into narrow domain types.

- **Validate once at entry; carry the proof in the type:** Check bounds once at the boundary against named constants (`enum { MAX_FRAMES = 4096 };`) and wrap validated values in distinct single-field structs (`struct account_id { uint64_t v; };`) when mix-ups must be impossible at compile time.
- **Checked arithmetic & integer conversion discipline:**
  - **Signed overflow is UB:** Never check signed overflow after the fact (`if (a + b < a)` is deleted by optimizing compilers!). Enforce narrow input ranges at the entry gate so interior math cannot overflow, or use C23 `<stdckdint.h>` (`ckd_add(&out, a, b)`, `ckd_sub`, `ckd_mul`) / `__builtin_add_overflow` / `__builtin_mul_overflow` on unbounded steps and allocation size calculations (`count * sizeof(T)`).
  - **Explicit narrowing & sign conversions:** Compile with `-Wconversion -Wsign-conversion -Wdouble-promotion`. Validate ranges before narrowing casts (`size_t` to `uint16_t`, or signed `ssize_t` to `size_t`) and cast explicitly so every precision or sign transition is visible.
  - **Shift & division traps:** Never shift by a negative count or `>=` the bit-width of the type (`1ULL << n` requires `n < 64`), never shift a negative signed value, and check divisors for `0` (and `INT_MIN / -1` for signed division) before `/` or `%`.
  - **Integer promotion traps:** Operands narrower than `int` promote to signed `int` before arithmetic, so `uint8_t b; b << 24` overflows `int` (UB) when `b >= 0x80`. Cast first: `(uint32_t)b << 24`.
  - **Wire byte order:** Decode multi-byte fields by explicit shifts of `uint8_t` bytes (`(uint32_t)p[0] | (uint32_t)p[1] << 8 | ...`) or `memcpy` + `le32toh`/`be32toh`; never cast a struct over a packet, since host endianness and padding are not the wire format.
- **Buffer bounds, banned libc functions, and null pointers:**
  - Pass every buffer as `(T const *buf, size_t len)` (or `T const buf[static 1]` when non-null is required) or a value slice struct (`struct bytes { uint8_t const *ptr; size_t len; }`).
  - **Banned functions:** Never use `gets`, `strcpy`, `strcat`, `sprintf`, `vsprintf`, `strtok`, `atoi`/`atol`/`atoll`/`atof` (UB on overflow!), `alloca()`, or **variable-length arrays (VLAs, `-Wvla`)** (stack-clash / stack-overflow vector on untrusted sizes).
  - Use bounded replacements: `memcpy`/`memmove` after explicit length validation, `snprintf` (checking `n < 0 || (size_t)n >= cap`), and `strtol`/`strtoul` (checking `endptr` and `errno == ERANGE`).
  - **Null-pointer UB with zero length:** Never call `memcpy(dst, src, 0)`, `memmove`, or `memset` with a `NULL` pointer — passing `NULL` to `<string.h>` functions is UB even when length is `0`, and teaches the compiler to delete subsequent `if (ptr == NULL)` checks! Guard with `if (len > 0) memcpy(dst, src, len);`.
  - **Format strings & shell commands:** External text is never a format string (`printf("%s", s)`, not `printf(s)`; `-Wformat=2` flags it) because `%n`/`%s` read and write the stack. Never pass external input to `system()` or `popen()`; run programs with `posix_spawn`/`execve` and an explicit `argv` array.
  - **Descriptors & partial I/O:** Open with `O_CLOEXEC` (and `O_NOFOLLOW` on untrusted paths) so descriptors do not leak into child processes. `read`/`write` may return short counts or fail with `EINTR`: loop until the full length is transferred, retrying on `EINTR`.
- **Strict aliasing, alignment, and secret wiping:**
  - **Never type-pun through incompatible pointers:** `*(uint32_t const *)&my_float` violates strict aliasing (`-fstrict-aliasing`). Type-pun via `memcpy(&u32, &my_float, sizeof u32)` (which compiles to a single register move) or `std::bit_cast` in C++.
  - **Unaligned reads:** Never cast an unaligned byte pointer (`(uint64_t const *)(buf + 1)`) and dereference it; copy via `memcpy(&val, buf + 1, sizeof val)` so the compiler emits safe unaligned load instructions.
  - **Secrets & constant-time crypto:** Compare MACs, hashes, and tokens in constant time (`CRYPTO_memcmp`, `timingsafe_bcmp` on BSD/`libbsd`, or a constant-time `uint8_t diff = 0` XOR accumulator guarded by an `__asm__ volatile("" : "+r"(diff))` compiler barrier). Zero sensitive buffers with C23 `memset_explicit` (`<string.h>`, falling back to `explicit_bzero` with `-D_DEFAULT_SOURCE` on older glibc) — a plain `memset` before `free` or `return` is stripped by dead-store elimination.

# 2. Supply Chain Security, Build Hardening, & Dependencies

- **Minimal dependencies & release cooldown:** Standard C (`<stdint.h>`, `<stdckdint.h>`, `<stdatomic.h>`, `<string.h>`, `<math.h>`) plus OS primitives (`epoll`/`io_uring`, `mmap`, `pthreads`) cover most systems tasks. Before adding a third-party C library, prefer small, auditable, zero-dependency code vendored with a pinned commit hash and verified cryptographic signature or SHA-256 digest; when pulling from third-party package registries (`Conan`, `vcpkg`, system/container feeds), enforce a ~7-day release-age cooldown (Renovate `minimumReleaseAge: "7 days"` / Dependabot `cooldown`) and scan lockfiles/manifests with `osv-scanner`.
- **Production compiler & linker hardening flags:**
  - Compile flags (`CFLAGS`): `-O2` (or `-O3`) `-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3 -fstack-protector-strong -fstack-clash-protection -fPIE -ftrivial-auto-var-init=zero -fno-delete-null-pointer-checks -fno-strict-overflow` (`-U_FORTIFY_SOURCE` avoids `-Werror,-Wmacro-redefined` when the toolchain predefines `_FORTIFY_SOURCE=2`), plus `-fcf-protection=full` (x86-64 CET) or `-mbranch-protection=standard` (ARM64 PAC/BTI).
  - Link flags (`LDFLAGS`): `-pie -Wl,-z,relro,-z,now -Wl,-z,noexecstack`.
- **Reproducible, verifiable builds:** Compile with `-ffile-prefix-map=$(PWD)=.` and deterministic archives (`ar D`) so release binaries are bit-for-bit reproducible.

# 3. Errors, Assertions, and Reliability

- **Explicit error codes & predicates:**
  - If a function performs an action or imperative command, return a status enum or negative POSIX errno (`0` on success, `-EINVAL`/`-ENOMEM`/`-EOVERFLOW` on failure) and mark it `[[nodiscard]]` / `__attribute__((warn_unused_result))`.
  - If a function is a pure predicate (`is_valid`, `ring_is_empty`), return `bool`.
  - Check the return value of every non-`void` function; only if a return value is provably irrelevant (e.g., best-effort close in an error path), cast explicitly to `(void)` with a brief comment.
- **Single-point cleanup with `goto` (Linux Kernel style):**
  - When a function acquires multiple resources (memory, file descriptors, locks), use `goto err_<step>;` labels that unwind acquisitions in reverse order. Choose label names that state *what* is cleaned up (`err_unlock:`, `err_free_ring:`). If no cleanup is needed, `return` directly.
- **Compile-time and runtime assertions (NASA JPL Power of 10):**
  - Use `static_assert(sizeof(struct packet_hdr) == 32, "ABI size drift")` and `static_assert(alignof(struct ring) == 64, "cache line alignment")` liberally to lock down layout invariants at compile time.
  - Use `assert(cond && "why this invariant holds")` for internal pre-/post-conditions, **never** for validating external input (because `-DNDEBUG` strips `assert()`). Where an invariant violation in production would corrupt state or memory, return an error code or abort cleanly.
- **Statically bounded stack & loops:**
  - **No recursion and no VLAs:** Keep the call graph acyclic and stack frames statically sized so maximum stack depth is provable via `-fstack-usage` / `-Wframe-larger-than=4096`.
  - **Bounded loops:** Every polling or parsing loop must have an explicit iteration or byte bound so corrupt input or wedged hardware cannot spin forever.

# 4. Memory: Ownership, Arenas, and Zero-Allocation APIs

- **Define ownership in every header signature:**
  - **Caller-owned outputs:** Functions fill buffers provided by the caller (`int parse_frame(uint8_t const raw[static 64], size_t raw_len, struct frame * restrict out);` — note: `[static N]` and `restrict` are C-only; guard headers shared with C++ using `__restrict` and pointer syntax).
  - **Arena / scratch allocation:** When temporary working memory is needed, accept `struct arena *scratch` (`O(1)` bump pointer over untyped `mmap`/`aligned_alloc` backing memory, reset in bulk between frames/requests) instead of calling `malloc`/`free`. Instrument custom arenas and pools with `<sanitizer/asan_interface.h>` (`ASAN_POISON_MEMORY_REGION` / `ASAN_UNPOISON_MEMORY_REGION` around redzones and resets) so AddressSanitizer still detects intra-arena overflows and use-after-reset bugs!
  - **Fixed-bound stack buffers:** For tiny temporaries with a known compile-time ceiling, use a fixed stack array (`uint8_t tmp[256];`) gated by an upfront check (`if (len > sizeof tmp) return -EMSGSIZE;`).
  - **Startup-only heap allocation:** Allocate arenas, rings, and lookup tables once during initialization using `aligned_alloc(64, padded_size)` or `mmap`. Round `padded_size` up to a multiple of the alignment: C11 leaves other sizes undefined, and ASan/TSan abort on them.
  - **One owner, one free:** Every allocation has exactly one owner that frees it once. After `free(p)` set `p = NULL`, never keep a second pointer past the owner's lifetime, and on `realloc` assign to a temporary first (`tmp = realloc(p, n); if (!tmp) ...`) so failure does not leak `p`. Use-after-free and double-free are memory-corruption primitives, not leaks.
- **`const` and `restrict` discipline:**
  - Mark every pointer parameter that is not mutated as `T const *` (`uint8_t const *buf`).
  - Mark non-overlapping input/output pointers with `restrict` (`float * restrict dst, float const * restrict src`) so the compiler knows writes to `dst` cannot alias `src` and can vectorize the loop without reloading from memory.
- **Pass small value structs by value:** It is clean and free to pass small 1–2 word structs (such as a `{ ptr, len }` slice or 64-bit fixed-point newtype) by value in registers under the System V AMD64 / AAPCS64 ABIs.
- **Thread-compatible by default:** Design data structures to assume external synchronization unless concurrent sharing is their primary purpose (such as an SPSC/MPMC queue), avoiding unnecessary atomic/lock overhead for single-threaded or shard-per-core callers.

# 5. Performance and Mechanical Sympathy

- **Identify the bottleneck first (ALU vs Load/Store vs Branch):**
  - Select algorithms based on **constant factors** and hardware topology as well as Big-O: for `N < 64–128`, a contiguous linear scan or binary search over a flat array beats pointer-chasing trees or hash tables due to hardware L1/L2 prefetching. Clarify expected problem dimensions when unspecified.
- **Optimize `struct` layout & cache lines:**
  - Order fields by descending alignment (`uint64_t`/pointers first, then `uint32_t`, `uint16_t`, `uint8_t`) to eliminate padding holes (verify with `-Wpadded`).
  - **Hot/cold splitting:** Pack fields accessed on every loop iteration into the first 64-byte cache line; split rarely read metadata, configuration, or error buffers into a cold sub-struct.
  - **Compact types:** Use the smallest fixed-width integer (`uint8_t`, `int16_t`, `uint32_t`) or dense index that covers the proven value range so more elements fit per cache line and SIMD register.
  - **Prevent false sharing:** Use `alignas(64)` on independent counters, queue head/tail indices, or per-thread state modified concurrently by different cores so they never share a cache line.
- **Locks:**
  - Keep mutex critical sections tiny (memory updates only — never perform I/O, syscalls, logging, formatting, or freeing inside a lock).
- **`static inline` functions over macros:** Function-like macros expand at every call site, lack type safety, and can evaluate arguments multiple times. Use `static inline` functions (and C23 `constexpr` / `enum` constants) instead; reserve the preprocessor for header guards (`#pragma once`), platform feature gating, and static table generation (X-macros).
- **Hot paths and constrained targets:** For SIMD, lock-free rings, CAS contention, OpenMP/pinned threads, hugepages, division-free math, `-ffast-math` limits, and branch/cold-path layout, load `references/performance-and-simd.md`. For dead-code elimination flags, hidden visibility, bulk APIs, MMIO/`volatile`, interrupt handlers, and `wasm32`, load `references/embedded-and-code-size.md`.

# 6. Code Style, Naming, and Documentation

- **C Subset for C++:** When writing C++, write it as C with strong types and templates for static polymorphism / specialized kernels: no exceptions (`-fno-exceptions`), no RTTI (`-fno-rtti`, no `dynamic_cast`), no heap-allocating `std::function` or virtual dispatch on hot paths, and no capturing lambdas where a plain function + explicit context struct is clearer and allocation-free.
- **Types and `typedef` discipline:**
  - Do not hide `struct`, `union`, or `enum` behind `typedef` in general — write `struct order_book`, `enum side` explicitly (Linux kernel style).
  - Use `typedef` only for: (1) totally opaque handle types (`typedef struct engine engine_t;` whose definition lives in the `.c` file), (2) fixed-width primitives (`uint8_t`, `int64_t`), and (3) function pointer signatures.
- **Naming conventions:**
  - Exported symbols in a header must share a unique module prefix (`ob_init`, `ob_insert`, `ob_cancel`).
  - Enum constants and constant macros are `UPPER_SNAKE_CASE` prefixed with their enum/module name (`enum ob_side { OB_SIDE_BID = 0, OB_SIDE_ASK = 1 };`).
  - Local variable names in short functions should be short and direct (`i`, `n`, `tmp`, `hdr`); wider-scope struct fields and globals carry descriptive `snake_case` names.
- **Short, stateless functions:**
  - Keep functions focused on one task and under ~60 lines (1–2 screenfuls).
  - Use positive boolean names (`is_ready`, not `is_not_disabled`), early returns, minimal mutable state, and narrow variable scopes.
  - Avoid `typeof()` in normal code when an explicit type is clearer.
- **Header & function documentation:**
  - Use `#pragma once` (or standard include guards if strict portability requires it) in every `.h` file.
  - Document every public function, struct, and enum in its `.h` file with a Doxygen `/** ... */` comment stating **WHAT** and **WHY**: pre-conditions (valid ranges, non-null, alignment), post-conditions, pointer ownership/lifetime, thread safety, and error return codes. Use `//` for implementation notes explaining non-obvious optimizations or hardware invariants.

# 7. Enforcement & Build Gate

- **Testability via explicit seams:** Design I/O, clock, and transport boundaries around caller-owned buffers and narrow function-pointer / ops-table seams (`struct io_ops const *ops`) backed by in-memory fakes in unit tests — prefer explicit seams over brittle linker `-Wl,--wrap` symbol mocking.

Use the project's own build gate when it has one. Otherwise compile with all warnings promoted to errors and run sanitizers on every test and fuzz target. Strict `-std=c23` hides POSIX declarations (`O_CLOEXEC`, `ssize_t`): add `-D_POSIX_C_SOURCE=200809L` or build with `-std=gnu23` for POSIX code.

```sh
# 1. Strict warning & static analysis build gate
clang -std=c23 -O3 -flto \
  -Wall -Wextra -Werror -Wpedantic \
  -Wconversion -Wsign-conversion -Wdouble-promotion \
  -Wshadow -Wvla -Wformat=2 -Wundef \
  -Wstrict-prototypes -Wmissing-prototypes -Wcast-qual -Wwrite-strings \
  -fstack-protector-strong -ftrivial-auto-var-init=zero \
  -c src/*.c

# 2. AddressSanitizer + UndefinedBehaviorSanitizer unit test gate
clang -std=c23 -O1 -g -fno-omit-frame-pointer \
  -fsanitize=address,undefined,leak \
  tests/*.c src/*.c -o test_runner && ./test_runner

# 3. Coverage-guided fuzz gate (parsers, wire codecs, state machines)
clang -std=c23 -O1 -g -fno-omit-frame-pointer \
  -fsanitize=fuzzer,address,undefined \
  fuzz/fuzz_target.c src/*.c -o fuzz_runner && ./fuzz_runner -max_total_time=60

# 4. ThreadSanitizer gate (for concurrent / lock-free code)
clang -std=c23 -O1 -g -fsanitize=thread tests/concurrent_test.c src/*.c -o tsan_runner && ./tsan_runner

# 5. Static analyzer & linter
clang-tidy src/*.c -- -std=c23
```

# 8. Red-Team Review Checklist

Before declaring a change complete, review the diff against these questions:

- **Untrusted input:** Which values come from outside, where is each one's validation gate, and can any reach an overflow, a truncating cast, an out-of-bounds access, a format string, or a shell before it?
- **Undefined behavior:** What would UBSan, ASan, and TSan say about the worst-case input? Have they been run on boundary and fuzz tests?
- **Ownership:** Who owns each buffer and descriptor, and does every failure path release exactly what was acquired?
- **Proportion:** Is this a hot path or constrained target? If yes, where does it allocate and what does the assembly look like; if no, did the change stay within the project's conventions?
- **The build:** Does it compile cleanly under the project's standard with `-Wall -Wextra -Werror -Wconversion -Wvla`?

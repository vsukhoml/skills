# Embedded Targets, Interrupts, Code Size, and WebAssembly

Load this file when the task touches firmware, memory-mapped registers, interrupt or signal handlers, a size-constrained binary, a shared library's exported surface, or a `wasm32` target.

## Contents

1. Memory-mapped I/O and `volatile`
2. Interrupt and signal handlers
3. Code size and symbol visibility
4. Embedded and WebAssembly builds

## 1. Memory-mapped I/O and `volatile`

- **Access hardware registers only through `volatile`-qualified lvalues** (`struct uart { volatile uint32_t dr; volatile uint32_t sr; };`). Without `volatile` the compiler may merge, reorder, or delete reads and writes that have hardware side effects.
- **One register access per statement.** Read a status register into a local once (`uint32_t sr = u->sr;`) and test the local; each mention of a `volatile` object is a separate hardware read, and some registers clear on read.
- **A read-modify-write of a register is not atomic.** `reg |= BIT` is a read, an OR, and a write; an interrupt between them loses an update. Use the hardware's set/clear registers, or mask interrupts around the sequence.
- **`volatile` is not synchronization.** It forces each access to happen; it does not make an access atomic or order it against other cores.

## 2. Interrupt and signal handlers

- **Share data with a handler through lock-free atomics or `volatile sig_atomic_t`.** Assert `ATOMIC_INT_LOCK_FREE == 2` (or the matching macro) at compile time: a lock-based atomic deadlocks when the handler interrupts the lock holder. Multi-word state needs a critical section (interrupts masked) or a single-producer/single-consumer ring.
- **Keep handlers short and non-blocking:** record the event, set a flag or push to a ring, and return. No `malloc`/`free`, no `printf`, no mutexes, no non-reentrant libc calls.
- **POSIX signal handlers call only async-signal-safe functions** (`write`, `_exit`; see `signal-safety(7)`), and save and restore `errno` if they call anything that may set it.
- **Bound every hardware wait loop** by an iteration or time limit and return an error on expiry, so wedged hardware cannot spin forever (`references/c.md` §3).

## 3. Code size and symbol visibility

- **Dead-code & data elimination:** Compile with `-ffunction-sections -fdata-sections` and link with `-Wl,--gc-sections` and `-flto` so unused functions and static tables are stripped completely.
- **Default hidden symbol visibility:** Build shared libraries and plugins with `-fvisibility=hidden`, marking only public entrypoints with `__attribute__((visibility("default")))`. This shrinks the dynamic symbol table, eliminates PLT indirection on internal calls, and unlocks cross-file LTO inlining.
- **Bulk APIs:** Provide batch entrypoints (`lookup_many`, `process_batch`) alongside or instead of per-item functions to amortize call, validation, and synchronization overhead across items.

## 4. Embedded and WebAssembly builds (`--target=wasm32-wasi` / `wasm32-freestanding`)

- Avoid pulling in `printf`/`scanf`/locale/malloc bloat when targeting constrained microcontrollers or tiny `.wasm` modules; use `-Oz -flto -fno-exceptions -Wl,--strip-all` and export only explicit batch memory buffers to the host.
- Prove maximum stack depth with `-fstack-usage` / `-Wframe-larger-than=<bytes>`; keep the call graph acyclic (no recursion) and frames statically sized (no VLAs, no `alloca()`).

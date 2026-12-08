# Async Code and FFI Boundaries

Load this file before writing or reviewing `async` code, spawning tasks, or declaring or exporting foreign (`extern`) functions.

## Contents

1. Async and concurrency
2. FFI

## 1. Async and concurrency

- **Async is for I/O concurrency.** Keep the computational core synchronous and runtime-free; add an executor at the I/O shell only when many waits overlap.
- **Never block the executor:** no blocking I/O, `std::thread::sleep`, or long CPU loop inside an `async fn` (one blocked worker stalls every task on it). Offload to `tokio::task::spawn_blocking` or a dedicated thread.
- **No lock guard across `.await`:** A `std::sync::MutexGuard` or `RefCell` borrow held over an await point can deadlock the executor and makes the future `!Send`. End the guard's scope before awaiting; use an async mutex only when the lock must span the await (Clippy `await_holding_lock`, `await_holding_refcell_ref`).
- **Cancellation safety:** A future can be dropped at any `.await` (a timeout, `select!`, the caller going away). State changed before an await must be valid if the function never resumes; document whether dropping a public `async fn` mid-call loses data.
- **Every task has an owner:** Keep the `JoinHandle` (or a task set), bound fan-out, and propagate shutdown; a detached task outlives its error handling.

## 2. FFI

- **FFI (edition 2024):** Declare foreign items in `unsafe extern "C" { }` blocks, marking each item `safe` or `unsafe`; export with `#[unsafe(no_mangle)] pub extern "C" fn`. Use `core::ffi` types (`c_int`, `c_char`), never let a panic unwind across the boundary, and validate every pointer and length the foreign side supplies as untrusted input (`references/rust.md` §1).
- **Older editions:** On edition 2021 and earlier, plain `extern "C" { }` blocks and `#[no_mangle]` are the accepted forms; follow the crate's edition rather than migrating it.

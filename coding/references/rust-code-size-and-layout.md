# Code Size, ABI, and Layout

Load this file when binary size, a hot return type, enum layout, or a `#[repr]` choice matters: embedded and `wasm32` targets, FFI and wire formats, or a hot path whose codegen you are about to inspect.

## Contents

1. Return ABI
2. Enums and `#[repr]`
3. Code-size costs

## 1. Return ABI

- **ABI:** Aim for a cheap return on native and `wasm32` alike. Registers carry one scalar, or natively a scalar pair whose variants agree in shape (`&[T]`, `Option<u64>`, `Result<u64, u64>`); keep hot returns within register size (`T` and `E` no larger than `usize`) when it costs nothing (e.g., niche-carrying `Option<NonZero…>` or small enums). Anything larger — `Result<u64, SmallEnum>` included, and every multi-word value on `wasm32` — goes through a hidden return pointer. That is fine for plain returns (an explicit out parameter costs the same), except for a large `T` inside a `Result`: `fn f(.., out: &mut T) -> Result<(), E>` writes `T` in place and returns the small `Result` in a register, whereas `-> Result<T, E>` may copy `T` out at `?`. Verify with `cargo asm` when it matters.

## 2. Enums and `#[repr]`

- **Enums and `#[repr]`:** Give closed domain enums stable discriminants where they reach a wire or storage format; `E::X as u16` is a free cast with or without `#[repr]`. Because the compiler already chooses the smallest tag that fits and preserves niches, an explicit `#[repr]` does not save memory (`#[repr(u16)]` on a 3-variant enum doubles its size, and a primitive `#[repr]` on a data-carrying enum gives up the niche: `enum { A(&T), B }` grows from 8 to 16 bytes). Add `#[repr(u32)]` / `#[repr(u16)]` etc. only where layout must be pinned (FFI, serialization, `unsafe` integer decode) or to state a wire code's width. Match exhaustively where a new variant must force a decision; use a wildcard `_` only when remaining variants genuinely share one answer. Avoid `#[non_exhaustive]` on internal crates where compiler-driven exhaustive fan-out is desired.
- **Enum size is the largest variant.** One 200-byte variant makes every value 200 bytes: store an ID or index, or split the type; `Box` the large variant (an allocation) only if it is rare. Niches are free: `Option<NonZeroU32>`, `Option<&T>`, and `Option<Box<T>>` cost nothing extra.

## 3. Code-size costs

- **Large lookup tables are `static`**, not `const` (a `const` array may be materialized at each use site; clippy's `large_const_arrays` warns). Build them at compile time with `const fn`.
- **Panic sites cost** a branch plus location metadata each, and the first one links the panic handler. `unwrap`/`expect` on a `Result` also pull in `E: Debug`; each formatted panic or assert message adds its arguments' `Debug`/`Display` formatting code.

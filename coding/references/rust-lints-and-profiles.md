# Lints, Clippy Configuration, and Release Profiles

Load this file when setting up or changing a crate's lint table, `clippy.toml`, `[profile.release]`, or an allocation-budget test.

## Contents

1. Lint table
2. Clippy configuration notes
3. Release profile
4. Allocation budget tests

## 1. Lint table

Configure lints in the workspace `Cargo.toml` (`[workspace.lints.clippy]`) or crate root:

```toml
[lints.clippy]
alloc_instead_of_core = "warn"
std_instead_of_core = "warn"
std_instead_of_alloc = "warn"
redundant_clone = "warn"
unnecessary_to_owned = "warn"
inefficient_to_string = "warn"
format_collect = "warn"
rc_buffer = "warn"
vec_box = "warn"
large_types_passed_by_value = "warn"
trivially_copy_pass_by_ref = "warn"
needless_pass_by_value = "warn"
fn_params_excessive_bools = "warn"
unnecessary_box_returns = "warn"
implicit_clone = "warn"
iter_over_hash_type = "warn"
large_const_arrays = "warn"
missing_panics_doc = "warn"
unwrap_used = "warn"
cast_possible_truncation = "warn"
cast_sign_loss = "warn"
cast_possible_wrap = "warn"
undocumented_unsafe_blocks = "warn"
await_holding_lock = "warn"
await_holding_refcell_ref = "warn"

[lints.rust]
unsafe_op_in_unsafe_fn = "deny"
```

The cast lints back the "`as` truncates silently" rule, `undocumented_unsafe_blocks` and `unsafe_op_in_unsafe_fn` back the `// SAFETY:` rule, and the `await_holding_*` lints back the async lock rule. Every lint name above exists in Clippy 1.100.

## 2. Clippy configuration notes

- For internal crates/workspaces (where nothing is a published semver API), set `avoid-breaking-exported-api = false` and `allow-unwrap-in-tests = true` in `clippy.toml` so lints inspect `pub` signatures too (note: non-`#[test]` helpers in integration tests still use `expect`).
- Do not blindly enable `large_stack_arrays`: it false-positives on constant slices that reside in read-only data rather than on the stack.

## 3. Release profile

```toml
[profile.release]
overflow-checks = true   # wrap-around becomes a panic, not silent corruption
panic = "abort"         # no unwinding tables; never rely on catch_unwind
lto = "fat"
codegen-units = 1
strip = "symbols"
# opt-level = "z"       # or "s": size-constrained targets only; measure both against 3
```

`lto` and `codegen-units = 1` trade build time for speed and size, so keep them out of the dev profile. Choose `opt-level` by measurement: `"z"` and `"s"` shrink code but can slow hot loops.

## 4. Allocation budget tests

- For allocation-critical paths, add a test with a counting allocator (`#[global_allocator]` wrapper) or `assert_no_alloc` asserting the per-call allocation budget.

# Fuzzing Recipes, Oracles, Coverage & Mutation Commands

Detail behind `SKILL.md` §2–§3: per-ecosystem fuzz harnesses, logic-bug
oracles, coverage commands, and mutation testing.

## Ecosystem Fuzzing Recipes

- **C / C++ (`libFuzzer` or `AFL++`):**
  ```sh
  clang -g -O1 -fno-omit-frame-pointer \
    -fsanitize=fuzzer,address,undefined \
    fuzz_parse_frame.c src/frame.c -o fuzz_parse_frame
  ./fuzz_parse_frame -max_len=65536 -timeout=2 corpus/ seeds/
  ```
  For formats with magic bytes or checksums, run **AFL++** with `afl-clang-lto`
  + **`CMPLOG`** (`AFL_LLVM_CMPLOG=1`) so multi-byte comparisons split
  automatically, or `libprotobuf-mutator` for structure-aware grammar fuzzing.
- **Rust (`cargo-fuzz` or `bolero`):**
  Prefer **`bolero`** when starting fresh: one `bolero::check!()` target runs as
  a standard `cargo test` regression test, `proptest`, `cargo fuzz` (`libFuzzer`
  + ASan), `AFL++`, **and** a `cargo kani` formal proof harness!
- **Go (native `testing.F`):**
  ```sh
  # Replay checked-in seed + crasher corpus on every PR (<2s):
  go test -race ./...
  # Coverage-guided fuzzing gate in CI / nightly:
  go test -fuzz=^FuzzParseToken$ -fuzztime=60s ./internal/auth
  ```
- **Python & JVM:**
  Use **`Hypothesis`** (property-based + `@example` regression database) everywhere,
  paired with **`Atheris`** when Python wraps C/C++/Rust native extensions
  (instrument the native extension with `-fsanitize=address,fuzzer-no-link` so
  Atheris guides C-level branches too!). Use **`Jazzer`** on the JVM.

## High-Signal Fuzz Oracles (Catch Logic Bugs, Not Just Crashes)

A memory-safe parser in Go, Rust, or Python rarely segfaults — its security
bugs are **panics, algorithmic DoS (OOM / CPU hang), canonicalization
divergences, and round-trip mismatches**. Assert these inside every fuzz target:

1. **No panic / bounded time & memory:** Set `-rss_limit_mb=512 -timeout=2`.
   Assert output size/work is bounded (`output.len() <= MAX_EXPANSION`) to catch
   decompression/allocation bombs (`100 B` input allocating `2 GiB`).
2. **Round-trip identity:** `let x = decode(bytes)?; assert_eq!(decode(&encode(&x))?, x);`
3. **Canonicalization idempotence:** `assert_eq!(normalize(&s), normalize(&normalize(&s)));`
   (catches path-traversal and WAF/auth URL-normalization bypasses).
4. **Differential fuzzing:** Feed the exact same fuzzed input to two
   implementations (`fast_simd_parser(b) == simple_ref_parser(b)`) — any
   disagreement on accept/reject or parsed fields is an immediate bug.

Run **ClusterFuzzLite** in GitHub Actions (pinned by commit SHA) for 60–300 s of
PR diff-fuzzing, plus scheduled nightly runs with a persistent corpus cache.
Every crasher becomes a permanent regression file in git.

## Coverage Commands by Toolchain

```sh
# C/C++ (Clang >= 18 supports native MC/DC with -fcoverage-mcdc!):
clang -O1 -g -fprofile-instr-generate -fcoverage-mapping -fcoverage-mcdc \
  tests/auth_test.c src/auth.c -o auth_test
LLVM_PROFILE_FILE="auth.profraw" ./auth_test
llvm-profdata merge -sparse auth.profraw -o auth.profdata
llvm-cov report --show-branch-summary --show-mcdc-summary ./auth_test \
  -instr-profile=auth.profdata
# (GCC >= 14 equivalent: -fprofile-arcs -ftest-coverage -fcondition-coverage -> gcov -bc)

# Rust (branch coverage; requires nightly toolchain):
cargo +nightly llvm-cov --all-features --workspace --branch --fail-under-branches 85

# Go (atomic mode with race detector):
go test -race -covermode=atomic -coverprofile=coverage.out ./...

# Python (branch coverage enforced):
pytest --cov=src --cov-branch --cov-fail-under=85
```

## Mutation Testing: Proving Tests Actually Catch Bugs

Run mutation testing on **Tier 1** files so flipped comparisons (`<` → `<=`),
deleted early returns (`return Err(Unauthorized)`), and swapped logical operators
(`&&` → `||`) are proven to fail the test suite:

- **Rust:** `cargo mutants --file src/auth.rs --file src/parser.rs`
- **Python:** `mutmut run --paths-to-mutate src/auth/`
- **C / C++:** `mull-runner` (LLVM bitcode mutator) or `dextool mutate`
- **Go:** `gremlins unleash ./internal/auth`

Treat any surviving mutant in an auth check, bounds guard, or ledger invariant
as a missing test assertion — never silence it with dummy lines.

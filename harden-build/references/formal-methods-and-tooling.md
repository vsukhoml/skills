# Formal-Methods Release Gates & Assurance Tooling

Detail behind `SKILL.md` §4–§5: the verification escalation ladder,
constant-time checks, and supply-chain-safe installs for high-EV tools. For
writing the specification itself, choosing a tool, templates, non-vacuity and
saboteur gates, and the `proof_gate.py` loophole check, use the
formal-verification guidance (model checking and proofs: TLA+, Alloy, Lean,
Dafny, Kani).

## The 4-Step Verification Escalation Ladder

Start at Step 1 (hours) and climb only as far as the component's reversal/blast
cost warrants:

### Step 1: Automated Bit-Vector & Symbolic Equivalence (`Z3`, `Lean 4 bv_decide`, `CrossHair`)

- When optimizing a hot loop, bit-twiddling routine, branchless range check, or
  fixed-point calculation, prove equivalence across **every** 64/128-bit input:
  - **Z3 (`python3-z3` / `z3-solver`):** Model `BitVec('x', 64)` and verify
    `solver.check(fast != spec) == unsat` in a 15-line Python test.
  - **Lean 4 (`bv_decide` & `omega`):** `Std.Tactic.BVDecide` (Lean ≥ 4.12)
    bit-blasts `BitVec` and `Bool` bitwise/shift/add goals to bundled CaDiCaL,
    prints concrete counterexamples when false, and checks an LRAT certificate via
    compiled reflection (`._native.bv_decide.ax_*` in `#print axioms`; for wide
    64/128-bit variable `*`/`/` fixed-point math where SAT bit-blasting times out,
    lift to `Nat` via `BitVec.toNat` + `omega`):
    ```lean
    import Std.Tactic.BVDecide

    def satAdd64 (x y : BitVec 64) : BitVec 64 :=
      if x + y < x then BitVec.allOnes 64 else x + y

    theorem satAdd64_monotonic (x y : BitVec 64) :
        x <= satAdd64 x y ∧ y <= satAdd64 x y := by
      simp only [satAdd64]
      bv_decide
    ```
- In Python, run **`crosshair check`** alongside `Hypothesis` on pure domain
  functions with preconditions/postconditions.

### Step 2: Bit-Precise Bounded Model Checking on Production Code (`Kani`, `CBMC`)

Proves **actual Rust or C source code** (no separate modeling language) free of
panics, buffer overflows, pointer/slice OOB, division by zero, signed/unsigned
overflow, and assertion failures up to a loop bound — or unbounded with a
**loop contract**:

- **Rust (`cargo kani`):**
  ```rust
  // Proves parse_tlv_frames never panics, overflows, or stalls on ANY <= 64-byte buffer:
  #[cfg(kani)]
  #[kani::proof]
  #[kani::unwind(65)]
  fn proof_tlv_loop_terminates_and_stays_in_bounds() {
      let buf: [u8; 64] = kani::any();
      let len: usize = kani::any_where(|&n| n <= buf.len());
      let _ = parse_tlv_frames(&buf[..len]);
  }
  ```
  For loops with large/symbolic bounds, use Kani's **`#[kani::loop_invariant(...)]`**
  to prove the loop inductively in seconds without unrolling `2^32` iterations.
- **C (`cbmc`):**
  ```sh
  # Pass --unwinding-assertions explicitly: CBMC before 6 silently truncates deeper
  # loops without it, and it documents intent. Never pass --no-unwinding-assertions.
  cbmc parser.c --function parse_packet \
    --bounds-check --pointer-check --signed-overflow-check \
    --unsigned-overflow-check --div-by-zero-check --nan-check \
    --unwind 33 --unwinding-assertions
  ```

### Step 3: Deductive Verification & Executable Reference Models (`Lean 4`, `Frama-C WP`, `Aeneas`, `Verus`, `SAW`)

When bounded unwinding isn't enough (arbitrary-length buffers, authorization
engines, ledger math, crypto kernels), prove invariants inductively or against a
verified functional specification:

- **Lean 4 (`lean` / `lake`) — Two High-ROI Production Patterns:**
  1. **Executable Reference Model + Differential Fuzzing (AWS Cedar pattern; language-agnostic):**
     Write a 100–300 line pure functional model of your authorization policy
     evaluator, quota/fee ledger, or protocol state machine in **Lean 4**, prove
     soundness, monotonicity, and termination theorems (`lake build` + reject
     `sorryAx` via `#print axioms` / `leanchecker`), and differentially fuzz the
     production C/Rust/Go/Python implementation against the compiled Lean oracle
     (`lean_spec(x) == prod_impl(x)`).
  2. **Rust-to-Lean Extraction (`Charon` + `Aeneas`):** Translate safe Rust MIR
     (parsers, bignum/crypto loops, data structures) directly into pure Lean 4
     definitions so proofs track real Rust source without `unsafe` drift.
- **Unbounded C Loops (`Frama-C WP`):** Every proven loop must establish **three
  properties**:
  1. **Loop invariant:** True on entry and preserved by every step (`0 <= i <= len`).
  2. **Frame / `loop assigns` clause:** Exact memory locations mutated by the loop.
  3. **Loop variant (ranking function):** Integer bounded below by `0` that
     **strictly decreases** every step (e.g., `len - i`) — proving **termination**
     (zero infinite-loop DoS!).

```c
/*@ requires \valid_read(buf + (0 .. len - 1));
  @ assigns \nothing;
  @ ensures -1 <= \result < (integer)len;
  @*/
ssize_t find_delim(const uint8_t *buf, size_t len, uint8_t delim) {
  /*@ loop invariant 0 <= i <= len;
    @ loop invariant \forall integer k; 0 <= k < i ==> buf[k] != delim;
    @ loop assigns i;
    @ loop variant len - i;
    @*/
  for (size_t i = 0; i < len; i++) {
    if (buf[i] == delim) return (ssize_t)i;
  }
  return -1;
}
// Verify: frama-c -wp -wp-rte find_delim.c   (-wp-rte proves zero runtime UB!)
```

For inline Rust deductive proofs, use **`Verus`** or **`Creusot`**; for
cryptographic C/Rust/LLVM equivalence against RFC specs, use Galois **`SAW` /
`Crucible`**.

### Step 4: Concurrency & Distributed Protocol Model Checking (`TLA+` / `Apalache` / `Quint`, `Loom`)

Most high-severity production incidents in memory-safe services come from **message
reordering, retries, node crashes mid-transaction, and lock-free/async races**:

- **Distributed / stateful protocols:** Write a 60–150 line **`TLA+`** (checked
  with `tlc` or symbolic `Apalache`), **`Quint`**, or **`Alloy`** model directly
  from the protocol specification's safety invariants before coding. Check:
  - **Safety invariants:** e.g., `AtMostOneLeaseOwner`, `LedgerConserved`,
    `RevokedTokenNeverAcceptedAfterWindow`.
  - **Temporal liveness:** no deadlock/livelock under packet drop + retry.
- **In-process concurrency (Rust / C++):** Exhaust thread interleavings
  deterministically in CI with **`loom`** (exact permutation model checking for
  atomics/lock-free queues) or **`shuttle`** (randomized concurrency scheduler
  with shrinking).

## Constant-Time & Compiler Side-Channel Verification

Modern optimizing compilers (`Clang`/`GCC` `-O2`/`-O3`) routinely recognize
branchless C/Rust masks and rewrite them back into conditional jumps (`jne`),
silently re-introducing timing side channels (as in KyberSlash).

- Use audited constant-time primitives: `subtle` (Rust), `crypto/subtle` (Go),
  `hmac.compare_digest` (Python), `CRYPTO_memcmp` / `timingsafe_bcmp` (C) with
  value barriers so LLVM cannot prove mask values are `0`/`-1` and branch on them.
- **Verify the compiled binary, not the source:**
  - Inspect generated machine code (`objdump -d` — zero conditional branches or
    secret-indexed memory lookups inside secret loops).
  - Run **`ctgrind`** (Valgrind taint-marking secret inputs as `UNDEFINED` so
    any secret-dependent branch or memory address immediately triggers a
    Valgrind error in CI!) or **`dudect`** statistical timing checks.

## Supply-Chain-Safe Installs for High-EV Tools

Only after the EV filter and explicit user consent (`SKILL.md` §5):

| High-EV Workload / Gap | Recommended Tool(s) | Supply-Chain-Safe Install (Debian/Ubuntu / Cross-Platform) |
| --- | --- | --- |
| Clang ThinLTO/CFI linking & `-fcoverage-mcdc` branch/MC/DC reports | `lld`, `llvm` (`llvm-cov`, `llvm-profdata`) | `sudo apt install lld llvm` |
| C/C++ coverage-guided & `CMPLOG` fuzzing on untrusted parsers | `clang` (`libFuzzer`), `AFL++` | `sudo apt install clang afl++` |
| Fast 64/128-bit bit-vector & fixed-point equivalence proofs (any language) | `Z3` (`z3`, `python3-z3`) | `sudo apt install z3 python3-z3` *(or `uv pip install z3-solver`)* |
| C/C++ bounded model checking (framing loops, ring buffers, pointer bounds) | `CBMC` | `sudo apt install cbmc` |
| Unbounded C deductive loop & memory-safety proofs (ACSL) | `Frama-C WP` | `sudo apt install opam && opam init && opam install frama-c` |
| Rust bit-precise panic/loop proofs, mutation testing & binary SBOM | `Kani`, `cargo-mutants`, `cargo-auditable` | `cargo install --locked kani-verifier cargo-mutants cargo-auditable && cargo kani setup` |
| Executable reference specs + differential fuzzing, `bv_decide`, or Rust extraction (`Aeneas`) | **Lean 4** (`elan`, `lean`, `lake`) | Download `elan-<arch>-unknown-linux-gnu.tar.gz` from `github.com/leanprover/elan/releases`, verify `sha256sum -c` against release digest, then `tar -xzf ... && ./elan-init -y --default-toolchain leanprover/lean4:stable` |
| Distributed / stateful protocol invariants & thread-interleaving proofs | `Quint` / `Apalache` / `TLA+`, Rust `loom` | `cargo add --dev loom` *(in-process)*; verified `Quint`/`Apalache` GitHub release binary *(protocols)* |
| Binary-level constant-time crypto verification (`ctgrind` taint checks) | `Valgrind` (`memcheck.h`) | `sudo apt install valgrind libc6-dbg` |

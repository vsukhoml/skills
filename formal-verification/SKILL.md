---
name: formal-verification
description: >-
  Formal verification with TLA+, Quint, Alloy, Z3, Lean 4, Dafny, Verus, Kani,
  or CBMC. Use to model or prove state machines, protocols, concurrency, or
  tricky math, or to audit a spec or proof.
last_updated: 2026-12-06
---

# Formal Verification & Executable Specification (`formal-verification`)

Testing samples finite paths the author imagined; **formal verification** rules
out entire classes of bugs across *every* input and interleaving **inside an
explicit mathematical model — never outside it**. With AI agents writing both
code and unit tests, a test suite shares the author's blind spots, whereas a
model checker, SMT solver, or proof kernel is an **incorruptible external
oracle** *only* to the extent that the specification matches reality, platform
assumptions hold at runtime, and proof loopholes are closed.

Consult on demand:
- [references/representations-and-templates.md](references/representations-and-templates.md) — idiomatic skeletons and tool-specific traps for `TLA+` (`TLC`, `warpspec`, `Apalache`)/`Quint`, `Alloy 6`, `Z3`, `Lean 4` (`bv_decide` & executable reference oracles), `Dafny`, `Verus`, `Kani`, `CBMC`, and `Frama-C WP`.
- [references/modeling-patterns-and-pitfalls.md](references/modeling-patterns-and-pitfalls.md) — modeling networks, crash-recovery, fencing epochs, idempotency, and linearizability; defeating state-space explosion and SMT quantifier timeouts; counterexample forensics; and real-world post-mortems of why formally verified systems still ship critical bugs.
- `scripts/proof_gate.py` — zero-dependency stdlib gate (`--list-rules`) that blocks `sorry`/`sorryAx`/`admit`/`axiom`/`assume`/`external_body`/`OMITTED` loopholes, untranslated PlusCal blocks, bodyless Dafny axioms, disabled CBMC/Kani unwinding checks, vacuous Alloy/TLA+/Z3 setups, unannotated TLC `.cfg` `CHECK_DEADLOCK FALSE`/`VIEW`/`SYMMETRY` shortcuts, and non-machine-closed or deterministic-`CHOOSE` TLA+ traps, and freezes spec contracts (`--freeze` / `--check-frozen`).

---

## 1. Triage, Intake Modes & Kernel Isolation (Verify the 1–5% Core)

Formal verification fails in practice when pointed at whole services, frameworks,
or CRUD glue. Apply Expected Value (`EV = P(subtle bug) × Blast Radius − Modeling Cost`)
before writing a single formula:

### Pick the Intake Workflow First

Adapt the entry steps to what the user actually has:

| Intake Mode | Starting Point | Required Entry Discipline |
| :--- | :--- | :--- |
| **1. Design verification** | Pre-code RFC, ADR, or protocol sketch | Draft the 7-part contract (§2), build a small executable spec, prove/check safety before implementation starts |
| **2. Codebase bug hunt** | Existing concurrent, stateful, or algorithmic code | Mine `git log`/issues by bug mechanism (*bug archaeology*), write a `Model <-> file:line` correspondence map (`references/modeling-patterns-and-pitfalls.md`), check, and **reproduce every counterexample on unchanged code** before calling it a bug |
| **3. PR / Diff race review** | Uncommitted diff, commit, or PR | Model *only* the changed transitions and shared state they touch; classify each finding as *introduced*, *pre-existing*, or *fixed* |
| **4. Spec / proof audit** | Existing `.tla`, `.qnt`, `.als`, `.lean`, `.dfy`, `.rs`, or `.c` proof | Read-only review: run `scripts/proof_gate.py`, check 3-example spec sanity, non-vacuity, action coverage, and §6 boundary blind spots |
| **5. Proof-guided optimization & simplification** | Passing baseline model/proof + correspondence map; user wants to cut a round-trip, relax a quorum, add a fastpath, or delete a lock/check/retry | Prove refinement (`OptimizedSpec => BaselineSpec`, e.g., `INSTANCE ... WITH` in TLC or equivalence in `Lean 4`/`Z3`) or guard implication — **re-checking liveness separately!** Never remove external trust-boundary validation based on internal invariants |

### When Formal Verification Pays vs. When to Use Another Tool

| Target Shape | Verdict | Why / Alternative |
| :--- | :--- | :--- |
| **State machines & domain lifecycles** (billing/escrow/order refunds, lease/lock states, authz/policy engines) | **Verify** | Multi-step transitions + conservation or subset invariants hide corner cases tests miss |
| **Async, concurrent & distributed protocols** (consensus, replication, WAL crash-recovery, retries, queues, RCU) | **Verify** | Scheduling, packet reorder/drop, and crash interleavings explode past integration tests |
| **Non-trivial algorithms, bit-twiddling & fixed-point math** (SIMD/branchless rewrites, fee splits, succinct/tree structures) | **Verify** | Single off-by-one, rounding, or overflow bug corrupts silent state across `2^64` inputs |
| **Untrusted binary/wire parsers & `unsafe` memory loops** (TLV/ASN.1/CBOR framing, ring buffers, FFI slices) | **Verify + Fuzz** | Pair bounded/deductive proofs (`Kani`, `CBMC`, `Verus`) with coverage-guided fuzzers (`libFuzzer`/`AFL++`/`cargo-fuzz`) and sanitizers (`ASan`/`UBSan`/`Miri`) |
| **Relational schemas, RBAC/ABAC delegation & graph rules** (permission inheritance, DAG acyclicity, memory models) | **Verify** | Small-scope relational solving (`Alloy`, `Z3`) finds counterexamples in seconds |
| **Metastable load collapse, retry storms & tail latency** ("retry 3× on timeout" under saturation) | **Do NOT use safety/liveness FV alone** | Logically safe & eventually live protocols still collapse goodput; use discrete-event load simulation, bounded retry/queue budgets, and open-loop tail-latency benchmarks |
| **Stateless CRUD, UI layout, SQL/HTTP wiring, external SDK glue** | **Skip FV** | Behavioral integration tests at module boundaries, static type systems, and schema/migration validation dominate |

### Extract the Pure Transition Kernel First

Never feed sockets, ORMs, async runtimes (`tokio`, `asyncio`), wall clocks, or
JSON/string soup to a model checker or prover. Isolate a **pure kernel** first:

1. **Functional / Stateful Core (3-Layer Spec Split):** Separate every model into
   three clean layers — *(a) pure deterministic functions* (`applyOp(s, args)` /
   quorum & math helpers), *(b) thin guarded actions* (enabling guard +
   nondeterministic input pick + `s' = applyOp(...)` + frame), and *(c) frozen
   properties* kept in their own block or `Properties` file. Pass time,
   randomness, network delivery, and storage in as explicit events or parameters.
2. **Draw the Verification Boundary & Correspondence Map:** List:
   - **Inside the boundary (proven):** exact state transitions, invariants, and
     `Model <-> file:line` mapping (with what each rule abstracts away).
   - **Outside the boundary (unverified shell & TCB):** serialization, network
     drivers, OS/hardware, SQL transactions, UI, compiler/solver TCB, and how
     each boundary assumption is enforced or tested at runtime.

---

## 2. The 7-Part Formal Specification Contract (Before Any Syntax)

Most verification failures are **specification bugs** — proving the wrong
property, hiding an unrealistic network assumption, or writing a precondition so
tight the theorem holds vacuously. Write and review this 7-part contract in
plain math/prose **before** encoding tool syntax:

### 1. Environment, Fault & Arithmetic Assumptions
State every assumption explicitly alongside **what breaks if it is false**:
- **Network / channel model:** Unordered `Set` (allows drop, duplication, and
  arbitrary reordering — default for distributed protocols) vs. `Seq` (assumes
  reliable FIFO — valid only inside a single live TCP stream without reconnects!).
- **Failure & persistence model:** Crash-stop vs. crash-recovery (split state
  into `durable` vs. `volatile`; `Crash` wipes `volatile` and keeps `durable`,
  modeling unfsynced tail loss if applicable) vs. Byzantine/malicious inputs.
- **Concurrency & atomicity grain:** Exactly what constitutes one atomic step!
  Never collapse a local read, a network round-trip, and a database write into a
  single atomic action — every `await`, lock release, or RPC boundary splits an
  action into separate steps with an explicit intermediate state.
- **Time & clocks:** Prefer **logical epochs / fencing tokens** over wall-clock
  assumptions. If timeouts matter, model them first as nondeterministic actions
  (any timer *can* fire early due to GC/VM pause or network delay).
- **Arithmetic & bounds:** Unbounded mathematical integers ($\mathbb{Z}$, does
  *not* catch `u64` wraparound!) vs. fixed-width machine `BitVec` ($2^{32}$,
  $2^{64}$), plus finite model-checking bounds (`MAX_NODES`, `MAX_EPOCHS`).

### 2. State Space ($\Sigma$) & Concrete-to-Abstract Map ($\alpha$)
- Represent state with **minimal mathematical collections**: sets, total maps
  (`Node -> Role`), records, closed sum types/enums, and bounded integers.
  Avoid object-oriented pointer graphs, string concatenation, or premature
  information hiding — distributed and stateful invariants are global properties
  over visible state.
- **Abstraction map ($\alpha : \text{ConcreteState} \to \Sigma$):** Document how
  each model variable maps to real struct fields, lock states, or DB columns.
- **Ghost state:** Mark auxiliary variables added solely to state invariants
  (e.g., `committedHistory`, linearization witness, monotonic `allIssuedTokens`)
  as `ghost` — production actions must never branch on `ghost` state.

### 3. Representation / Type Invariant ($I_{\text{rep}}(s)$) & Initial State ($\text{Init}(s)$)
- **`TypeOK` / `ValidRep(s)`:** Exact domain of every state variable and
  structural well-formedness (e.g., `shippedValue <= Total(items)`, map keys in
  `Nodes`, indices in `0 ..< len`).
- **`Init(s)`:** Predicate characterizing all valid starting states (never omit a
  state variable in `Init`, or the checker leaves it unconstrained!).

### 4. Actions / Steps: Enabling Guards vs. Caller Preconditions, Postconditions & Frame
Never conflate the two meanings of "precondition":

| Concept | Used In | Meaning When False | Classic Trap |
| :--- | :--- | :--- | :--- |
| **Enabling Guard** (`Guard_a(s, in)`) | State machines (`TLA+`, `Quint`, `Alloy`, `P`, `Stateright`) | Action $a$ is **disabled** (cannot fire in state $s$); system stays in $s$ or takes another enabled action | Over-tight guard silently makes action unreachable (`0` hits) or deadlocks `Next`, making `[]Safety` pass trivially! |
| **Caller Precondition** (`requires Pre(x)`) | Hoare / contract provers (`Dafny`, `Verus`, `Frama-C`, `Kani`, `Lean 4`) | **Undefined / unverified call**: caller is forbidden from calling; callee proof *assumes* `Pre(x)` is true | Contradictory or over-tight `Pre(x)` proves `false ==> Post` **vacuously** while rejecting valid callers! |

For every action or function $a$, specify all three clauses:
1. **Precondition / Enabling Guard:** Exact condition on pre-state $s$ and inputs.
2. **Postcondition / Next-State Relation (`Post_a(s, in, s', out)`):** Exact
   relation linking pre-state $s$ and inputs to post-state $s'$ and outputs /
   emitted events (noting whether $a$ is deterministic or nondeterministic).
3. **Explicit Frame Condition (`UNCHANGED` / `modifies` / `assigns`):** Every
   state variable or heap location *not* named in the frame satisfies $v' = v$.
   Missing frame clauses in `Alloy` or `TLA+` allow unmentioned state to mutate
   arbitrarily; missing `modifies`/`assigns` in `Dafny`/`Frama-C` break callers.

### 5. Target Safety Properties vs. Inductive Invariants
- **Target Safety Property $P(s)$:** The domain law a human reviews in 5 lines
  (e.g., `AtMostOneLeaderPerTerm`, `ChargedMinusRefundedEqualsShipped`,
  `DerivedPermSubsetOfParent`).
- **Inductive Invariant $I(s)$:** A stronger conjunction ($I(s) \implies P(s)$)
  closed under a single step ($\text{Init}(s) \implies I(s)$ and
  $I(s) \land \text{Next}(s, s') \implies I(s')$), constraining in-flight
  messages and intermediate states. Keep $P(s)$ separate and untouched so $I(s)$
  strengthening never obscures or weakens the top-level theorem.

### 6. Progress: Loop Variants vs. Temporal Liveness & Fairness
- **Terminating loops & recursion:** Provide an explicit **variant / ranking
  function** (`decreases expr`) — an integer bounded below by `0` (or
  well-founded tuple) that strictly decreases on every iteration or recursive call.
- **Reactive & distributed liveness (`P ~> Q`, `[]<>Q`):** Verify safety (`[]P`)
  first (and check convergence `[]<>Converged` under bounded faults to catch
  permanent split-brain wedges that safety invariants miss). Add liveness only
  with explicit **per-actor, per-action fairness** (`\A n \in Nodes : WF_vars(Act(n))`,
  or `SF_vars` when enabling guards flicker on/off across retries/contention —
  **never** coarse `WF_vars(Next)` alone, which lets one chatty action starve
  all others!) restricted to internal scheduler, recovery, or eventual delivery
  actions (never client or crash actions). Keep `Spec == Init /\ [][Next]_vars /\ Fairness`
  **machine-closed**: conjoin *only* `WF_vars`/`SF_vars` over sub-actions of
  `Next` inside `Spec`, and put `~>`/`[]<>` goals exclusively in `PROPERTY`
  (`FV016`). Never bound liveness runs with `.cfg` `CONSTRAINT` (put fault
  caps in perturbation action guards instead).

### 7. Non-Vacuity & Reachability Witnesses
Name `2–4` concrete milestones (`CanCommit`, `CanCancelPartialShipment`,
`CanElectNewLeaderAfterCrash`) that **must** be reachable from `Init`. Verify
reachability explicitly so an inconsistent assumption or typoed guard never
masquerades as a passing proof.

---

## 3. Representation & Tool Selection Router

Choose the **lightest automated, counterexample-producing representation** that
captures the bug class before climbing to interactive proof:

| Problem Shape | Best Representation | Primary Tooling | Strengths & Practical Limits |
| :--- | :--- | :--- | :--- |
| **Bit-vector tricks, fixed-point / fee math, branchless/SIMD equivalence, config/policy SAT** | Quantifier-free `BitVec` / `LIA` (`SMT-LIB` / `Nat` lift) | **`Z3`** (`z3-solver`), **`Lean 4`** (`bv_decide` for bitwise/shifts/add; `BitVec.toNat` + `omega` for wide `*`/`/`/`%`) | `bv_decide` bit-blasts 64/128-bit bitwise/shift/add goals in `<1 s`, but SAT bit-blasting times out on wide variable `*`/`/` dividers — lift wide `mul`/`div` to `Nat` + `omega` (Lean) or to `Int` with an explicit overflow obligation (Z3) |
| **Relational graphs, RBAC/ABAC delegation, topology invariants, memory consistency models** | First-order relational + linear temporal logic | **`Alloy 6`** | Instant visual counterexamples within a small scope (`for 5`, `1..10 steps`); bounded scope is bug-finding, not unbounded proof |
| **Async / distributed protocols, retries, crashes, replication, leases, state machines** | Action + temporal state machines | **`TLA+` / `PlusCal`** (`TLC`, `warpspec` fast JIT/GPU accelerator + `conform`, `Apalache`), **`Quint`**, **`Stateright`** (Rust), **`P`**, **`Hypothesis` `RuleBasedStateMachine`** (Python sim) | Gold standard for multi-node interleavings & crash/reorder races; iterate fast & push `10^8+` bounds or NDJSON trace checks with `warpspec`, cross-check baseline sign-off in `TLC`, and escalate to `Apalache` or `TLAPS` only when symbolic/unbounded proofs are needed |
| **In-process lock-free atomics, mutexes & async task interleavings** | Stateless concurrency model checking | **`loom`** / **`shuttle`** (Rust), **`GenMC`** / **`CDSChecker`** (C/C++) | Runs real source code across thread/memory-order permutations without separate spec translation |
| **Bounded safety of real C/Rust/Python code** (parsers, framing loops, slices, zero panic/UB/overflow) | Bit-precise Bounded Model Checking (BMC) | **`Kani`** (Rust), **`CBMC`** (C/C++), **`CrossHair`** (Python) | Verifies production source directly up to unwind bound `K` (or unbounded with loop contracts); never disable unwinding checks, and pass `--unwinding-assertions` explicitly for CBMC before 6 |
| **Unbounded imperative algorithms, mutable arrays/trees, OS/storage components** | Auto-active Hoare / separation logic + SMT | **`Dafny`**, **`Verus`** / **`Creusot`** (Rust), **`Frama-C WP`** (C) | Proves arbitrary lengths $N$; requires explicit loop invariants, frame clauses, variants, and trigger-clean quantifiers |
| **Complex inductive algorithms, DSL/policy evaluators, crypto math, or cross-language Reference Oracles** | Dependent type theory / pure functional spec (or lifted ELF/ASM semantics when removing `rustc`/`clang` from the TCB) | **`Lean 4`** (+ `Charon`/`Aeneas` for safe Rust), **`SAW`** / **`HolBA`** (crypto/binary) | Maximum expressiveness + tiny trusted kernel; pair pure Lean 4 reference models with differential fuzzing (reserve full binary-level lifting for cryptographic/hypervisor cores) |

**Tool availability & version pinning:** Probe installed binaries read-only
(`z3`, `lean`, `lake`, `tlc`, `warpspec`, `apalache-mc`, `quint`, `alloy`, `cargo-kani`,
`verus`, `dafny`, `cbmc`, `frama-c`) before committing to one; ask user
permission and install only from pinned, checksum- or signature-verified
official releases or commit-pinned `--locked` builds (never unverified `curl | sh`
scripts or unpinned runtime downloaders such as `warpspec install-nvrtc`) before
installing missing toolchains. Pin prover toolchains and library revisions
together (`lean-toolchain` + `lake-manifest.json`, `tla2tools` / `warpspec`
version) so minor upgrades never break proofs.

---

## 4. Iterative Verification Workflow & Anti-Cheat Gates

Execute every formal verification task in six disciplined steps — wrapping
**every** solver, model-checker, and racy reproduction command in an explicit
outer `timeout` (a hung repro test is often the deadlock you are hunting!):

1. **Write, Sanity-Test & Freeze the Spec Contract:**
   - Present the concise 7-part contract (§2) for the isolated kernel.
   - **Run the 3-Example Spec Sanity Test before proving anything:** Evaluate
     `Pre` and `Post` on concrete values (`#guard`/`decide`, `z3`, `quint run`):
     1. *Right answer accepted:* `Post(x, good_out)` holds.
     2. *Wrong answer rejected:* `¬ Post(x, wrong_out)` holds.
     3. *Trivial/degenerate answer rejected:* `¬ Post(x, empty_or_zero_or_none)`
        holds (catches weak specs like `Sorted(out)` without `Perm(inp, out)`,
        satisfied by returning `[]`!).
     Flag kernel-opaque types (such as IEEE-754 `Float` in `Lean 4`) upfront
     rather than fighting unprovable real-arithmetic claims.
   - **Freeze & isolate the spec (`proof_gate.py --freeze` + `Specs/` vs. `Proofs/` split):**
     On multi-file or multi-agent campaigns, put trusted types, semantics, and
     target theorem signatures in held-out `Specs/` modules (read-only to prover
     agents) and confine proof bodies/lemmas to `Proofs/` modules (`< 1%` human
     review surface). While repairing a proof, strengthen *internal*
     loop/inductive invariants and add helper lemmas, **never** weakening a
     postcondition/safety theorem or tightening a caller precondition /
     environment assumption.
   - **Blind-Critic Spec-Amendment Gate (*Necessity, Safety, Minimality*):**
     Stuck prover agents rationalize spec-weakening assumptions. If a spec edit
     appears unavoidable, validate the proposal in a **fresh critic context**
     (without failed proof logs) against all three criteria before asking the
     human: *(a) Necessity* — backed by a concrete counterexample/disproof
     (`theorem cex : ¬ Goal`), trace, or exact `file:line` mismatch (never *"proof
     got stuck"*); *(b) Safety* — verified at every real caller/entry point; and
     *(c) Minimality* — smallest localized diff, logged with a decision/deviation
     ID (`DEC-NNNN` / `DEV-XX`).
2. **Simulate / Try to Refute First, Prove Second:**
   - Test candidate implementations and conjectured lemmas with sub-second
     execution or random counterexample search (`#guard`, `#eval`, Lean
     `plausible`, `quint run`, `warpspec sany` + `warpspec check --simulate --tlc-ints --json`,
     `TLC -simulate`, `RuleBasedStateMachine`) *before* launching slow
     `Apalache`/`TLC` BFS runs or multi-lemma inductive proofs on a false claim.
     When disproving a false claim, certify a closed negation theorem
     (`theorem <name>_counterexample : ¬ Target`) or save the minimal
     counterexample trace.
3. **Prove Non-Vacuity & Action Coverage at Minimal Bounds:**
   - Start at tiny bounds (`2` nodes, `1–2` keys, `4`-byte buffers):
     - `Z3` / `SMT`: assert `solver.check(Pre) == sat` *before* checking
       `solver.check(Pre /\ Not(Post)) == unsat`.
     - `TLA+` / `Quint`: check `TLC` / `warpspec check --tlc-ints --coverage --json`
       exit code (`0` clean; `10` assumption / postcondition; `11` deadlock;
       `12` invariant; `13` liveness or action `PROPERTY`; `14` assert;
       `75`/`76`/`77`/`150+`/`255` errors), confirm **every** action has `> 0`
       distinct transitions in `TLC -coverage 1` or `warpspec` `coverage`, and
       verify reachability witnesses (an inverted bait invariant that the
       checker must report violated).
     - `Alloy`: execute `run { ... }` witnesses before relying on `check { ... }`.
     - `Kani`: place `kani::cover!(...)` on key branches to confirm `SATISFIED`.
4. **Run the Saboteur (Mutation & Historical-Bug) Gate:**
   - A passing proof that stays green when the code or transition is broken
     proves nothing! Temporarily plant **one realistic bug** — on brownfield
     codebases, **prefer re-introducing a real historical bug/CVE from `git log`**
     (§1 *Bug Archaeology*) over a synthetic author-chosen tweak, otherwise
     comment out a fencing check, flip `<=` to `<`, drop a message-id check, or
     break refund arithmetic — re-run the checker/prover, and **verify it fails
     with a counterexample or unproven VC**. Restore the fix immediately afterward.
5. **Close the Proof & Run `scripts/proof_gate.py`:**
   - Scale model bounds (using `SYMMETRY` sets only for `CHOOSE`-free safety in
     `TLC` — or `warpspec check` when sound orbit-expanded temporal liveness is
     needed — and `ALIAS` rather than unsound `VIEW` state-fingerprint
     projections for trace formatting!) or complete inductive/loop proofs.
   - **Two-tier TLA+ sign-off (`warpspec` accelerator + `TLC` reference TCB):**
     `warpspec` (`v0.2.x`, Cranelift CPU JIT / CUDA PTX / Apple Metal) explores
     `10^8`–`10^9` explicit states in seconds with zero JVM, **but** is still
     pre-1.0 alpha. Counterexamples from `warpspec` are self-validating once
     replayed on real code (Step 6), whereas a passing `ok` verdict **must** be
     cross-checked on the final frozen `MCSpec.tla` at baseline small bounds in
     Java `TLC` (confirming identical distinct-state counts) before final
     sign-off.
   - In `Lean 4`, compile via dependency-aware
     `lake lean <file> -- -DwarningAsError=true` (not bare `lake env lean`,
     which trusts stale `.olean`s; Lean exits `0` on `sorry` warnings by
     default!), and verify `#print axioms` lists only `propext`, `Quot.sound`,
     `Classical.choice` (plus auto-generated `<thm>._native.bv_decide.ax_*`
     **only** when `bv_decide` is intentionally used — `bv_decide` evaluates
     its LRAT checker via compiled code; use `BitVec.toNat` + `omega` if a
     zero-native-trust proof is required). A `<thm>._native.native_decide.ax_*`
     axiom means `native_decide` slipped in. On high-assurance or multi-agent
     Lean proofs, run a **fresh-kernel export check** (`lean4export` +
     `leanprover/comparator` or `lean4checker --fresh`) so verification never
     trusts `.olean` caches or Lake plugins.
   - Run the deterministic hygiene and frozen-spec gate directly via its `+x`
     shebang (`#!/usr/bin/env -S python3 -P -B` — do **not** prepend `python3`,
     environment/shell variables, or `&&`/`;`/`|` chaining; exits `2` when it
     finds no files or no baseline):
     ```sh
     <skill-dir>/scripts/proof_gate.py --strict --check-frozen <paths>
     ```
   - **Waivers need a human.** `fv-gate: allow FVxxx -- <reason>` comments
     silence one rule on one line; never add one without explicit approval.
     The report lists every waiver for review.
   - **Freeze scope (Rule 5 transitive closure):** the gate freezes theorem
     statements, contracts (`requires`/`ensures`, ACSL), spec functions, model
     definitions, and **every definition in the transitive closure of a frozen
     statement**, string literals included — not proof bodies or unreferenced
     implementation helpers. In Lean, the closure spans every file given to the
     same run, so pass the whole proof tree. A reference matches every
     declaration whose dotted name it could spell (`get!`, `x?`, `x'`, and
     `«…»` names too), and the closure also takes in instances whose name or
     signature it mentions (`@[instance] def` included) and notations or macros
     whose token appears in it. `open`, `variable`, `include`, `omit`,
     `import`, `attribute [instance]`, `macro_rules`, `elab`, and `elab_rules`
     commands are always frozen. In TLA+, Quint, and Alloy, name proof scaffolding
     definitions `IndInv*`, `Inductive*`, `Aux*`, `Lemma*`, or `*Helper*` so
     they stay editable after `--freeze`, as long as no frozen item refers to
     them; in TLA+, keep `Spec.tla` pure/frozen and put finite `Max*` bounds,
     `CONSTRAINT`/`ACTION_CONSTRAINT`, `ALIAS`, and bait witnesses in a
     companion `MCSpec.tla` (`EXTENDS Spec`). After the freeze, the gate blocks
     new facts, signatures, assumptions, axioms, and imports; in Lean, new
     `variable`/`include`/`omit`/`attribute [instance]`/`macro_rules`/`elab`/
     `elab_rules` commands and any new non-theorem declaration a frozen statement could
     resolve to (a shadowing `def`, an instance on a frozen type, a notation
     reusing a frozen token). It also blocks a frozen file replaced by a
     symlink, a Lean import of a local module the run does not scan (`--freeze`
     refuses with exit `2`), and a snapshot from an older gate version (a human
     re-approves, then re-freezes). In run scripts, even a comment that
     mentions an unwinding-disabling flag is flagged; reword it.
6. **Reproduce Counterexamples in Real Code Before Calling Them Bugs:**
   - Whenever a checker emits a counterexample trace, write down the minimal
     trace in domain terms and **reproduce it deterministically against unchanged
     production code** (barriers, fake clocks, controlled executors, `loom`/DST).
   - Classify honestly: `REPRODUCED` (confirmed bug -> fix code + mirror in
     model + keep a deterministic red-to-green regression test), `MASKED` (real
     defect currently hidden by a separate downstream guard — name the mask),
     `ENV_LIMITED` (sound production trigger, untestable locally), or
     `MODEL_ARTIFACT` (unrealistic model/fault assumption -> repair the model,
     never report as a code bug!).

---

## 5. Model Lifecycle & Bridging the Spec-to-Code Gap

A spec written at design time and never re-checked against the code drifts
from it and rots into misleading shelfware. Declare the model's lifecycle
explicitly upfront:

- **Exploratory / Design-Time Snapshot:** Built to compare candidate designs,
  validate an optimization, or refute a bug hypothesis. Archive alongside its
  decision record (`DEC-NNNN` / ADR) tagged `status: exploratory-snapshot` and
  **never** claim ongoing code conformance without re-validating.
- **Living Specification (`SPEC-NNNN` / `INV-*`):** Guards a long-lived
  subsystem; **must** maintain its `Model <-> file:line` correspondence map (so
  edits to mapped files mark the spec/model `suspect`) **and** wire at least one
  deterministic CI conformance bridge:

1. **Direct Source Verification:** `cargo kani`, `cbmc --unwinding-assertions`,
   `verus`, `frama-c -wp -wp-rte`, or `loom` runs directly against production
   source in CI.
2. **Executable Reference Oracle + Differential Fuzzing (AWS Cedar Pattern):**
   Implement the pure transition/evaluation spec in `Lean 4` or `Dafny`, prove
   its invariants, and run a property/fuzz harness (`10^5+` generated inputs or
   action sequences) asserting `prod_impl(s, cmd) == verified_oracle(s, cmd)`
   through $\alpha$.
3. **Execution Trace Validation (`MBTC` — preferred for distributed, async, DST & fault-injection systems):**
   Instrument integration, chaos/fault-injection (targeting non-fatal error-handling
   paths where >90% of catastrophic distributed failures originate), or
   deterministic-simulation tests (`shuttle`, `turmoil`) to emit structured
   NDJSON traces, and validate post-hoc that every recorded execution satisfies
   `Init` and `[Next]_vars` (`warpspec conform Spec.tla Spec.cfg trace.jsonl --hidden 2 --json`,
   `SpecTrace.tla` + `POSTCONDITION TraceAccepted` in
   `references/representations-and-templates.md` §1, or `PObserve`). Survives
   internal API refactors cleanly because it couples only to logged events/states.
4. **Model-Based Testing (`MBTCG` State-Graph Replay — preferred for single-process engines with stable APIs):**
   Generate state-space traces from the verified model (`TLC -dumpTrace json`,
   `quint --mbt`, `fizzbee-mbt`, `Stateright`, `Hypothesis` `RuleBasedStateMachine`)
   and replay each step against the SUT through thin Action Adapters + `StateGetter`
   assertions ($\alpha(\text{SUT}) == s_{\text{model}}$). Avoid on fast-churning
   internal APIs where step-adapter maintenance dominates.
5. **1:1 Runtime Contract & Representation Guards (`check_rep()`):** Cross-reference
   the formal contract in comments on the concrete transitions and encode
   `ValidRep(s)`, `Pre_a`, and `Post_a` as runtime/debug invariant assertions
   (`debug_assert!`, `check_rep()`) executed on every test and canary run.

---

## 6. Hard Limits of Formal Methods & Boundary Seam Audit

Even flagship formally verified systems (such as `seL4`) have shipped security
fixes that affected **verified configurations** — not because the theorem
prover was unsound, but because real executions crossed an unmodeled boundary
or violated a hidden platform assumption (cases and sources in
`references/modeling-patterns-and-pitfalls.md` §5).

### Never Claim Blanket "Verified" Status
Report every verification result as an explicit **4-part assurance statement** —
never *"this module/kernel is formally verified"*:
1. **Verified configuration:** exact source commit, `#ifdef`/feature flags,
   target architecture, and fastpath/SMP/SIMD options actually checked.
2. **Proven properties:** exact safety, functional, confidentiality, or bounded
   depth claims proved (and which claims — liveness, side channels, access
   control, binary translation — were *not* proved for this target).
3. **Assumed environment, TCB & `DEV-XX` deviations:** compiler, linker,
   assembly/FFI glue, hardware/OS/DB semantics, boot/init preconditions assumed
   true, and an explicit **`DEV-XX` deviation catalog** recording every model
   idealization (e.g., random-oracle hash, bounded epochs, omitted side channels)
   with its residual risk.
4. **Unverified perimeter & empirical tests:** what sits outside the proof and
   which fuzzers, differential TCB-semantics tests (validating ISA/DB/network
   models against emulators or real engines), integration tests, and runtime
   assertions guard it.

**Simulation $\neq$ Proof wording rule:** When randomized simulation or bounded
sampling (`quint run`, `warpspec check --simulate`, `TLC -simulate`, `plausible`,
`shuttle`, `Hypothesis`) passes without exhaustive proof, report *"no
counterexample observed in N runs (depth <= D)"* — **never** *"verified"* or
*"the invariant holds"*.

### Six Structural Blind Spots to Audit on Every Verified System

| Blind Spot | Why Proofs Stay Green While Production Breaks | Mandatory Countermeasure |
| :--- | :--- | :--- |
| **1. Omitted / invisible state ($\Sigma$ gap)** | Isolation, non-interference, and `UNCHANGED` hold *only* over variables in $\Sigma$. Unmodeled CPU/hypervisor registers (debug, PMU, FPU, IRQ/GIC), thread-locals, OS descriptors, or caches leak state or halt the host unseen. | Enumerate platform state exhaustively (deny/trap-by-default on unknown registers, flags, or fields) rather than allow-listing only modeled fields. |
| **2. Entry/exit glue & ABI contracts** | Assembly stubs, FFI/JNI/CGO shims, deserializers, and compiler ABI rules (e.g., x86 `DF = 0` and `NT = 0` on kernel entry, full status-register widths, pointer aliasing) sit outside source proofs. | Sanitize all untrusted flags, registers, and lengths at entry before C/Rust runs; fuzz, sanitize, and integration-test every FFI/syscall/entry stub. |
| **3. Unverified `Init`, boot & migrations** | Inductive proofs assume `Init(s_0)` holds when steady-state code starts. Relying on bootloaders, config loaders, or DB migrations to leave state clean voids every theorem when `s_0` violates `Init`. | Actively initialize all trap/control registers and invariants during startup (`Init`), and assert `ValidRep(s_0)` at runtime before accepting traffic. |
| **4. Idealized hardware & platform axioms** | Proofs verify a *model* of the platform: `word64` ignores x86-64 non-canonical address faults; unified-memory axioms ignore stale I-caches (`fence.i`), wrong-ASID/VMID TLB flushes, DMA/IOMMU caches, active timers on deleted objects, or `Execute` implying `Read`. | Differentially test trusted platform/ISA/DB semantics against reference emulators or real engines (e.g., QEMU/Sail, SQLite/Postgres); log intentional idealizations as `DEV-XX` entries and integration-test teardown/unmap boundaries. |
| **5. Configuration, `#ifdef` & fastpath drift** | Proofs check one preprocessed build (`X64` slowpath-only, single-core, or without IOMMU/hypervisor). Enabling an unverified fastpath, SMP lock, `#ifdef`, or compiler flag ships unproven code paths. | Pin the exact verified flag matrix in CI; treat unverified `#ifdef`/fastpath/SMP branches as untrusted code requiring full fuzz, race (`TSan`/`loom`), and differential testing. |
| **6. Side channels, DoS & metastability** | Functional/safety proofs ignore microarchitectural timing/cache/PMU channels, IRQ livelocks from unstopped timers, resource exhaustion, and retry-induced load collapse. | Pair proofs with constant-time binary checks (e.g., `ctgrind` / `dudect`) for secrets, explicit resource/timer teardown checks, and queueing/load simulations. |

**Defense-in-depth law:** Formal verification **eliminates interior logic bugs
and sharpens boundary assumptions** — it **never replaces** sanitizers
(`ASan`/`UBSan`/`TSan`/`Miri`), coverage-guided fuzzing, binary exploit-mitigation
checks, or integration testing on real targets.

---

## Before You Finish (`formal-verification` Checklist)

| Smell / Anti-Pattern | Required Fix |
| :--- | :--- |
| Proving a spec without checking concrete examples first | Run the 3-Example Spec Sanity Test (*Right* accepted, *Wrong* rejected, *Trivial* `[]`/`0`/`none` rejected) before proving |
| Passing `unsat` / `check` / `TLC` with zero reachability or coverage check | Verify `sat` / `run {}` / `TLC -coverage` (`> 0` hits on every action) and concrete milestone reachability |
| Weakening a safety theorem or tightening `requires` to make a stuck proof pass | Freeze contracts (`proof_gate.py --freeze` / `--check-frozen`); strengthen only *internal* inductive/loop invariants |
| Declaring a proof done without testing if it catches a bug | Plant one realistic saboteur mutation, confirm the checker/prover fails, then restore |
| Reporting a model counterexample as a production bug without testing real code | Reproduce deterministically against unchanged source (`loom`/DST, fake clocks, barriers) and lock in a regression test |
| Claiming *"this module is formally verified"* or calling simulation *"verified"* | Emit the 4-part assurance statement (config, proven properties, assumed TCB, unverified perimeter + fuzz/sanitizer/load tests) |

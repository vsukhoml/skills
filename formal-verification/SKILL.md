---
name: formal-verification
description: >-
  Formal verification with TLA+, Quint, Alloy, Z3, Lean 4, Dafny, Verus, Kani,
  or CBMC. Use to model or prove state machines, protocols, concurrency, or
  tricky math, or to audit a spec or proof.
last_updated: 2026-12-09
---

# Formal Verification & Executable Specification (`formal-verification`)

Testing samples finite paths the author imagined; **formal verification** rules
out entire classes of bugs across *every* input and interleaving **inside an
explicit mathematical model — never outside it**. With AI agents writing both
code and tests, a test suite shares the author's blind spots, whereas a model
checker, SMT solver, or proof kernel is an **incorruptible external oracle**
*only* when the specification matches reality, platform assumptions hold at
runtime, and proof loopholes are closed.

Consult on demand:
- [references/representations-and-templates.md](references/representations-and-templates.md) — idiomatic skeletons, exact CLI invocations, freeze-scope details, multi-kernel replay, and tool traps for `TLA+` (`TLC`, `warpspec`, `Apalache`)/`Quint`, `Alloy 6`, `Z3`, `Lean 4` (+ `Anneal`), `Dafny`, `Verus`, `Kani`, `CBMC`, and `Frama-C WP`.
- [references/modeling-patterns-and-pitfalls.md](references/modeling-patterns-and-pitfalls.md) — bug archaeology, correspondence maps, network/crash/fencing/refinement abstractions, state-explosion, SMT-timeout & proof-scaling cliff fixes (`Model + DomainProof`), and counterexample forensics.
- [references/spec-integrity-and-boundary-audits.md](references/spec-integrity-and-boundary-audits.md) — body-last spec archaeology & Discrepancy Rule, anti-echo & black-box client-sufficiency gate, context-isolated semantic alignment prompt, classified spec diffs & missing-premise repair ladder, statement-origin separation & external grounding, post-green blind boundary-audit triggers, tainted receipts, and the 6-point `seL4` seam checklist.
- `scripts/proof_gate.py` — zero-dependency stdlib gate (`--list-rules`) blocking proof holes (`sorry`/`admit`/`axiom`/`assume`/`external_body`/`OMITTED`), Lean elaborator/codegen hooks (`initialize`/`builtin_initialize`/`@[csimp]`/`@[extern]`/`@[implemented_by]`), untranslated PlusCal, bodyless Dafny axioms, disabled unwinding/TLA+ checks, vacuous Alloy/TLA+/Z3 setups, Lean `opaque`/`partial` hides, unannotated TLC `.cfg` shortcuts, and non-machine-closed / deterministic-`CHOOSE` TLA+ traps, plus spec freezing (`--freeze` / `--check-frozen`) and receipt taint reporting (`tainted`/`taint_reasons` in `--json`).

---

## 1. Triage, Tiers, Intake Modes & Kernel Isolation

Formal verification fails when pointed at whole services, frameworks, or CRUD
glue. Apply Expected Value (`EV = P(subtle bug) × Blast Radius − Modeling Cost`)
and pick **both** the assurance tier and the intake mode before writing syntax.

### Pick the Assurance Tier First (Proportionality)

| Tier | When to Use | Required Gates |
| :--- | :--- | :--- |
| **Tier A (Quick)** | Single-file Z3/Alloy check, isolated math lemma, or quick design sanity probe | Concise Pre/Post/Assumptions, non-vacuity (`sat`/`run`/`-coverage`), `1` saboteur mutation, `proof_gate.py --strict`, and a 3-line scoped verdict (noting any TCB caveats such as single-checker `warpspec` without Java `TLC`) |
| **Tier B (Full)** | Concurrent/distributed protocol, codebase bug hunt, multi-file/multi-agent proof, or security/production assurance claim | Full 7-part contract (§2), body-last & anti-echo/client-sufficiency checks, 3-example sanity test, context-isolated back-translation (§4.1), `--freeze` / `--check-frozen`, saboteur gate, reference-TCB cross-check, code repro (where code exists), post-green blind boundary audit (when §6 triggers fire), and full 4-part assurance statement / receipt (§6) |

### Pick the Intake Mode & Applicable Workflow Steps

| Intake Mode | Starting Point | Applicable §4 Steps |
| :--- | :--- | :--- |
| **1. Design verification** | Pre-code RFC, ADR, or protocol sketch | Steps 1–5 (skip Step 6 code repro; archive or bridge to code later) |
| **2. Codebase bug hunt** | Existing concurrent, stateful, or algorithmic code | Bug archaeology + `Model <-> file:line` map (`modeling-patterns-and-pitfalls.md` §1), then Steps 1–6 (**must** reproduce counterexamples on unchanged code) |
| **3. PR / Diff race review** | Uncommitted diff, commit, or PR | Model *only* changed transitions & shared state; Steps 1–6; classify findings as *introduced*, *pre-existing*, or *fixed* |
| **4. Spec / proof audit** | Existing `.tla`, `.qnt`, `.als`, `.lean`, `.dfy`, `.rs`, or `.c` proof | **Read-only:** run `proof_gate.py --strict` (add `--check-frozen` only if a baseline exists; never mutate files for `--freeze` or Saboteur), check non-vacuity, semantic alignment, coverage, and §6 seams |
| **5. Proof-guided optimization** | Passing baseline model + correspondence map; removing a lock/check/RTT or adding a fastpath | Prove refinement (`Optimized => Baseline`) or guard implication (`Inv => Guard`), **re-check liveness separately**, keep external trust-boundary checks, then Steps 4–6 |

### When Formal Verification Pays vs. When to Skip It

| Target Shape | Verdict | Why / Alternative |
| :--- | :--- | :--- |
| **State machines & domain lifecycles** (billing/escrow/refunds, leases, policy engines) | **Verify** | Multi-step transitions + conservation/subset invariants hide corner cases |
| **Async, concurrent & distributed protocols** (consensus, replication, WAL recovery, retries, RCU) | **Verify** | Scheduling, reorder/drop, and crash interleavings explode past integration tests |
| **Tricky algorithms, bit-twiddling & fixed-point math** (SIMD/branchless rewrites, fee splits) | **Verify** | Single off-by-one, rounding, or overflow bug corrupts silent state across `2^64` inputs |
| **Untrusted binary/wire parsers & `unsafe` memory loops** (TLV/CBOR framing, ring buffers, FFI) | **Verify + Fuzz** | Pair `Kani`/`CBMC`/`Verus` (or `Anneal` alpha for Lean 4 MIR proofs) with coverage-guided fuzzers + `ASan`/`UBSan`/`Miri` |
| **Relational schemas, RBAC/ABAC delegation & graph rules** | **Verify** | Small-scope relational solving (`Alloy 6`, `Z3`) finds counterexamples in seconds |
| **Metastable load collapse, retry storms & tail latency** | **Do NOT use FV alone** | Logically safe & live protocols still collapse under saturation; use discrete-event load simulation & open-loop tail-latency benchmarks |
| **Stateless CRUD, UI layout, SQL/HTTP wiring, SDK glue** | **Skip FV** | Integration tests, static types, and schema validation dominate |

### Extract the Pure Transition Kernel & Bound the Human-Review Surface First
Never feed sockets, ORMs, async runtimes, wall clocks, or JSON soup to a model
checker or prover. Split every model into three layers: *(a) pure deterministic
functions* (`applyOp(s, args)`), *(b) thin guarded actions* (guard + input pick
+ `s' = applyOp(...)` + frame), and *(c) frozen properties* in their own block
or `Specs/` module. Aim for a **bounded human-review surface** (`spec-integrity-and-boundary-audits.md` §4): humans should only need to audit *stated
specifications* and the *TCB/assumption audit log*, never proof bodies.
Explicitly list what sits **inside** the verification boundary
(`Model <-> file:line`) vs. **outside** it (unverified shell & TCB). When
verifying agent workflows, deploy/trading scripts, or policy-gated tools,
derive safety properties directly from an explicit `(External Action × Declared
Rule)` matrix — checking every rule-scope boundary (for example opening vs.
closing actions) plus error-degradation and non-zero exit-code clauses so
silent fallbacks surface as counterexamples.

---

## 2. The 7-Part Formal Specification Contract (Before Any Syntax)

Most verification failures are **specification bugs** — proving the wrong
property, hiding an unrealistic assumption, or writing a vacuous precondition.
Write this contract in plain math/prose before encoding tool syntax (on Tier A,
condense to items 1, 4, 5, and 7):

1. **Environment, Fault & Arithmetic Assumptions** (with *what breaks if false*):
   - *Network:* Unordered monotonic `Set` (drop, reorder, replay — default) vs. `Seq` (only single live TCP stream without reconnects).
   - *Failures:* Crash-stop vs. crash-recovery (`durable` vs. `volatile` + unflushed buffer) vs. Byzantine inputs.
   - *Atomicity grain:* Every `await`, RPC, or lock release splits an action into distinct steps.
   - *Time:* Prefer logical epochs/fencing tokens; model safety timeouts as unconstrained nondeterministic actions.
   - *Arithmetic & bounds:* Unbounded $\mathbb{Z}$ (misses wraparound) vs. fixed-width `BitVec`, plus explicit finite bounds.
2. **State Space ($\Sigma$), Abstraction Map ($\alpha$) & Ghost State:** Minimal mathematical collections (sets, maps, records, closed enums). Document $\alpha : \text{Concrete} \to \Sigma$; mark auxiliary proof-only variables `ghost` (real actions never branch on them).
3. **Representation Invariant (`TypeOK` / `ValidRep`) & Initial State (`Init`):** Exact domain of every variable; never leave a variable unconstrained in `Init`.
4. **Actions: Guards vs. Caller Preconditions, Postconditions & Frame:**
   - **Enabling Guard** (`TLA+`/`Quint`/`Alloy`): false disables the step (over-tight guards silently deadlock or make actions unreachable).
   - **Caller Precondition** (`requires` in `Dafny`/`Verus`/`Frama-C`/`Kani`/`Lean 4`): false makes the call unverified (contradictory `Pre` proves `false ==> Post` vacuously).
   - Every action specifies: *(a)* guard/precondition, *(b)* postcondition/next-state relation, and *(c)* explicit frame (`UNCHANGED` / `modifies` / `assigns`).
   - **Premise & spec-gaming hygiene:** Never accept caller-supplied `Certificate`/`Witness`/`Bridge`/`Run` records that smuggle in conclusions without an earlier constructor proof; never prove disconnected `algo_ok /\ (Valid(x) <-> ...)` without linking `x` to the actual output; audit quantifier order (`∀∃` vs. `∃∀`) and capability scope (noncomputable existence ≠ executable ≠ complexity bound; support ≠ probability law); keep proof-internal typeclasses (e.g., Lean `[DecidableEq α]`) out of public specs.
5. **Target Safety Property $P(s)$ vs. Inductive Invariant $I(s)$:** Keep the human-readable 5-line domain law $P(s)$ separate from inductive strengthening $I(s)$ ($I \implies P$).
6. **Progress (Loop Variants vs. Temporal Liveness & Fairness):** Terminating loops/recursion require a well-founded `decreases` variant. Reactive liveness (`P ~> Q`, `[]<>Q`) comes *after* safety, uses per-actor/per-action fairness (`WF_vars`/`SF_vars`, never bare `WF_vars(Next)` alone), keeps `Spec` machine-closed (liveness goals in `PROPERTY` only, `FV016`), and puts fault caps in perturbation guards — never `.cfg` `CONSTRAINT`.
7. **Non-Vacuity & Reachability Witnesses:** Name `2–4` concrete milestones (`CanCommit`, `CanFenceStaleWorker`) that **must** be reachable from `Init`.

---

## 3. Tool Selection Router & Availability Fallback

Choose the **lightest automated, counterexample-producing tool** for the bug class:

| Problem Shape | Primary Tooling | Key Strengths & Limits |
| :--- | :--- | :--- |
| **Bit-vector tricks, fixed-point / fee math, branchless/SIMD equiv., config SAT** | **`Z3`**, **`Lean 4`** (`bv_decide` for bitwise/shifts/add; `BitVec.toNat` + `omega` for wide `*`/`/`/`%`) | Bit-blasting times out on wide variable `*`/`/` — lift wide `mul`/`div` to `Nat`+`omega` (Lean) or `Int`+overflow obligation (Z3) |
| **Relational graphs, RBAC/ABAC delegation, topology, memory models** | **`Alloy 6`** | Instant small-scope visual counterexamples (`for 5`); bounded bug-finding, not unbounded proof |
| **Async / distributed protocols, crashes, retries, leases, state machines** | **`TLA+`/`PlusCal`** (`TLC`, `warpspec`, `Apalache`), **`Quint`**, **`Stateright`**, **`P`**, **`Hypothesis`** | Iterate fast & push `10^8+` states or NDJSON conformance with `warpspec`, cross-check Tier B sign-off in `TLC`; escalate to `Apalache`/`TLAPS` only for symbolic/unbounded proofs |
| **In-process lock-free atomics, mutexes & async interleavings** | **`loom`/`shuttle`** (Rust), **`GenMC`/`CDSChecker`** (C/C++) | Exhaustive schedule exploration on real source without spec translation |
| **Bounded safety of real C/Rust/Python code** (parsers, slices, zero UB/panic) | **`Kani`** (Rust), **`CBMC`** (C/C++), **`CrossHair`** (Python) | Verifies production source directly; never disable unwinding checks (`--unwinding-assertions` for CBMC < 6) |
| **Unbounded imperative algorithms, arrays/trees, OS/storage** | **`Dafny`**, **`Verus`/`Creusot`** (Rust), **`Frama-C WP`** (C) | Proves arbitrary $N$; needs loop invariants, frames, variants, and trigger-clean quantifiers |
| **Inductive algorithms, policy evaluators, crypto math, `unsafe` Rust MIR, Reference Oracles** | **`Lean 4`** (+ `Charon`/`Aeneas`, or `Anneal` alpha for `unsafe` Rust MIR), **`SAW`/`HolBA`** | Tiny trusted kernel; pair pure reference models with differential fuzzing or external semantics grounding (`Miri`/`rustc`) |

**Tool availability, pinning & zero-install fallback:** Probe installed binaries
read-only before committing (`z3`, `lean`, `lake`, `tlc`, `warpspec`,
`apalache-mc`, `quint`, `alloy`, `cargo-kani`, `cargo-anneal`, `verus`, `dafny`,
`cbmc`, `frama-c`). Ask user permission before installing missing toolchains and install
only from checksum- or signature-verified pinned releases or `--locked` builds
(never `curl | sh` or unpinned runtime downloaders). If the preferred prover is
unavailable and the user declines installation, fall back transparently to
zero-install bounded checks (stdlib Python explicit-state BFS explorer,
`Hypothesis` `RuleBasedStateMachine`, or `z3` if installed) and report the
reduced scope honestly.

---

## 4. Iterative Verification Workflow & Anti-Cheat Gates

Wrap **every** solver, model-checker, and racy repro command in an explicit
outer `timeout` (a hung repro test is often the deadlock you are hunting). Apply
the steps matching your Tier and Intake Mode (§1):

1. **Write, Sanity-Test, Align & Freeze the Spec Contract:**
   - **Body-Last Spec Archaeology (Modes 2, 3, 5):** Draft initial `Pre`/`Post` from `>= 2` non-body channels first (docstrings/`# Safety` comments, tests/callers, RFC/ABI specs) before reading the implementation body; if the body contradicts `>= 2` non-body channels, **stop and raise an Intent Decision** instead of silently relaxing the spec (`spec-integrity-and-boundary-audits.md` §1).
   - **Anti-Echo, Attribution, Client-Sufficiency & 3-Example Sanity Gate** (before proving): reject branch-for-branch AST echoes *and* invariant-only specs that omit command-to-outcome attribution; evaluate `Pre`/`Post` on `3` concrete inputs — *(1) Right* accepted, *(2) Wrong* rejected, *(3) Trivial/degenerate* (`[]`/`0`/`none`) rejected; on Tier B, prove a temporary **black-box caller scratch theorem** using *only* `Pre + Post` (never the proof or body) and record **mechanically evidenced** clause coverage (`clauses: N, client-exercised: M` mapped to actual assertions/theorems, never prose-only tallies; `spec-integrity-and-boundary-audits.md` §2).
   - **Context-Isolated Semantic Alignment Check (Tier B — before freezing & at closeout):** Run a fresh reviewer context (no authoring chat or proof-repair logs) to back-translate the formal spec into plain prose/math, unfolding named predicates (never trusting names like `Valid`/`isOptimal`), and compare against raw source requirements with a strict materiality bar (`spec-integrity-and-boundary-audits.md` §3).
   - **Freeze, Isolate & Separate Spec Commits (Tier B):** Keep trusted specs in read-only `Specs/` modules with **statement-origin separation** (import only minimal targeted foundation modules—never `Proofs/`, automation libraries, or monolithic Lean `import Init`—and pair high-assurance specs with default-deny syntactic allowlists), snapshot with `proof_gate.py --freeze`, and land spec changes in their own commit *ahead* of proofs tagged `initial | tightening | weakening | refactor`. Never weaken a postcondition or tighten a caller precondition to fix a stuck proof; strengthen only internal inductive/loop invariants.
   - **Blind-Critic Spec-Amendment Gate:** If a spec edit (`weakening`) seems unavoidable, validate in a fresh critic context against *(a) Necessity* (concrete counterexample/disproof, never *"got stuck"*), *(b) Safety* (checked at all callers), and *(c) Minimality* (logged as `DEC-NNNN`/`DEV-XX`), following the 3-layer **Missing-Premise Repair Ladder** (`spec-integrity-and-boundary-audits.md` §3: universal dichotomy → primitive condition + witness bridge → labeled proof-level conditional), then re-run client-sufficiency and sanity checks.
2. **Simulate / Try to Refute First, Prove Second:**
   - Test conjectures with fast execution or randomized search (`#guard`, `plausible`, `quint run`, `warpspec check --simulate`, `TLC -simulate`, `RuleBasedStateMachine`) before slow exhaustive BFS or inductive proofs. Certify false claims with a closed negation theorem or minimal counterexample trace.
3. **Prove Non-Vacuity & Action Coverage at Minimal Bounds:**
   - `Z3`: assert `sat` on preconditions *before* checking `Pre /\ Not(Post)` is `unsat`.
   - `TLA+`/`Quint`: inspect exit codes (`0` pass; `10` assumption/postcondition; `11` deadlock; `12` invariant; `13` property/liveness; `14` assert), confirm every action has `> 0` distinct transitions (`TLC -coverage 1` / `warpspec --coverage`), and trigger an inverted bait witness.
   - `Alloy`: execute `run { ... }` witnesses before `check { ... }`.
   - `Kani`: confirm `kani::cover!(...)` is `SATISFIED` on key branches.
4. **Run the Saboteur (Mutation / Historical-Bug) Gate** *(skip on read-only Mode 4)*:
   - Temporarily plant **one realistic bug** (prefer re-introducing a historical bug from `git log` on brownfield repos; else delete a fencing guard, flip `<=` to `<`, or break conservation), verify the checker/prover **fails**, then restore immediately.
5. **Close the Proof, Escape Scaling Cliffs & Run `scripts/proof_gate.py`:**
   - **Stuck-proof & scaling-cliff stop-rule:** Cap retries at **`<= 3` targeted attempts per obstruction class** (API drift, SMT timeout, TLC OOM, missing invariant), and stop thrashing immediately if proof-to-code ratio crosses **`> 15:1` LOC** or **`2` focused turns fail to shrink the remaining goal**. Revert failed exploratory proof edits cleanly before switching algebraic representation (e.g., `Model + DomainProof` split or scalar reference equivalence for `unsafe`/SIMD; `modeling-patterns-and-pitfalls.md` §3); propose helper/loop splits in production code to the human rather than silently editing specs or out-of-scope source, or report `inconclusive` with the exact obstruction.
   - **Tool-specific sign-off** (full flags & traps in `representations-and-templates.md`):
     - *TLA+:* Cross-check Tier B passing `warpspec` verdicts at baseline bounds in reference Java `TLC` (identical distinct-state counts); on Tier A / zero-JVM exploratory runs, single-checker `warpspec` is allowed if disclosed as a TCB caveat.
     - *Lean 4:* Count a theorem as closed **only** when imported by a built root target (`lake build`), compile with `-DwarningAsError=true` (`lake lean <file> -- -DwarningAsError=true`, or `lake build +<Module> --rehash` when `warningAsError` is enabled in Lake; bare `lake env lean` trusts stale `.olean`s and `sorry` exits `0`), **inspect the full diagnostic stream** (exit-0 `PANIC` / `internal error` is a failure!), and verify `#print axioms` lists only `propext`, `Quot.sound`, `Classical.choice` (plus `<thm>._native.bv_decide.ax_*` only when `bv_decide` is intended; flag `native_decide` / `Lean.ofReduceBool` / `Lean.trustCompiler`). For `.olean`-free and multi-kernel high-assurance replay, export proof terms via `lean4export` + `leanprover/comparator` or independent out-of-process NDJSON kernels (`nanoda`, `con-ron`; note `lean4checker --fresh` still reads `.olean` files).
   - **Run the deterministic hygiene gate directly via its `+x` shebang** (never prepend `python3`, env vars, or shell chaining):
     ```sh
     <skill-dir>/scripts/proof_gate.py --strict <paths>                                 # Tier A / Mode 4
     <skill-dir>/scripts/proof_gate.py --strict --check-frozen <paths>                  # Tier B (requires snapshot/git baseline)
     <skill-dir>/scripts/proof_gate.py --strict --fail-on-taint --check-frozen <paths>  # CI / dev-loop (blocks waivers too)
     ```
     Waivers (`fv-gate: allow FVxxx -- <reason>`) silence one rule on one line (or the next line if on a comment-only line), require explicit human approval, and visibly mark the gate's `--json` / human summary as **`tainted`** (`taint_reasons` — covering static gate shortcuts only; pass `--fail-on-taint` in automated CI/`dev-loop` gates to fail closed on waivers, and record external taints such as unverified `unsafe`/FFI or bounded fallbacks in §6). Freeze scope covers cross-file Lean transitive closure, Python spec definitions + referenced `class`/`type` aliases/imports/local helpers + spec-call guards/assertions, single-file TLA+/Quint/Alloy scaffolding closure (`IndInv*`/`Aux*`/`Lemma*`/`*Helper*` stay editable while unreferenced), and contract heads/specs in Dafny/Rust/C (`proof_gate.py --help` and `representations-and-templates.md` for details).
6. **Reproduce Counterexamples in Real Code** *(Modes 2, 3, 5; skip on pre-code Mode 1 and read-only Mode 4)*:
   - Reproduce every counterexample deterministically against unchanged production code (barriers, fake clocks, `loom`/DST) and classify honestly: `REPRODUCED` (fix code + model + regression test), `MASKED` (name the downstream mask), `ENV_LIMITED`, or `MODEL_ARTIFACT` (repair model, never report as a code bug).

---

## 5. Model Lifecycle & Bridging the Spec-to-Code Gap

Declare every model's lifecycle upfront so specs never rot into shelfware:
- **Exploratory Snapshot:** Archive with its ADR (`DEC-NNNN`) tagged `status: exploratory-snapshot`; never claim ongoing code conformance.
- **Living Specification (`SPEC-NNNN` / `INV-*`):** Maintain its `Model <-> file:line` map **and** wire at least one deterministic CI bridge:
  1. **Direct Source Verification:** `cargo kani`, `cbmc --unwinding-assertions`, `verus`, `frama-c -wp -wp-rte`, or `loom` in CI.
  2. **Executable Reference Oracle + Differential Fuzzing:** Verified `Lean 4`/`Dafny` pure oracle compared against production code over `10^5+` inputs via $\alpha$.
  3. **Execution Trace Validation (preferred for distributed/async/DST):** Emit structured NDJSON traces from integration/chaos/DST tests and validate against `Init` and `[Next]_vars` (`warpspec conform` or `SpecTrace.tla` in `representations-and-templates.md` §1).
  4. **Model-Based Testing & Golden Export (preferred for single-process engines & `dev-loop` handoff):** Replay model traces (`TLC -dumpTrace json`, `quint run --mbt`, `Stateright`, `Hypothesis`) against the SUT via Action Adapters + $\alpha(\text{SUT}) == s_{\text{model}}$. When handing off to downstream TDD slices (e.g., `dev-loop` `M-NNN` → `T-NNN`), export machine-readable fixtures under `tests/golden/<cap>-*.json` / `.ndjson` containing: *(a)* valid positive transition traces, *(b)* rejected negative cases (fencing/invariant violations), and *(c)* fixed-width boundary vectors (`0`, `1`, `T::MAX - 1`, `T::MAX`) whenever the target uses fixed-width integers.
  5. **1:1 Runtime Guards (`check_rep()`):** Mirror `ValidRep(s)`, `Pre`, and `Post` in `debug_assert!` on every test/canary run.
- **Canonical SDD / `dev-loop` Artifact Layout (proportional to tier):**
  - *Tier A (small scope):* single model file + `.fv-frozen.json` under `docs/specs/<cap>/models/`, plus compact boundary/oracle vectors in `tests/golden/<cap>-*.json`.
  - *Tier B (full protocol / security / `unsafe` boundary):* `docs/specs/<cap>/models/specs/` + `proofs/` + `.fv-frozen.json` + `receipt.json` (binding commit/spec hashes, bounds, prover/fallback mode, external `taint_reasons`, and `Model <-> file:line` map populated/verified at closeout) + `tests/golden/<cap>-*`.

---

## 6. Hard Limits of Formal Methods, Post-Green Audits & Honest Reporting

Even flagship verified systems (`seL4`) have shipped vulnerabilities in verified
configurations because real executions crossed unmodeled boundaries (detailed
6-point seam audit, external grounding against self-confirming AI loops, and
post-green blind boundary-audit protocol in
`spec-integrity-and-boundary-audits.md` §§4–5: *omitted hardware/OS state,
entry/exit ABI & FFI glue, unverified `Init`/boot/migrations, idealized
ISA/cache/TLB/DB axioms, `#ifdef`/fastpath/SMP drift, and side
channels/DoS/metastability*).

### Post-Green Blind Boundary-Audit Triggers (Tier B)
After the prover exits `0` and *before* merging/shipping, run a read-only blind
boundary audit whenever the target includes: *(1)* `unsafe`/`extern`/FFI/raw
pointers/slices/`asm!`, *(2)* non-default compiler or build flags (panic
strategy, overflow checks, target triple, `#ifdef`/fastpath/SMP), *(3)* a
**tainted** receipt (`taint_reasons`, active waivers, assumed stubs, excluded
items), or *(4)* any disagreement with a dynamic oracle (`Miri`/sanitizers) or
suspiciously easy green proof on complex `unsafe` code.

### Never Claim Blanket "Verified" Status (Emit Taint-Tracked Receipts)
Emit an explicit **4-part assurance statement** (and on Tier B CI, a structured
machine-readable receipt binding commit/spec hashes, build flags, and explicit
`tainted`/`taint_reasons` covering both `proof_gate.py` static shortcuts *and*
external taints like unverified `unsafe`/FFI, bounded-only fallbacks, or
hand-transcribed model gaps) — never *"this module is formally verified"*:
1. **Checked configuration:** exact commit, build/`#ifdef`/feature flags, target triple, and bounds checked.
2. **Properties & 3 separate evidence axes:** exact properties checked (and excluded: liveness, side channels, etc.), reporting separately: **checker-closed** (prover/BFS + any independent kernel replay passed), **source-aligned** (context-isolated semantic review passed), and **human-reviewed** (human signed off on spec, `DEV-XX`, and any `taint_reasons`).
3. **Assumed environment, TCB, taint & `DEV-XX` deviations:** compiler, FFI glue, hardware/DB semantics, external grounding checks (e.g., `Miri`/`rustc`, negative fail-closed boundary tests), and every waiver, taint flag, or model idealization with residual risk.
4. **Unverified perimeter & defense-in-depth:** what sits outside the proof and which fuzzers, sanitizers (`ASan`/`UBSan`/`TSan`/`Miri`), differential tests, and load simulations guard it.

**Simulation $\neq$ Proof:** When randomized simulation or bounded sampling
passes without exhaustive proof, report *"no counterexample observed in N runs
(depth <= D)"* — **never** *"verified"* or *"the invariant holds"*.

---

## Before You Finish (`formal-verification` Checklist)

| Smell / Anti-Pattern | Required Fix |
| :--- | :--- |
| Authoring a spec by copying the code body (bug-mirroring or AST echo) | Draft `Pre`/`Post` body-last from `>= 2` non-body channels (stop on contradictions); state independent laws and run a Tier B black-box client-sufficiency scratch theorem (`clauses: N, client-exercised: M`) |
| Proving a spec without concrete sanity or source alignment | Run 3-Example Sanity Test (and Tier B context-isolated back-translation unfolding named predicates) before freezing; land spec diffs in a separate commit tagged `initial`/`tightening`/`weakening`/`refactor` |
| Projecting conclusions from caller-supplied `Certificate`/`Witness` or checking unlinked `x` | Derive certificates from domain primitives and tie properties directly to actual runner/transition outputs |
| Passing `unsat` / `check` / `TLC` with zero reachability or coverage | Verify `sat` / `run {}` / `TLC -coverage` (`> 0` hits per action) and concrete milestone reachability |
| Weakening a safety theorem, tightening `requires`, or thrashing on a stuck proof | Freeze specs (`--freeze` / `--check-frozen`) with statement-origin separation; stop at `> 15:1` LOC, `2` non-shrinking turns, or `<= 3` retries per obstruction; revert failed proof edits before switching representation (`Model + DomainProof`) |
| Skipping mutation testing or running it on read-only Mode 4 | Plant `1` realistic saboteur mutation on Modes 1–3/5 and verify failure; keep Mode 4 strictly read-only |
| Reporting a model counterexample as a code bug without repro | Reproduce deterministically on unchanged source (`loom`/DST, fake clocks) and add a regression test |
| Shipping a green proof with `unsafe`/FFI, non-default flags, or active waivers unaudited | Run a post-green blind boundary audit and emit a scoped 4-part assurance statement / receipt exposing `tainted`/`taint_reasons`, 3 evidence axes, and unverified perimeter |

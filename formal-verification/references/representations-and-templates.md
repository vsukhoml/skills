# Formal Representations, Idiomatic Templates & Tool Traps

Load this reference after completing the 7-part Formal Specification Contract
(`SKILL.md` §2) to encode the isolated kernel idiomatically and avoid silent
tool-specific soundness traps.

## Contents

1. [TLA+ (`TLC`, `warpspec` & `Apalache`) and `Quint`](#1-tla-tlc--apalache-and-quint)
2. [Alloy 6 (Relational + Temporal)](#2-alloy-6-relational--temporal)
3. [Z3 (`Python`) & Lean 4 (`bv_decide` & Executable Oracles)](#3-z3-python--lean-4-bv_decide--executable-oracles)
4. [Dafny, Verus, Kani, CBMC & Frama-C WP](#4-dafny-verus-kani-cbmc--frama-c-wp)

---

<a id="1-tla-tlc--apalache-and-quint"></a>
## 1. TLA+ (`TLC`, `warpspec` & `Apalache`) and `Quint`

Use for asynchronous, concurrent, and distributed state machines with message
loss, duplication, reordering, retries, and node crash-recovery.

### Idiomatic TLA+ Module & `.cfg` Skeleton (`FencedLease.tla`)

```tla
---- MODULE FencedLease ----
EXTENDS Naturals, FiniteSets

CONSTANTS Nodes, MaxEpoch
ASSUME Nodes /= {} /\ MaxEpoch \in Nat \ {0}

VARIABLES
  leaseOwner,     \* Current coordinator view: Node or "None"
  currentEpoch,   \* Monotonic fencing token issued by coordinator
  nodeEpoch,      \* [Nodes -> Nat] highest token held by each worker
  storageEpoch,   \* Highest token ever accepted by storage (fences zombies!)
  inFlightWrites  \* Set of [node: Nodes, epoch: Nat] messages on wire

vars == <<leaseOwner, currentEpoch, nodeEpoch, storageEpoch, inFlightWrites>>
None == "None"

\* `\in SUBSET` (not `\subseteq`) lets TLC enumerate TypeOK as an initial predicate.
\* TLA+ is untyped ZFC: out-of-domain `f[x]` or empty `CHOOSE` yields an unspecified math
\* value rather than a static error, so keep `TypeOK` active in `INVARIANT` on every run!
TypeOK ==
  /\ leaseOwner \in Nodes \cup {None}
  /\ currentEpoch \in 0..MaxEpoch
  /\ nodeEpoch \in [Nodes -> 0..MaxEpoch]
  /\ storageEpoch \in 0..MaxEpoch
  /\ inFlightWrites \in SUBSET [node: Nodes, epoch: 1..MaxEpoch]

Init ==
  /\ leaseOwner = None
  /\ currentEpoch = 0
  /\ nodeEpoch = [n \in Nodes |-> 0]
  /\ storageEpoch = 0
  /\ inFlightWrites = {}

\* Action 1: Coordinator grants a new lease (enabling guard + primed updates + frame)
GrantLease(n) ==
  /\ leaseOwner = None
  /\ currentEpoch < MaxEpoch
  /\ leaseOwner' = n
  /\ currentEpoch' = currentEpoch + 1
  /\ nodeEpoch' = [nodeEpoch EXCEPT ![n] = currentEpoch + 1]
  /\ UNCHANGED <<storageEpoch, inFlightWrites>>

\* Action 2: Lease expires at coordinator while worker STILL thinks it holds lease!
ExpireLease ==
  /\ leaseOwner /= None
  /\ leaseOwner' = None
  /\ UNCHANGED <<currentEpoch, nodeEpoch, storageEpoch, inFlightWrites>>

\* Action 3: Worker emits a write carrying its local epoch (may be stale/zombie)
SendWrite(n) ==
  /\ nodeEpoch[n] > 0
  /\ inFlightWrites' = inFlightWrites \cup {[node |-> n, epoch |-> nodeEpoch[n]]}
  /\ UNCHANGED <<leaseOwner, currentEpoch, nodeEpoch, storageEpoch>>

\* Action 4: Storage accepts write ONLY if m.epoch >= storageEpoch (fencing rule)
AcceptWrite(m) ==
  /\ m \in inFlightWrites
  /\ m.epoch >= storageEpoch          \* SABOTEUR: delete this guard; TLC must violate NoStaleWriteAccepted
  /\ storageEpoch' = m.epoch
  /\ UNCHANGED <<leaseOwner, currentEpoch, nodeEpoch, inFlightWrites>>
  \* Note: keeping m in inFlightWrites models network replay/duplication for free!

Next ==
  \/ \E n \in Nodes : GrantLease(n) \/ SendWrite(n)
  \/ ExpireLease
  \/ \E m \in inFlightWrites : AcceptWrite(m)

Spec == Init /\ [][Next]_vars

\* TARGET SAFETY PROPERTY (an action property, checked as PROPERTY): storage
\* never accepts a write older than one it already accepted, so a zombie
\* holder of an expired lease can never overwrite a newer holder's data.
NoStaleWriteAccepted == [][storageEpoch' >= storageEpoch]_storageEpoch

\* Inductive strengthening (relates wire messages and worker state). TLC's normal
\* run checks it only on reachable states; FencedLeaseInd.cfg checks inductiveness.
InductiveInv ==
  /\ TypeOK
  /\ storageEpoch <= currentEpoch
  /\ \A n \in Nodes : nodeEpoch[n] <= currentEpoch
  /\ \A m \in inFlightWrites : m.epoch <= currentEpoch

\* REACHABILITY BAIT (invert in a separate .cfg run to witness a zombie rejection!):
CanFenceStaleWorker ==
  ~(\E n1, n2 \in Nodes :
      n1 /= n2 /\ nodeEpoch[n1] > 0 /\ nodeEpoch[n1] < storageEpoch /\ leaseOwner = n2)
====
```

Companion `FencedLease.cfg` (normal run), `FencedLeaseInd.cfg` (inductiveness:
TLC starts from **every** state satisfying `InductiveInv`, so any violation
proves the invariant is not inductive), and `FencedLeaseBait.cfg` (witness:
TLC **must** report `CanFenceStaleWorker` violated, proving a zombie can be
fenced):
```text
\* FencedLease.cfg
CONSTANTS
  Nodes = {n1, n2}
  MaxEpoch = 3
SPECIFICATION Spec
INVARIANTS
  TypeOK
  InductiveInv
PROPERTY
  NoStaleWriteAccepted

\* FencedLeaseInd.cfg
CONSTANTS
  Nodes = {n1, n2}
  MaxEpoch = 3
INIT InductiveInv
NEXT Next
INVARIANT InductiveInv
CHECK_DEADLOCK FALSE \* starts from unreachable states that may have no successor

\* FencedLeaseBait.cfg
CONSTANTS
  Nodes = {n1, n2}
  MaxEpoch = 3
SPECIFICATION Spec
INVARIANT CanFenceStaleWorker
```

Write the target property so the saboteur gate can fail: a bound like
`storageEpoch <= currentEpoch` still holds after the fencing guard is deleted,
so it proves nothing about fencing. `NoStaleWriteAccepted` fails as soon as the
guard is removed (TLC exit `13`, *"Action property NoStaleWriteAccepted is
violated"*). With TLC 1.7.4, the normal and inductiveness runs pass (365 and
13,683 distinct states), the bait run fails with exit `12`, and the saboteur
fails with exit `13`.

**`MCSpec.tla` companion-wrapper pattern (pairs cleanly with `--freeze`):** The
single-file example above inlines `MaxEpoch` and `CanFenceStaleWorker` for
brevity. In production repos, keep `Spec.tla` pure and place finite model
constants (`Max*`), `StateConstraint`, `ActionConstraint`, `Permutations(Nodes)`
(`EXTENDS TLC`), `ALIAS`, and bait witnesses in a companion `MCSpec.tla`
(`EXTENDS Spec`) + `MCSpec.cfg`. Freezing `Spec.tla` (`proof_gate.py --freeze`)
then locks the protocol rules and safety theorems while letting engineers tune
bounds, trace aliases, and smoke witnesses in `MCSpec.tla` without tripping
`FV013`.

### Sharp TLA+ / TLC / Apalache / Quint Traps

- **`CONSTRAINT` & `ACTION_CONSTRAINT` vs. `INVARIANT`:** Bound state spaces via
  `CONSTRAINT StateBound` (state predicate) or `ACTION_CONSTRAINT ActionBound`
  (primed step predicate, e.g., `Cardinality(inFlightWrites') <= 4`, which prunes
  huge successor fan-out *before* fingerprinting) in `.cfg` — **never** by
  putting bounds inside `INVARIANT` (which fails as soon as the bound is
  exceeded) and **never** by turning off `CHECK_DEADLOCK` without knowing why a
  state terminated! If a bound cap causes intentional termination at `MaxEpoch`,
  add an explicit stuttering action (`CapReached == currentEpoch = MaxEpoch /\ UNCHANGED vars`)
  rather than blanket `CHECK_DEADLOCK FALSE`, which hides real protocol deadlocks
  at epoch `1`! **Never use `.cfg` `CONSTRAINT` when checking liveness** — see
  `modeling-patterns-and-pitfalls.md` §3 for bounding perturbations in action
  guards instead.
- **`CHOOSE` is deterministic ($\varepsilon$), NEVER nondeterministic (`\E`) (`FV016`):**
  Writing `LET n == CHOOSE x \in Ready : TRUE IN ...` inside an action does
  **not** branch across `Ready`: `CHOOSE` is a pure function that picks the
  **exact same element** every time `Ready` has the same value, silently pruning
  race interleavings while `-coverage` still reports `> 0` hits! Always write
  `\E n \in Ready : ...` for nondeterministic selection; reserve `CHOOSE` for
  genuinely unique witnesses (`Min(S) == CHOOSE x \in S : \A y \in S : x <= y`)
  or uninterpreted sentinels (`None == CHOOSE v : v \notin Nodes`, overridden as
  a model value in `.cfg`).
- **Primed variable & branching traps in TLA+:**
  1. *Left-to-right binding:* TLC evaluates conjuncts left to right, so
     `x' > 0 /\ x' = x + 1` fails (`x'` is read before it is bound); write
     `x' = x + 1 /\ x' > 0`, and never reference `x'` inside a helper before TLC
     binds it.
  2. *Double-priming tests equality, never overwrites:* The first `x' = e1` binds
     `x'` in the next state; a second `x' = e2` on the same conjunction path
     evaluates `next[x] = e2` — translating sequential code (`x = a; x = b`) as
     `x' = a /\ x' = b` silently disables the action (`FALSE` whenever `a /= b`)!
     Chain intermediate steps with `LET x1 == ... x2 == ... IN x' = x2`.
  3. *Non-short-circuiting `\/` & `\E`, and `IF/THEN/ELSE` completeness:* Unlike
     `||` in imperative code, `A \/ B` and `\E x \in S : A(x)` fork *all* enabled
     successor states without short-circuiting. Every branch of `\/` or
     `IF cond THEN ... ELSE ...` must bind the exact same set of primed variables
     (`cond` itself must stay unprimed when branching over primed updates, or
     write `x' = IF cond THEN e1 ELSE e2`), and every untouched variable must
     appear in `UNCHANGED <<...>>`, or TLC aborts with *"Successor state is not
     completely specified"*.
- **Fairness granularity & machine closure (`FV016`):**
  - **Never rely on `WF_vars(Next)` alone:** `WF_vars(A \/ B)` and
    `WF_vars(A) /\ WF_vars(B)` are **incomparable**; neither implies the other.
    One chatty action (`Heartbeat`) firing forever satisfies `WF_vars(Next)`
    while starving `Recover(n)` forever. Conversely, if `A` and `B` take turns
    being enabled, neither is *continuously* enabled, so per-action `WF` allows
    neither to ever fire, which `WF_vars(A \/ B)` forbids. Quantify per actor
    and per action (`\A n \in Nodes : WF_vars(Recover(n))`); also conjoin
    `WF_vars(A \/ B)` when progress needs *some* of several alternately enabled
    actions, and use `SF_vars` whenever one action's enabling guard flickers
    `FALSE` and `TRUE` repeatedly (retries over lossy channels, contended
    locks). `WF_vars(A)` checks `<<A>>_vars` (`A /\ vars' /= vars`), so no-op
    steps leaving `vars` unchanged never count as progress.
  - **Keep `Spec` machine-closed:** In `Spec == Init /\ [][Next]_vars /\ Fairness`,
    `Fairness` may conjoin *only* `WF_vars(A)` / `SF_vars(A)` over sub-actions
    `A` of `Next`. Conjoining raw temporal goals (`~>`, `[]<>`) into `Spec`
    turns a proof goal into an assumption and masks deadlocks — put liveness
    claims exclusively under `PROPERTY` (`FV016`).
- **`SYMMETRY`, `VIEW` & `ALIAS` soundness limits (`FV015`):**
  - Instantiate symmetric sets with unquoted **TLC model values**
    (`Nodes = {n1, n2}`, never `1..N`, whose `<` and `+` invite symmetry-breaking
    arithmetic; combine disjoint sets via `Permutations(Nodes) \cup Permutations(Keys)`).
  - Declare `SYMMETRY NodePerms` in `.cfg` **only** when `Init`, actions, and
    `INVARIANT`s treat all members identically, without `CHOOSE` or temporal
    liveness (`~>`, `[]<>`, `WF_`, `SF_`). Hidden asymmetry (`leader = n1` in
    `Init` or an invariant naming `n1`) makes `SYMMETRY` **unsound** even for
    pure safety!
  - **Never use `VIEW` just to pretty-print traces:** `VIEW` overwrites TLC's
    state fingerprint — omitting *any* variable that influences future
    transitions **silently collapses distinct reachable states and misses safety
    bugs** (and `VIEW` is unsound with liveness). For readable CLI traces
    (projecting action labels, derived expressions, or state diffs without a GUI
    debugger), use **`ALIAS TraceAlias`** in `.cfg`, which formats error traces
    with **zero** effect on state fingerprints. Always document any `VIEW` or
    `SYMMETRY` line in `.cfg` with an inline `\*` soundness rationale (`FV015`).
- **Action coverage, exit codes & witnesses:** Run `timeout 120s java -XX:+UseParallelGC -jar tla2tools.jar -coverage 1 -dumpTrace json trace.json FencedLease.tla`.
  Check TLC's specific exit codes (`0` = pass, `10` = `ASSUME` or
  `POSTCONDITION` false, `11` = deadlock, `12` = invariant violation, `13` =
  temporal `PROPERTY` violation, liveness or an action property like
  `[][A]_v`, `14` = `Assert` failure, `75`/`76`/`77` = error evaluating the
  spec, an invariant, or a property, `150`/`151` = parse or config error,
  `255` = other failure). Any action
  reporting `0` distinct states generated is dead code (usually an
  unsatisfiable guard). Prove key scenarios actually occur by inverting a
  witness invariant like `CanFenceStaleWorker` in a separate smoke `.cfg`:
  that run must **fail** with a trace.
- **Two-tier `warpspec` acceleration + `TLC` differential sign-off:**
  - *Inner-loop & deep-bound commands (zero JVM):* `warpspec` compiles `.tla` +
    `.cfg` to native code in-process via Cranelift CPU JIT (`50–100×` faster
    than multi-worker Java `TLC`) or to NVIDIA PTX / Apple Metal GPU kernels
    (`3,000×+` faster on `10^8`–`10^9` states) with `CommunityModules`,
    `TLCExt`, and `Randomization` built in:
    ```sh
    warpspec sany --json FencedLease.tla                                    # millisecond SANY parse + level check
    warpspec pcal -wf Spec.tla                                              # byte-identical PlusCal translation (no Java)
    timeout 60s warpspec check FencedLease.tla --tlc-ints --coverage --json # structured check-v1.json + action coverage
    ```
  - *Finite-encoding & `--tlc-ints` trap:* `warpspec` bit-packs finite types from
    `TypeOK` (or `Init`/`Next`) into a narrow default integer width, and packs
    unbounded `Seq(S)` into a fixed number of words (`--seq-words N`). A value
    that does not fit stops the run as `encoding_overflow`; by default
    `warpspec` then re-checks with wider integers or sequences, unless
    `--no-auto-widen` is passed. Values outside the declared type surface as
    evaluation errors (exit `75`/`76`). Always keep `TypeOK` explicit and pass
    **`--tlc-ints`** (TLC's 32-bit integer semantics) or `--int-bits N` (up to
    `32`) whenever integers are not tightly range-typed, and bound sequences
    (`Len(s) <= K`) so the packing stays small.
  - *Sound `SYMMETRY` + liveness & banned CLI shortcuts (`FV010`/`FV014`):*
    Unlike Java `TLC` (which unsafely evaluates temporal properties on the
    symmetry-quotiented graph), `warpspec check` checks temporal properties over
    the unquotiented orbit states by default. **Never** pass
    `--unsafe-symmetry-liveness` or `conform --no-invariants` (`FV010`), and
    never pass `--no-deadlock` or exhaustive `--skip-liveness` on the CLI
    (`FV014`; document intentional `CHECK_DEADLOCK FALSE \* <rationale>` in
    `.cfg` instead).
  - *Mandatory `TLC` differential sign-off & pinned install:* Because `warpspec`
    (`v0.2.x`) is still pre-1.0 alpha, treat its counterexamples as
    self-validating (once reproduced on real code) **but** always cross-check a
    passing `ok` verdict at baseline small bounds in Java `TLC`, confirming
    **identical distinct-state counts** before closing the proof gate. Install
    strictly from SHA-256-verified release archives or
    `cargo install --locked --git https://github.com/praveenperera/warpspec --rev <full-sha> warpspec tla-gpu-gen`
    (Rust `>= 1.97`) — **never** via `curl | sh` or unpinned `install-nvrtc`.
- **PlusCal (`pcal.trans` / `warpspec pcal`), `Apalache` & `Quint`:**
  - *When to use PlusCal:* Pick PlusCal (`(* --algorithm Name ... *)`) for
    sequential per-process control flow (`pc` phases, loops, `await`) where
    hand-writing `pc[p]` + `UNCHANGED` boilerplate is noisy; keep raw TLA+
    actions for reactive, message-driven protocols.
  - *Sharp PlusCal traps (`FV007`):* *(1)* **Labels = atomicity grain:** every
    statement between two labels executes in **one atomic step** — omitting a
    label between a shared read and write hides the race (while assigning a
    variable twice without a label fails translation). *(2)* **Always re-run
    `java -cp tla2tools.jar pcal.trans -nocfg Spec.tla` (or `warpspec pcal -nocfg Spec.tla`) before checking:** never
    hand-edit inside `\* BEGIN/END TRANSLATION` (overwritten on next translate;
    place invariants and temporal properties *below* `\* END TRANSLATION`), and
    never leave an untranslated `--algorithm` comment. `FV007` requires one
    algorithm per module, followed inside the module by a top-level
    `\* BEGIN TRANSLATION` ... `\* END TRANSLATION` block that defines `Init`,
    `Next`, and `Spec`. It also flags any earlier line that mentions
    `--algorithm` or `--fair`, even in a string or comment, because
    `pcal.trans` translates the first such line. The gate cannot tell a stale
    or hand-written translation from a fresh one, so re-translate anyway.
    *(3)*
    `--fair algorithm` only adds coarse process-level `WF_vars(Proc(self))`;
    use `lbl:+` labels or explicit `SF_vars` below `END TRANSLATION` when
    branches/guards flicker.
  - *TLA+ prover escalation (`warpspec` / `TLC` -> `Apalache` -> `TLAPS`):* Exhaust
    small-scope BFS (`warpspec check --tlc-ints` + baseline `TLC` sign-off) and
    medium/large explicit bounds (`10^8`–`10^9` states in `warpspec`) +
    `-simulate` first; escalate to symbolic `Apalache`
    (`apalache-mc check --length=12`) only when wide integer/parameter domains
    blow up explicit states, and to `TLAPS` (`Lean 4`/`Verus`) only when finite
    node bounds cannot witness unbounded quorum or arithmetic laws.
  - *`Quint`:* Start with fast concrete simulation
    (`quint typecheck`, then `quint run --invariant=...` on a concrete instance module
    `module spec_small { import spec(Nodes = Set("n1", "n2")).* from "./spec" }`, since bare
    `const` without instantiation cannot execute!) before exhaustive `quint verify`.
- **Mechanical TLA+ Refactoring Checklists:**
  - *Adding a state variable `v`:* Update all **five** places. A miss in `Init`
    or an `UNCHANGED` makes TLC stop with an error; a miss in `vars` or `TypeOK`
    is silent (stuttering and type checks no longer cover `v`): *(1)*
    `VARIABLES`, *(2)* `vars` tuple, *(3)* `TypeOK`, *(4)* `Init`,
    and *(5)* **every** `UNCHANGED` tuple — including *both* branches of nested
    `IF/THEN/ELSE` and *every* disjunct of `\/` inside actions!
  - *Splitting an atomic action `A` across an interleaving boundary:* Add a
    per-actor `pc[p]` state (`"idle" -> "mid_A" -> "idle"`), store values read in
    half 1 inside an explicit per-actor variable, split `A` into `A_Start(p)`
    (`pc[p] = "idle" /\ pc' = [pc EXCEPT ![p] = "mid_A"]`) and `A_Finish(p)`
    (`pc[p] = "mid_A" ...`), and add `pc` + local state to all other actions'
    `UNCHANGED` lists.

### Execution Trace Validation (`warpspec conform` & `SpecTrace.tla`)

Validate NDJSON logs emitted by integration, chaos, or deterministic-simulation
tests (`SKILL.md` §5 Bridge #3) against `Init` and `[Next]_vars`:

1. **Zero-boilerplate partial-state NDJSON / Apalache-ITF check (`warpspec conform`):**
   Each line of `trace.jsonl` logs observed state fields (`{"leaseOwner": "n1", "storageEpoch": 1, "action": "GrantLease"}`
   or `{"state": {...}, "action": "..."}`; omitted variables match any value, and
   `{"#set": [...]}` / `{"#tup": [...]}` / `{"#map": [[k, v], ...]}` match
   sets/tuples/functions unambiguously). `--hidden N` reconstructs up to `N`
   unlogged internal steps between logged events, checking all `INVARIANT`s and
   `[][A]_v` action `PROPERTY`s along every candidate path:
   ```sh
   timeout 60s warpspec conform FencedLease.tla FencedLease.cfg trace.jsonl --hidden 2 --tlc-ints --json
   ```
   Exit codes: `0` = conforms; `20` = first line matches no `Init` state; `21` =
   transition mismatch (prints `--nearest` candidate spec states and per-variable
   diffs); `22` = invariant or `[][A]_v` action property violated along the log.

2. **Pure Java-TLC constrained trace check (`SpecTrace.tla` + `CommunityModules`):**
   Use when `warpspec` is unavailable, when composing fused events via TLC's
   `A \cdot B` (`-Dtlc2.tool.impl.Tool.cdot=true`), or as a reference TCB
   cross-check (`timeout 60s java -cp tla2tools.jar:CommunityModules-deps.jar tlc2.TLC -config SpecTrace.cfg SpecTrace.tla`):

```tla
---- MODULE SpecTrace ----
EXTENDS FencedLease, Json, Sequences, TLC

CONSTANT TracePath
Trace == ndJsonDeserialize(TracePath) \* 1-indexed Seq of logged JSON events
VARIABLE l                            \* Cursor: 1 .. Len(Trace) + 1

TraceInit == l = 1 /\ Init

\* Constrain only logged fields; TLC nondeterministically reconstructs omitted state!
MatchesEvent(ev) ==
  /\ ("leaseOwner" \in DOMAIN ev) => leaseOwner' = ev.leaseOwner
  /\ ("storageEpoch" \in DOMAIN ev) => storageEpoch' = ev.storageEpoch

\* If one impl event fuses two spec steps, compose with `A \cdot B` (-Dtlc2.tool.impl.Tool.cdot=true).
\* If impl logs no-op heartbeats/resends, allow `[Next]_vars` stuttering on those event kinds.
TraceNext ==
  /\ l <= Len(Trace)
  /\ Next
  /\ MatchesEvent(Trace[l])
  /\ l' = l + 1

\* Event log takes Len(Trace) transitions -> diameter = Len(Trace) + 1
\* (use `diameter = Len(Trace)` if Trace[1] records Init rather than the first transition):
TraceAccepted == TLCGet("stats").diameter - 1 = Len(Trace)
====
```

Companion `SpecTrace.cfg` (TLC exits `10` if the `POSTCONDITION`
`TraceAccepted` is false because TLC rejected the trace before `Len(Trace)`):
```text
CONSTANTS
  Nodes = {"n1", "n2"}
  MaxEpoch = 10
  TracePath = "trace.ndjson"
INIT TraceInit
NEXT TraceNext
INVARIANT TypeOK
POSTCONDITION TraceAccepted
CHECK_DEADLOCK FALSE \* trace intentionally halts at l = Len(Trace) + 1
```

---

<a id="2-alloy-6-relational--temporal"></a>
## 2. Alloy 6 (Relational + Temporal)

Use for structural/graph invariants, access-control delegation hierarchies,
schema constraints, and small-scope temporal state transitions with visual
counterexample inspection.

### Idiomatic Alloy 6 Skeleton (`PermissionSubset.als`)

```alloy
sig Env {}

abstract sig Perm {
  matches: set Env   // denotational meaning: which environments this perm grants
}
sig AllowList extends Perm { allowed: set Env } { matches = allowed }
sig DenyList  extends Perm { denied:  set Env } { matches = Env - denied }

// Candidate syntax-level check a developer might write (BUGGY on DenyList vs AllowList!):
pred naiveCheck[parent, child: Perm] {
  (parent in AllowList and child in AllowList) implies child.allowed in parent.allowed
  (parent in DenyList  and child in DenyList)  implies parent.denied in child.denied
  // Forgot mixed AllowList -> DenyList! Alloy finds counterexample in < 20 ms!
}

// Semantic specification: derived permission never widens access
pred semanticSubset[parent, child: Perm] {
  child.matches in parent.matches
}

// 1. NON-VACUITY WITNESS FIRST (never skip `run` before `check`!)
run NonVacuousMixedPerms {
  some p: AllowList, c: DenyList | semanticSubset[p, c] and some c.matches
} for 4

// 2. SAFETY CHECK
assert DelegationNeverEscalates {
  all p, c: Perm | naiveCheck[p, c] implies semanticSubset[p, c]
}
check DelegationNeverEscalates for 5
```

### Sharp Alloy Traps

- **Inconsistent `fact`s make every `check` pass vacuously:** If two `fact`
  blocks contradict each other, the set of valid instances is empty and
  *every* `check` reports "No counterexample found"! **Rule:** Keep constraints
  in predicates where possible, and pair every `check` module with at least one
  `run` block confirming non-empty instances exist (`scripts/proof_gate.py`
  enforces this via `FV009`).
- **Temporal Alloy (`var` fields) frame trap:** In Alloy 6 temporal models, any
  `var` relation *not* constrained in a transition predicate can take **any
  value whatsoever** in the next step (`r'` is completely free unless you write
  `r' = r`!). Always include explicit frame equations (`x' = x`) on every
  unchanged `var` sig and field, plus a `stutter` action in `always (step1 or step2 or stutter)`.

---

<a id="3-z3-python--lean-4-bv_decide--executable-oracles"></a>
## 3. Z3 (`Python`) & Lean 4 (`bv_decide` & Executable Oracles)

### A. Z3 Fixed-Point Proof Pattern (Always Two Solver Calls!)

Never run a single `unsat` check without first checking that your preconditions
are satisfiable (`sat`). Wide 64-bit `BitVec` multiply and divide of two
variables bit-blast slowly (the `BitVec` version of this proof ran for minutes),
so lift `u64` code to unbounded `Int`s and add the overflow bound as a proof
obligation:

```python
import z3


def verify_fee_split() -> None:
    amount, bps, bps2 = z3.Ints("amount bps bps2")
    u64 = 2**64
    pre = z3.And(0 <= amount, amount < 2**50, 0 <= bps, bps <= bps2, bps2 <= 10_000)

    def fee(rate: z3.ArithRef) -> z3.ArithRef:
        # u64 implementation: (amount * rate + 5_000) / 10_000, rounding half up.
        return (amount * rate + 5_000) / 10_000  # z3 Int `/` floors for non-negative values

    post = z3.And(
        amount * bps2 + 5_000 < u64,                        # intermediate never overflows u64
        fee(bps) <= amount,                                 # never charge more than the amount
        fee(bps) <= fee(bps2),                              # monotonic in the rate
        z3.Abs(fee(bps) * 10_000 - amount * bps) <= 5_000,  # rounding error <= half a unit
    )

    # 1. NON-VACUITY GATE: Preconditions must be satisfiable!
    s_vac = z3.Solver()
    s_vac.add(pre, amount > 0, bps > 0)
    assert s_vac.check() == z3.sat, "Vacuous precondition!"

    # 2. REFUTATION GATE: Search for ANY input satisfying Pre /\ ~Post
    s_ref = z3.Solver()
    s_ref.add(pre, z3.Not(post))
    verdict = s_ref.check()
    if verdict == z3.sat:
        m = s_ref.model()
        raise AssertionError(f"Counterexample: amount={m[amount]}, bps={m[bps]}")
    assert verdict == z3.unsat, f"Solver inconclusive: {verdict}"
    # SABOTEUR: widen the bound to `amount < 2**61`; the solver must find an overflow.
```

Each conjunct of `post` must be able to fail. A clause such as
`fee + net == amount` with `net = amount - fee` is true by construction and
proves nothing.

- **Z3 traps:** On Python ints `/` is float division; on z3 `Int` it is integer
  division; on `BitVec` it is **signed** division. `>>` on `BitVec` is an
  **arithmetic** shift (`z3.LShR(x, k)` is the unsigned logical shift), and `<`,
  `<=`, `/` on `BitVec` are **signed** (`z3.ULT`, `z3.ULE`, `z3.UDiv`,
  `z3.URem` are unsigned). Always test signed vs. unsigned explicitly.

### B. Lean 4: Kernel-Checked `bv_decide` & Executable Reference State Machine

Lean 4 excels at two practical software workflows:
1. **`Std.Tactic.BVDecide`** (`import Std.Tactic.BVDecide`) for fast SAT-backed
   64/128-bit bitwise, mask, shift, and saturating-add proofs (note: `bv_decide`
   checks its LRAT certificate via
   compiled reflection, adding `<thm>._native.bv_decide.ax_*` in `#print axioms`,
   and **times out** if asked to bit-blast 64/128-bit variable `*` + `/`
   dividers — for wide `mul`/`div`/`mod` fixed-point math, lift to `Nat` via
   `BitVec.toNat` + `Nat.div_add_mod` + `omega`!).
2. **Executable Reference Oracles** — pure functional transitions (`step : State -> Cmd -> Option State`)
   with inductive preservation theorems, evaluated against production code via
   differential fuzzing.

```lean
inductive OrderPhase where
  | placed | shipping | cancelled | delivered
  deriving DecidableEq, Repr

structure Order where
  phase   : OrderPhase
  total   : Nat
  shipped : Nat
  charged : Nat
  refund  : Nat
  deriving DecidableEq, Repr

abbrev Valid (o : Order) : Prop :=
  o.shipped ≤ o.total ∧
  o.charged = o.total ∧
  match o.phase with
  | .cancelled => o.refund = o.charged - o.shipped
  | _          => o.refund = 0

def cancel (o : Order) : Option Order :=
  match o.phase with
  | .placed | .shipping =>
      some { o with phase := .cancelled, refund := o.charged - o.shipped }
  | _ => none

-- 3-EXAMPLE SPEC SANITY CHECK (Right, Wrong, Trivial — run BEFORE proving!):
-- (`Valid` is `abbrev` so `Decidable` synthesizes directly; for a plain `def`, use `simp [Valid]`!)
#guard cancel ⟨.shipping, 100, 40, 100, 0⟩ == some ⟨.cancelled, 100, 40, 100, 60⟩
example : Valid ⟨.cancelled, 100, 40, 100, 60⟩ := by decide
example : ¬ Valid ⟨.cancelled, 100, 40, 100, 50⟩ := by decide
example : ¬ Valid ⟨.cancelled, 100, 40, 100, 0⟩ := by decide

theorem cancel_preserves_valid (o o' : Order)
    (hv : Valid o) (hc : cancel o = some o') : Valid o' := by
  unfold cancel at hc
  cases hphase : o.phase <;> simp [hphase] at hc
  all_goals
    subst hc
    rcases hv with ⟨hship, hchg, _⟩
    exact ⟨hship, hchg, rfl⟩

-- Axiom audit (must list ONLY foundational axioms, NEVER sorryAx or custom axioms):
#print axioms cancel_preserves_valid
```

- **Lean 4 traps:**
  - **Build & `sorry` exit-0 trap:** Bare `lean` / `lake build` exits `0` when
    `sorry` is present (emitting only a warning!), and `lake env lean <file>`
    trusts stale `.olean` imports. Always verify with
    `lake lean <file> -- -DwarningAsError=true` (or
    `lean -DwarningAsError=true <file>` for standalone files) plus
    `scripts/proof_gate.py`.
  - **Natural subtraction (`Nat.sub`) & division by zero:** In Lean `Nat`,
    `3 - 5 = 0` and `x / 0 = 0` (total by truncation/default!). For financial
    balances, signed offsets, or bug hunting where underflow matters, use
    **`Int`** or **`BitVec 64`** so `a - b` cannot silently clamp at `0`!
  - **Opaque `Float` & `noncomputable` witnesses:** Lean's `Float` operations are
    opaque to the kernel (even `x + 0.0 = x` is unprovable); model fixed-point
    `Int`/`Rat`/`BitVec` instead. Never implement an executable `def` via
    `Classical.choose` / `noncomputable` — it typechecks while computing nothing!
  - **Typeclass instance pollution:** Introducing a local `let mSub : C α := ...`
    inside a tactic block shadows the ambient `[inst : C α]` instance during
    later elaboration, causing mysterious type mismatches; bind `[m0 : C α]`
    explicitly in the signature and pin ambient facts with `@` before `let`!
  - **Ban `native_decide` in high-assurance proofs:** `native_decide` adds a
    `<thm>._native.native_decide.ax_*` axiom (`Lean.ofReduceBool` on older
    toolchains) that trusts native codegen and the C runtime; prefer `decide`
    (`decide +kernel`), `omega`, `grind`, or `bv_decide`.
  - **Transitive statement closure (`Specs/` vs. `Proofs/` & fresh-kernel replay):**
    A theorem statement is only as trustworthy as every non-`Prop` `def` and type
    in its **transitive declaration closure**. `proof_gate.py --freeze` freezes
    that closure (Rule 5) across every Lean file in the same run, together with
    the instances, notations, and macros it uses and every `open`, `variable`,
    `include`, `omit`, `import`, `attribute [instance]`, `macro_rules`, `elab`,
    and `elab_rules` command. Pass `Specs/` and `Proofs/` to one run: importing
    a local module the run does not scan fails the gate (`FV013`), and
    `--freeze` refuses it. On multi-agent or security-critical Lean projects,
    place trusted definitions and target theorem signatures (`Challenge`) in
    read-only `Specs/` modules, put agent-authored proofs (`Solution`) in
    `Proofs/` modules, and replay exported kernel terms via `lean4export` +
    `leanprover/comparator` (or `lean4checker --fresh`, optionally sandboxed) so
    verification never trusts `.olean` caches or Lake build plugins.

---

<a id="4-dafny-verus-kani-cbmc--frama-c-wp"></a>
## 4. Dafny, Verus, Kani, CBMC & Frama-C WP

### Contract & Loop-Proof Checklist (Dafny / Verus / Frama-C WP)

Every verified stateful method or loop needs **four** explicit annotations:

1. **`requires` (Precondition):** Heap validity / slice bounds + domain ranges.
2. **`modifies` / `assigns` (Frame):** Exact mutable objects, fields, or memory
   slices touched; everything else is proved unchanged.
3. **`ensures` (Postcondition):** Relates `old(state)` to final state and return
   value.
4. **Loop contract (`invariant` + `decreases` / `loop variant`):**
   - Index range (`0 <= i <= n` — note `<= n`, not `< n`, because `i == n` holds
     on loop exit!).
   - Work completed so far (`forall k :: 0 <= k < i ==> ...`).
   - Preservation of `ValidRep` and framing of untouched state.
   - Non-negative strictly decreasing variant (`n - i`) proving termination.

### Preventing SMT Quantifier Butterfly Effects (Dafny / Verus)

- **Bodyless Dafny `lemma` / `method` trap:** In Dafny, writing `lemma Foo(x: int) ensures P(x)`
  **without a `{ ... }` body** declares an unproved **axiom**, and a bodyless
  `function` with `ensures` asserts its postcondition the same way. Every lemma
  and method outside a `trait` or abstract module must carry a `{ ... }` body
  (`scripts/proof_gate.py` blocks bodyless declarations via `FV004`).
- **Wrap complex recursive/quantified predicates as `opaque`** (`#[verifier::opaque]`
  in Verus, `opaque predicate` in Dafny) and reveal them selectively inside the
  single lemma that proves a property about them. Exposing 10 nested `forall`
  definitions globally causes Z3 E-matching trigger storms where renaming an
  unrelated local variable flips a 1-second proof into a 60-second timeout!
- **Isolate nonlinear integer math (`a * b`, `a / b`, `a % b`):** Prove
  arithmetic identities in small standalone lemmas (`by (nonlinear_arith)` in
  Verus) rather than mixing nonlinear math into 100-line heap/slice proofs.

### Kani & CBMC Bounded-Model-Checking Must-Haves

- **Never disable unwinding checks:**
  - `CBMC`: pass `--unwind K --unwinding-assertions`. CBMC 6 checks unwinding by
    default, but older releases **silently truncate** loops past `K` without the
    flag. Never pass `--no-unwinding-assertions` or `--partial-loops`
    (`scripts/proof_gate.py` blocks them as `FV010` and flags a missing explicit
    flag as `FV014`).
  - `Kani`: unwinding checks are on by default; never pass
    `--no-unwinding-checks`. Set `#[kani::unwind(K)]` at least `1` larger than
    the maximum possible loop trip count so Kani proves the loop never attempts
    a `K`-th back-edge, or use `#[kani::loop_invariant(...)]` (unstable
    `-Z loop-contracts`) for unbounded loops.
- **Guard `kani::assume` with `kani::cover!`:** Every `kani::assume(cond)` narrows
  the input space; pair non-trivial assumptions with `kani::cover!(...)` on key
  execution paths so a contradictory assumption cannot silently prune 100% of
  paths!

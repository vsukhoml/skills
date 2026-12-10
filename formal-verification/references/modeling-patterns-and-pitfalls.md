# Modeling Real Systems, Taming State Explosion & Debugging Failures

Load this reference when translating messy asynchronous, persistent, or
concurrent systems into clean formal abstractions, when a model checker, SMT
solver, or proof script hits a scaling cliff, or when analyzing a counterexample
trace. For spec-authoring anti-echo/client-sufficiency checks, TCB isolation,
and post-green boundary audits, load
[spec-integrity-and-boundary-audits.md](spec-integrity-and-boundary-audits.md).

## Contents

1. [Codebase Intake: Bug Archaeology, What to Hide & Correspondence Maps](#1-codebase-intake-bug-archaeology-what-to-hide--correspondence-maps)
2. [Idiomatic Abstractions for Messy Systems](#2-idiomatic-abstractions-for-messy-systems)
3. [Defeating State-Space Explosion, Solver Timeouts & Proof-Scaling Cliffs](#3-defeating-state-space-explosion-solver-timeouts--proof-scaling-cliffs)
4. [Counterexample Forensics & Proof-Guided Optimization / Simplification](#4-counterexample-forensics--proof-guided-simplification)

---

<a id="1-codebase-intake-bug-archaeology-what-to-hide--correspondence-maps"></a>
## 1. Codebase Intake: Bug Archaeology, What to Hide & Correspondence Maps

When extracting a formal model from an existing repository (`Intake Mode 2` or `3`):

0. **Draft the Specification Body-Last:** Synthesize the initial `Pre`/`Post`
   contract from `>= 2` non-body channels (docstrings/`# Safety` comments,
   tests/callers, RFC/ABI specs) *before* reading the implementation body to
   avoid encoding bugs into the spec (`spec-integrity-and-boundary-audits.md` §1).
1. **Bug Archaeology (Find Where Bugs Cluster Before Modeling):**
   - Scan `git log` (`fix`, `race`, `deadlock`, `corrupt`, `lease`, `stale`,
     `panic`, `retry`) and open bug issues/PRs on core stateful modules.
   - Group historical fixes by **shared mechanism** (e.g., *check-then-act across
     async yield*, *un-fenced retry after timeout*, *partial rollback on error*),
     not by filename — subsystems with 3+ point-fixes in the same mechanism
     almost always harbor deeper multi-step protocol bugs!
2. **Decide What to Hide vs. Model Explicitly:**

   | Code Detail | Default in Spec | Model Explicitly Only When... |
   | :--- | :--- | :--- |
   | Mutexes / locks | **Hide** (protected block = 1 atomic step) | Lock-acquisition order / deadlock or lock-free handoff *is* the target |
   | Wire serialization (JSON/Protobuf) | **Hide** (structured records/enums) | Parser bounds, canonicalization, or round-trip malleability *is* the target |
   | Retry / backoff / jitter loops | **Hide** (nondeterministic resend in `Set[Msg]`) | Retry budget exhaustion or backoff state machine *is* the target |
   | Bounded queues / channels | **Hide** (`Set[Msg]` message soup) | Backpressure, full-queue drop, or deadlock-on-full *is* the target |
   | Concrete data structures (`BTree`, ring) | **Hide** (`Map`, `Set`, `Seq`) | The data structure's internal pointer/index invariant *is* the target |
   | UUIDs / 64-bit IDs / strings | **Hide** (`Nodes = {n1, n2}`, closed enums) | ID arithmetic, ordering, or wrap-around *is* the target |

3. **Maintain an Explicit Correspondence Map (`Model <-> Source`):**
   Record every state variable and action in a compact table so counterexamples
   map back to code lines immediately and future PRs can audit spec drift:

   | Model Element | Production `file:line` | Abstracted / Omitted Detail |
   | :--- | :--- | :--- |
   | `GrantLease(n)` | `src/lease.rs:142-168` | Collapses DB `SERIALIZABLE` tx into 1 step; omits gRPC framing |
   | `ExpireLease` | `src/reaper.rs:55-71` | Wall-clock TTL abstracted as nondeterministic action |

---

<a id="2-idiomatic-abstractions-for-messy-systems"></a>
## 2. Idiomatic Abstractions for Messy Systems

### A. Asynchronous Networks (Get Drop, Reorder & Replay Nearly Free)
- **Default (`Set` of all sent messages):** Model the network as a monotonic set
  `msgs` where `Send(m)` performs `msgs' = msgs \cup {m}` and `Receive(m)` checks
  `m \in msgs` **without** deleting `m`.
  - *Why this works:* One set simultaneously models **packet loss** (simply never
    pick `m`), **out-of-order delivery** (pick any `m1, m2 \in msgs` in any
    order), and **duplicate replay / retry** (pick `m` twice)! If your safety
    invariant holds over a monotonic message set, it holds over every real IP/UDP
    network and TCP reconnect boundary.
  - Only step down to a delete-on-receive multiset or `Seq` queue when proving
    liveness (`SF` delivery) or strictly single-connection in-memory channels —
    and record that assumption explicitly in the contract's assumption list.

### B. Crash-Recovery, `fsync`, and Torn Persistence
- Split every node's state into two disjoint maps/records:
  - **`durable[n]`:** Committed WAL / `fsync`-persisted disk state.
  - **`volatile[n]`:** In-RAM state, caches, local epoch, open connections, and
    unflushed OS page-cache writes (`pendingDiskBuf[n]`).
- Model two explicit environment fault actions:
  - `FlushBuf(n)`: moves `pendingDiskBuf[n]` prefixes into `durable[n]`.
  - `CrashAndRecover(n)`: discards `volatile[n]` and `pendingDiskBuf[n]`, and
    reconstructs node RAM purely from `durable[n]`.
- *What this catches:* Split-brain after reboot (voting twice in the same term
  because `votedFor` wasn't persisted before replying!), acknowledged writes
  lost on power cut, and recovery loops that replay non-idempotent WAL entries.

### C. Leases, Timeouts & Fencing Tokens (Never Trust Wall Clocks for Safety)
- **Rule:** Wall clocks pause (GC stop-the-world, VM live migration, NTP step,
  CPU throttling). A safety invariant that relies on *"Node A's 10-second timer
  expires before Node B's 12-second lease grants"* **will fail in production**.
- **How to model:**
  1. Treat `ExpireTimer` / `Timeout` as an **unconstrained nondeterministic
     action** enabled at any instant for **safety** checking!
  2. Enforce safety purely via **monotonic fencing tokens / epochs** checked at
     the shared storage/resource (`req.epoch >= resource.minEpoch`).
  3. Introduce bounded clock/tick variables *only* if proving quantitative real-time
     or liveness properties where physical timing bounds are genuinely hardware-enforced.

### D. Atomicity Grain: Every `await`, RPC, or Lock Release Splits an Action
- The #1 mistake when extracting a model from `async`/`await`, goroutines, or
  actor code is modeling an entire `async fn transfer(...)` body as **one**
  transition!
- **Rule:** Count the yield/interleaving boundaries:
  - Every `await`, network send/receive, channel operation, lock release/re-acquire,
    or separate SQL transaction is a **distinct program-counter (`pc`) phase**
    and a **separate action** in `Next`.
  - Only operations protected by a single held lock or a single `SERIALIZABLE` /
    atomic CAS step belong inside one atomic transition.

### E. Linearizability, Executable Refinement (`INSTANCE ... WITH`) & Composition
- **Executable refinement in TLC (`ConcreteSpec => AbstractSpec`):** Verify that
  a multi-step concurrent/replicated implementation (or an optimized protocol)
  satisfies a simpler high-level specification directly in TLC:
  ```tla
  ---- MODULE ConcreteKV ----
  ...
  \* Map each abstract variable/constant to an expression over concrete state:
  Abs == INSTANCE AbstractKV WITH store <- ConcreteLinearizedView
  RefinesAbstract == Abs!Spec   \* Check via `PROPERTY RefinesAbstract` in .cfg!
  ====
  ```
  Because `Abs!Spec` (`Abs!Init /\ [][Abs!Next]_absVars`) is **stuttering-invariant**,
  internal implementation steps (WAL append, lock acquire, retry) that leave
  `ConcreteLinearizedView` unchanged satisfy `[Abs!Next]_absVars` automatically,
  while the single **linearization step** must match a legal `Abs!Next` transition!
- **When refinement requires auxiliary `ghost` variables:**
  - *History variable* (appends past inputs/events, never read by real guards):
    needed when the concrete commit depends on causal history no longer kept in
    current RAM.
  - *Prophecy variable* (nondeterministically predicts a future outcome in advance,
    constrained when decided): needed only when the concrete linearization point
    occurs *before* the implementation externally reveals which outcome won.
- **Open-system composition (`M1 /\ M2`):** Closed-world specs list every variable
  in `UNCHANGED vars`; when composing independent modules via conjunction
  (`ClientSpec /\ ServerSpec`), each component constrains only its own private +
  shared interface variables so steps of the peer module are permitted as
  environment transitions.

---

<a id="3-defeating-state-space-explosion-solver-timeouts--proof-scaling-cliffs"></a>
## 3. Defeating State-Space Explosion, Solver Timeouts & Proof-Scaling Cliffs

### Small-Scope Discipline in Model Checkers (`TLC`, `Alloy`, `Loom`)
Combinatorial state spaces grow as $|S_{\text{node}}|^N \times |M|^K$. Keep
exhaustive models small and abstract:

1. **Apply the Small-Scope Hypothesis (and Pair with Fixed-Width Boundary Checks):**
   Start with `2–3` nodes/threads, `1–2` distinct data values (`Values = {v1, v2}`),
   `1–2` keys, and `2–3` epochs. Industrial reports (for example, AWS's use of
   TLA+ on its storage and replication protocols) found subtle protocol bugs in
   configurations this small, provided every action was exercised. **Warning:**
   small-scope protocol BFS (`FUNDED = 4`) **never** catches fixed-width integer
   boundary bugs—notably the `saturating_add` guard-bypass trap
   (`a.saturating_add(b) > limit` evaluates `T::MAX > T::MAX == false` when
   `limit == T::MAX`, bypassing the guard and overflowing `+` in debug or
   silently wrapping in release; use `checked_add` or `b <= limit - a`). Always
   pair small-scope protocol BFS with a `Z3`/`BitVec` check or explicit boundary
   probe over `{0, 1, T::MAX - 1, T::MAX}` against real production code.
2. **Exploit Data Independence:** If the protocol routes/commits payloads without
   inspecting their bytes, replace arbitrary byte arrays or JSON records with a
   2-element abstract constant set `{v1, v2}` (enough to detect lost updates,
   reordering, and stale reads!).
3. **Eliminate Unnecessary Ordering & History:**
   - Prefer sets (`{a, b}` = 1 state) over sequences (`<<a, b>>`, `<<b, a>>` =
     `N!` states) whenever order is irrelevant.
   - Reset or clear dead local variables (`tmp := default`) when a process
     returns to `idle` — leaving stale local values from old requests multiplies
     distinct states without affecting future behavior!
4. **Cap `SYMMETRY` Sets Before the $|S|!$ Wall:** TLC canonicalizes *every*
   generated successor across all permutations in `Permutations(S)` ($|S|!$, or
   $|S_1|! \times |S_2|!$ across multiple sets). `SYMMETRY` shines at `2–4`
   model values (`24` permutations), starts stalling TLC at `5–6` (`120–720`),
   and hangs startup above `7`.
5. **Bounding State Spaces Under Liveness (*"Restrict Perturbations, Leave Recovery Liberal"*):**
   - **Never use `.cfg` `CONSTRAINT` on a liveness run:** TLC evaluates liveness
     only over *infinite* behaviors (relying on terminal stuttering once work
     finishes). A `.cfg` `CONSTRAINT` (e.g., `generation[n] < 3`) **truncates**
     child exploration mid-flight instead of stuttering, starving liveness checks
     or triggering bogus counterexamples!
   - *Fix:* Put finite budgets (`faults < MaxFaults`, `epoch < MaxEpoch`) inside
     the **enabling guards of perturbation/fault/client actions** while leaving
     **recovery, gossip, and drain actions unbounded** — once perturbations hit
     their cap, recovery still runs to completion, converges, and stutters cleanly.
6. **Scale in Two Tiers (and Size Random-Walk Depth Adequately):**
   - **Tier 1 (PR CI, `< 10 s`):** Exhaustive BFS on minimal bounds (`Nodes = 3, MaxEpoch = 3`)
     verified in reference Java `TLC` (confirming exact distinct-state parity if
     `warpspec` is also used).
   - **Tier 2 (Nightly / Pre-release, `1–10 min`):** Push **exhaustive** BFS into
     the `10^8`–`10^9` state regime first with `warpspec check --tlc-ints`
     (Cranelift CPU JIT or CUDA/Metal GPU, auto-spilling compact visited sets),
     then probe still-larger state spaces via `warpspec check --simulate`,
     `TLC -simulate`, `quint run`, `shuttle`, or Python `Hypothesis`
     `run_state_machine_as_test(Machine)` / module-level
     `TestMachine = Machine.TestCase` (a machine class alone is never collected
     by the test runner, so it runs zero steps). Set simulation step depth
     (`stateful_step_count` / `--depth` / `--max-steps`) to **`>= 5–10×`** the
     minimum bug trace length (`>= 50` steps): shallow 15–20-step random walks
     across 4+ guarded actions routinely miss 7-step protocol bugs!

### Diagnosing & Fixing SMT `unknown` / Timeouts (`Z3`, `Dafny`, `Verus`, `Frama-C`)
When an SMT-backed proof hangs or fluctuates wildly on minor edits:

1. **Quantifier instantiation loops (`forall` matching triggers):** Look for
   predicates of the form `forall i :: P(f(i)) ==> Q(f(i + 1))` where each
   instantiation manufactures a new ground term `f(i + 1)` that triggers the
   quantifier again forever! *Fix:* Hide recursive/quantified definitions behind
   `opaque`, bound fuel, and instantiate explicitly in small helper lemmas.
2. **Nonlinear arithmetic (`x * y`, `x / y`, `x % y` with both sides variable):**
   Nonlinear integer arithmetic is undecidable in general, and SAT bit-blasting
   (`bv_decide` / Z3 `BitVec 64`) times out on wide variable `*`/`/`/`%`
   dividers (reserve `BitVec` bit-blasting for bitwise, shift, mask, and add/sub
   goals). *Fix:* Lift wide variable `mul`/`div`/`mod` to `Nat` + `omega`
   (`Lean 4`) or unbounded `Int` with an explicit overflow obligation (`Z3`), or
   factor nonlinear identities into small standalone lemmas
   (`by (nonlinear_arith)` in `Verus`).
3. **Case-split explosion (`> 5` sequential `if`/`match` branches):** Break one
   monolithic 150-line function into smaller verified helpers with crisp
   `requires`/`ensures` contracts so VC size grows additively instead of
   multiplicatively ($2^k$ paths).

### Escaping Interactive & WP Proof-Scaling Cliffs (`Lean 4`, `Dafny`, `Verus`)
When direct symbolic execution, weakest-precondition (`WP`) simplification, or
`simp` hits heartbeat/memory cliffs—especially on low-level loops, MIR, or
vectorized code:

1. **Quantitative anti-thrashing triggers:** Stop adding ad-hoc `simp` rules or
   manual case splits as soon as **either** the proof-to-code ratio crosses
   **`> 15:1` LOC** **or** **`2` focused attempts fail to shrink the remaining
   goal** (and always stay within the `<= 3` retry cap per obstruction class).
2. **Rollback before switching strategy:** Revert failed exploratory proof edits
   cleanly (e.g., on a scratch branch) rather than piling lemmas onto a polluted
   context, then switch **algebraic representation** instead of pushing harder
   on the same tactic path.
3. **Use the `Model + DomainProof` representation shift:**
   - Separate a clean pure mathematical model $M$ from low-level imperative/MIR
     execution: prove `ImplRefinesModel` once via WP/lifting, then prove
     `Spec (M x)` purely mathematically over $M$.
   - For `unsafe`, bit-twiddling, or SIMD fastpaths, prove equivalence or
     refinement against a simple **scalar reference model** rather than
     rewriting production code into slow "verifiable" shapes.
   - Where available, reach for certificate/abstract-interpretation proof
     libraries (e.g., interval/`tnum`/reduced-product PCC) rather than manual
     per-instruction WP stepping.
4. **Never silently edit specs or out-of-scope production code:** If a small
   helper extraction or loop split in production code would make WP cleanly
   separable, **propose** that refactor to the human explicitly—never weaken
   frozen `Specs/` or modify out-of-scope source files unilaterally.

---

<a id="4-counterexample-forensics--proof-guided-simplification"></a>
## 4. Counterexample Forensics & Proof-Guided Optimization / Simplification

When a model checker or solver returns a counterexample $s_0 \to s_1 \to \dots \to s_k$:

1. **Minimize the trace first:** Use BFS (`TLC` default), decrease scope/length
   bounds, or ask `Z3`/`CBMC`/`Kani` for concrete witness values until you have
   the **shortest** failing trace.
2. **Diff consecutive states ($s_{i-1} \to s_i$):** Print only the state variables
   that *changed* at each step and the action name that fired. Pinpoint the exact
   **point of no return** (the step $s_j$ from which *every* continuation
   violates safety — often several steps *before* $s_k$!).
3. **Classify into one of three buckets before editing anything:**
   - **Bucket A — Real design or code bug:** The interleaving/input can happen in
     production.
     - *Action:* Write a deterministic red-to-green seam test (or `loom`/DST
       schedule test) reproducing the exact sequence against production code
       (`RED`), fix both model and code (`GREEN`), and keep the regression test
       permanently.
   - **Bucket B — Missing environment constraint:** The trace relies on
     something genuinely impossible (e.g., an unauthenticated client forging an
     internal coordinator channel).
     - *Action:* Document the new assumption in the contract's assumption list
       **and verify the production boundary actually enforces it** (e.g., mTLS /
       capability check) before adding the constraint to the model!
   - **Bucket C — Non-inductive invariant (in 1-step inductive checks):** $s_0$
     in a `Next`-induction step is an **unreachable garbage state** that happens
     to satisfy $P(s_0)$ (e.g., a commit message exists on the wire even though
     no quorum ever prepared).
     - *Action:* Check whether $s_0$ is reachable from `Init` using `TLC` / BMC.
       If unreachable, strengthen `InductiveInv` to rule out the impossible
       intermediate state while keeping `SafetyProperty` unchanged.

### Proof-Guided Optimization & Simplification
Formal models unlock aggressive performance wins (cutting a commit protocol from
`2` to `1.5` RTTs, relaxing a quorum, adding a lock-free/SIMD fastpath) and safe
removal of redundant defensive locks/checks against states that **cannot occur**.
Validate one change at a time:
1. **Prove refinement or guard implication:** Show either that the optimized /
   simplified protocol refines the baseline (`OptimizedSpec => BaselineSpec` via
   `INSTANCE ... WITH` in TLC, or equivalence via `bv_decide`/`Z3`) or that the
   reaching state invariant implies the defensive guard (`Inv(s) => Guard(s)`,
   making the `else` branch dead) — **always re-checking liveness separately**,
   because safety refinement (`[]P`) never automatically preserves liveness!
2. **Audit boundary assumptions before shipping:**
   - If a check protects an **external trust boundary** (wire input, user API
     params, disk corruption, unverified FFI caller), **keep the runtime check**!
   - If an optimization or deleted branch relies only on proven internal
     invariants across verified callers, ship it (keeping `debug_assert!` where
     cheap) and run the saboteur gate to confirm the remaining protocol still
     catches violations.

# Spec Integrity, Trust Architecture & Post-Green Boundary Audits

Load this reference when authoring specifications from existing code or RFCs,
auditing specs for echo/vacuity/client-sufficiency traps, isolating the Trusted
Computing Base (TCB), or running a pre-ship blind boundary audit after a prover
exits `0`.

## Contents

1. [Body-Last Spec Archaeology & the Discrepancy Rule](#1-body-last-spec-archaeology--the-discrepancy-rule)
2. [Anti-Echo, Client Sufficiency & Clause Coverage](#2-anti-echo-client-sufficiency--clause-coverage)
3. [Context-Isolated Semantic Alignment, Spec Diffs & Repair Ladder](#3-context-isolated-semantic-alignment-spec-diffs--repair-ladder)
4. [Bounded Human-Review Surface, Statement-Origin Separation & External Grounding](#4-bounded-human-review-surface-statement-origin-separation--external-grounding)
5. [Post-Green Blind Boundary Audits, Tainted Receipts & Real-World Seams](#5-post-green-blind-boundary-audits-tainted-receipts--real-world-seams)

---

<a id="1-body-last-spec-archaeology--the-discrepancy-rule"></a>
## 1. Body-Last Spec Archaeology & the Discrepancy Rule

Reading an implementation body *before* drafting its specification creates a
self-confirming loop: bugs, quirks, and missing checks in the implementation get
encoded straight into `Pre`/`Post`, so the prover faithfully certifies the bug.

When authoring a formal specification for existing code (`Intake Modes 2, 3, 5`):

1. **Synthesize from `>= 2` non-body channels first:** Start strictly from the
   public signature plus at least two independent intent channels:
   - Docstrings, `/// # Safety` comments, type invariants, and module/ADR docs.
   - Unit tests, doc tests, property/Miri/sanitizer tests, and real callers /
     downstream clients.
   - Upstream RFCs, wire/ABI/hardware specifications, or reference implementations.
2. **Draft `Pre` and `Post` before opening the body:** Write the initial caller
   preconditions (`requires` / `safety`) and postconditions (`ensures` /
   `property`) solely from those non-body channels.
3. **Inspect the body *last*:** Open the implementation body only afterward to
   verify concrete edge details that non-body docs often omit (exact integer
   width, truncation vs. saturation, concrete error enum variants, or internal
   buffer layout).
4. **Discrepancy Rule (fail closed on contradictions):** If the implementation
   body contradicts `>= 2` non-body channels, **stop and raise an Intent
   Decision** with the human (real code bug vs. stale docs/tests). **Never**
   silently weaken a postcondition or tighten a precondition to match suspicious
   code.

---

<a id="2-anti-echo-client-sufficiency--clause-coverage"></a>
## 2. Anti-Echo, Client Sufficiency & Clause Coverage

A specification can pass `proof_gate.py`, the 3-Example Sanity Test, and a
saboteur mutation while still being either a tautological mirror of the code or
too weak for any real caller to use.

### Reject Tautological Echo Specs & Under-Constrained Invariant-Only Specs
- **Echo smell:** Copying the implementation's `if`/`match` control flow or
  bit-level arithmetic AST branch-for-branch into the formal spec. Proving
  `impl(x) == copy_of_impl(x)` only proves the two copies match—not that either
  is right.
- **Missing-attribution smell:** Writing an invariant-only `Post` that checks
  generic laws (conservation, monotonicity, fencing) while ignoring *which*
  command fired or its arguments (`amount`, `target`). Such a spec is satisfied
  by a buggy kernel that credits `refunded` on `Capture`, ignores `amount`, or
  rejects every command!
- **Fix:** State independent mathematical laws **plus** command-to-outcome
  attribution: conservation (`sum_after = sum_before`), domain bounds,
  monotonicity, exact per-command state deltas (what each accepted command
  commits and when valid commands must be accepted), round-trip invertibility
  (`decode(encode(x)) = some x`), or equivalence to a drastically simpler
  reference model (e.g., scalar spec for SIMD code, pure mathematical map for a
  lock-free table).

### Run the Black-Box Client-Sufficiency Gate (Tier B)
Before freezing a spec (`--freeze`), prove that the spec is strong enough to
support real callers without leaking implementation internals:

1. Pick `1–2` real downstream callers (or caller expectations from the RFC/ADR).
2. Write a **temporary scratch theorem** that imports *only* the public spec
   (`Pre` + `Post`, never the proof module or implementation body) and proves
   the post-state property the caller actually relies on.
3. **Track mechanical clause coverage (never prose-only tallies):** Record a
   tally (`clauses: N, client-exercised: M`) where **every** counted exercised
   clause maps to an actual assertion or theorem line that invokes that
   predicate (never count a clause from a prose comment alone, and note that a
   finite-domain loop checks only bounded sanity—not universal sufficiency over
   all `u32`/`u64` inputs).
   - If the caller theorem cannot be proved from `Pre + Post`, the spec is
     **under-specified**—strengthen `Post` (or refine `Pre`) before freezing.
   - If a clause is unexercised (`M < N`), either document which external caller
     or invariant needs it or prune the dead obligation so human reviewers do
     not waste budget auditing unused clauses.
4. **Dual-polar sanity check:** Alongside concrete valid witnesses (`Pre`
   satisfiable, valid `(in, out)` pair satisfies `Post`, and `Pre` cannot derive
   `False`), mutate key clauses in *both* directions (strengthening a clause
   past what valid inputs satisfy and weakening a clause to admit an invalid
   output) before deleting the temporary scratch theorems and freezing.

---

<a id="3-context-isolated-semantic-alignment-spec-diffs--repair-ladder"></a>
## 3. Context-Isolated Semantic Alignment, Spec Diffs & Repair Ladder

A model or theorem can pass `proof_gate.py`, exhaustive model checking, and
mutation tests while still formalizing the **wrong requirement**. Run this
protocol in a **fresh, read-only critic session** (no authoring conversation, no
proof-repair logs, no proposed verdict) before freezing high-stakes specs and at
final closeout.

### Fresh-Context Review Prompt Pattern (All Provers)

Supply the fresh reviewer with **only**:
1. The raw source artifact (exact RFC/ADR section, paper excerpt, or production
   code + correspondence map) plus any explicitly approved `DEV-XX` deviations.
2. The formal spec/theorem and **every material definition or predicate it
   references** (unfolded/expanded — never just a wrapper signature).

Instruct the reviewer to follow three steps:

1. **Back-translate without inferring from names:** Translate each formal
   definition, invariant, action, and theorem back into plain math/prose
   strictly from its expanded body. Declaration names (`Valid`, `isOptimal`,
   `Safe`, `Fenced`, `Certificate`), docstrings, comments, filenames, and green
   builds are **not** semantic evidence.
2. **Audit against the 6-Point Semantic Checklist:**
   - **Quantifier order & instance scope:** Check `∀ x, ∃ y` vs. `∃ y, ∀ x`,
     fixed instance vs. all valid instances, and universal vs. existential
     claims.
   - **Domains, bounds, arithmetic & strictness:** Check `<` vs. `≤`, `Nat.sub`
     clamping (`3 - 5 = 0`), unbounded `Int` vs. fixed-width `BitVec`,
     zero-denominator behavior, tie-breaking rules, and boundary/edge cases.
   - **Premise & certificate provenance:** Inspect every input struct/record
     (`Certificate`, `Witness`, `Assumptions`, `Bridge`, `Run`) recursively;
     reject any theorem that "proves" a safety, optimality, or runtime property
     merely by projecting it out of an unconstructed caller-supplied record.
     Every extra premise absent from the source must be backed by an explicit
     `DEV-XX` entry or derived from source primitives.
   - **Runner & output linkage:** Reject disconnected conjunctions of the form
     `algo_succeeds ∧ (Valid(x) ↔ ...)` where `x` is supplied independently
     rather than proved equal to the algorithm/transition's actual output.
   - **Capability & probability honesty:** Verify that noncomputable existence
     is not presented as an executable algorithm, execution is not presented as
     a complexity bound, and a nondeterministic support relation is not
     presented as an exact probability law.
   - **Conserved conclusions & scope:** Confirm every source conclusion is
     actually recovered (a broader theorem that specializes cleanly to every
     source-admissible instance is acceptable; a dropped subclaim is a
     `mismatch`).
3. **Emit materiality-gated verdicts:** Classify each item as `matches`,
   `mismatch`, or `uncertain`. Every `mismatch` or `uncertain` **must** cite
   all three of: *(a)* the exact source span, *(b)* the exact formal declaration
   or dependency, and *(c)* the concrete mathematical consequence on a formula,
   quantifier, admissible domain, or conclusion. Omit notation preferences,
   style nits, and out-of-scope prose observations so review stays high-signal.

### Spec/Proof Commit Separation & Classified Spec Diffs
- **Separate commits:** Land `Specs/` and scope/config updates in their own
  reviewable commit **ahead** of `Proofs/` commits so reviewers never have to
  hunt for spec edits buried inside a 1,000-line proof diff.
- **Classify every spec diff** explicitly in the commit message or PR note:
  - `initial` — first spec for a target.
  - `tightening` — stronger `Post` or weaker `Pre` (strictly more assurance).
  - `weakening` — weaker `Post` or stronger `Pre` (**requires** Blind-Critic
    validation, explicit human authorization, `DEC-NNNN`/`DEV-XX` logging, and
    re-running §2 client-sufficiency and sanity checks).
  - `refactor` — provably equivalent restatement (must preserve every caller
    implication).

### Missing-Premise Repair Ladder (When a Source Claim Truly Fails)

When a concrete counterexample proves the original informal claim is false or
underspecified, choose the **lowest-layer honest repair** before asking the
human to amend a frozen spec (`SKILL.md` §4.1):

| Priority | Repair Shape | Example |
| :--- | :--- | :--- |
| **1. Universal dichotomy (preferred)** | Keep original assumptions and prove *"intended conclusion holds, OR competitor violates a domain-primitive property"* | *"Every valid split satisfies conservation, OR two distinct accounts share a conflicting key"* |
| **2. Model-primitive condition + proved bridge** | Add the weakest natural condition expressible in domain primitives, then prove a separate lemma constructing the proof witness | Add `NonEmptyQuorum` / `StrictOrdering` on primitives and derive the witness internally |
| **3. Proof-level witness conditional (last resort)** | Expose the auxiliary witness (cover, certificate, coupling) explicitly and label it as a **proof-level conditional** (`DEV-XX`), never disguised as a primitive model assumption | Document the stronger natural primitive conditions known to imply it, and never claim equivalence unless both directions are proved |

---

<a id="4-bounded-human-review-surface-statement-origin-separation--external-grounding"></a>
## 4. Bounded Human-Review Surface, Statement-Origin Separation & External Grounding

When AI agents author both implementations and proofs, verification scales only
if humans can audit a **small, fixed trust surface** and treat proof bodies as
completely untrusted.

### Bounded Human-Review Guarantee
Structure every high-assurance verification repository so humans (and blind
review agents) need to audit **only two bounded surfaces**:
1. **Stated Specifications (`Specs/`):** Pure declarative contracts defining
   *what* must hold.
2. **The TCB & Assumption Audit Log:** Compiler/prover configuration, FFI/OS
   assumptions, `DEV-XX` deviations, waivers, and receipt taint flags.

Everything else—proof scripts, tactics, WP/separation-logic automation libraries,
and auxiliary lemmas—belongs in an untrusted `Proofs/` / `theory/` layer whose
soundness is enforced mechanically by the checker kernel.

### Statement-Origin Separation & Spec-Import Isolation
- **Statement-origin separation:** Every symbol appearing in a top-level theorem
  statement must originate strictly from the minimal language foundation, the
  captured target model/code, or human-reviewed `Specs/` modules—**never** from
  `Proofs/`, automation libraries, or custom metaprogramming layers.
- **Minimal, targeted spec imports:** Never let `Specs/` import `Proofs/` or
  monolithic umbrella libraries (e.g., Lean's monolithic `import Init` pulls in
  massive surface area and ~3× RSS compared to targeted `Init.Data.BitVec.Basic`
  imports).
- **Default-deny preflights over denylists (high-assurance specs):** Regex
  denylists (`proof_gate.py`) catch known bypasses (`sorry`, `axiom`, `extern`,
  `implemented_by`, `csimp`, `initialize`, `builtin_initialize`, `partial`,
  `opaque`, metaprograms), but for security-critical `Specs/` modules, prefer a
  **default-deny syntactic allowlist** restricting spec files to purely
  declarative syntax before elaboration, plus elaborator containment (sandboxed
  CI builds so untrusted proof metaprograms cannot mutate the environment or
  read secrets).

### External Grounding Against Self-Confirming Loops
Never trust internal self-consistency alone when the same author or agent wrote
both the semantic model and the proofs:
- **Ground semantics externally:** Anchor custom operational/domain semantics
  against external reference specs, compilers, or interpreters (for example,
  checking Rust MIR semantics against `rustc`, `Miri`, `lean-miri`, or
  `minirust`, or differentially fuzzing a Lean/Dafny oracle against the real
  production binary).
- **Maintain negative/adversarial boundary tests:** Keep committed negative test
  cases (deliberately broken specs, disabled guards, injected `sorry`/`axiom`/
  unsound flags, tampered frozen files) that assert exact **fail-closed** exit
  codes in CI—verifying that every guardrail still trips when violated.

---

<a id="5-post-green-blind-boundary-audits-tainted-receipts--real-world-seams"></a>
## 5. Post-Green Blind Boundary Audits, Tainted Receipts & Real-World Seams

Even systems with machine-checked C and binary proofs suffer crashes and
isolation bypasses when reality diverges from the formal model's boundary.
`seL4`'s release notes are a good case study: most advisories hit unverified
configurations, and some hit verified ones through assumptions outside the
proofs (for example, cache maintenance on unmapped frames in 16.0.0; see
<https://docs.sel4.systems/releases/sel4/16.0.0> and the
[verified-configurations](https://docs.sel4.systems/projects/sel4/verified-configurations.html)
page for what the proofs exclude).

### When to Trigger a Post-Green Blind Boundary Audit
Run a dedicated, **read-only blind boundary audit** (isolated reviewer context
inspecting code, build config, and receipt without mutating state) *after* the
prover exits `0` and *before* merging or shipping whenever **any** of these
triggers fire:

| Trigger Condition | What the Blind Auditor Checks |
| :--- | :--- |
| **`unsafe`, `extern`/FFI, raw pointers, slices, or inline `asm!`** | ABI invariants, pointer provenance/aliasing, flag scrubbing, and every value crossing the verified/unverified barrier |
| **Non-default build / compiler flags** (`#ifdef`, panic strategy, overflow checks, target triple, LTO/fastpath/SMP) | Exact parity between the verified configuration and the shipped binary's build profile |
| **Tainted receipt, active waivers, excluded items, or assumed stubs** | Whether each taint reason (`taint_reasons`, `fv-gate: allow`, `external_body`, `DEV-XX`) is explicitly approved and guarded by defense-in-depth |
| **Dynamic-oracle disagreement or surprising green proof** | Any divergence between the prover and `Miri`/sanitizers/reference interpreters, or complex `unsafe` code passing suspiciously easily |

### Fail-Closed Tainted Receipts
For Tier B CI pipelines, emit a structured, machine-readable receipt (rather
than prose alone) binding:
- Exact source commit/file hashes and build/target flags (`#ifdef`, profile,
  target triple, overflow/panic semantics).
- Exact specification hashes (e.g., `.fv-frozen.json`) and prover/kernel replay
  outcomes (including independent kernel replays where supported).
- Explicit **`tainted: bool`** and **`taint_reasons: [...]`** fields—recording
  both **static gate shortcuts** (`proof_gate.py --json` automatically emits
  `tainted`/`taint_reasons` for active waivers and non-strict runs with ignored
  `CHECK` findings; pass `--fail-on-taint` in automated CI/`dev-loop` gates to
  exit `1` on any static taint) **and external taint sources** that static lint
  cannot see (unverified `unsafe`/FFI outside the model, bounded-only fallback,
  hand-transcribed model-to-code gap, unsandboxed elaboration, non-default
  compiler flags, or assumed stubs). Any shortcut must visibly taint the receipt
  rather than hiding in build logs.

Minimal Tier B `receipt.json` shape (placed beside `.fv-frozen.json`, e.g.,
`docs/specs/<cap>/models/receipt.json` in `dev-loop`; omit on small Tier A
checks):

```json
{
  "tier": "B",
  "commit": "<git-sha>",
  "prover": "warpspec+tlc | lean4 | z3 | python-bfs-fallback",
  "bounds": {"nodes": 3, "max_epoch": 3},
  "build_flags": {"profile": "release", "overflow_checks": false},
  "frozen_snapshot": ".fv-frozen.json",
  "tainted": true,
  "taint_reasons": ["bounded_fallback:python-bfs", "unmodeled_unsafe:parse_wire_cmd"],
  "correspondence_map": [{"model": "AcceptWrite", "source": "src/lease.rs:142-168"}],
  "deviations": ["DEV-01"]
}
```

### The 6-Point Real-World Seam Checklist (`seL4` Lessons)
Run this checklist during every Tier B closeout and post-green boundary audit:

1. **Inventory omitted state (deny/trap by default):**
   - *Failure pattern:* An information-flow or isolation proof models architectural
     general-purpose registers and page tables, but omits debug registers, PMU
     counters, FPU/vector control bits (`CPACR`, `FPEXC`), interrupt-controller
     group registers (`GICv3`), or implementation-defined registers — letting an
     unprivileged guest crash the host or interfere with sibling threads while
     every theorem over modeled state still holds.
   - *Check:* List every hardware register, OS handle, thread-local variable,
     shared cache, or SQL session setting reachable from untrusted code that is
     **absent** from $\Sigma$, and verify the boundary traps, scrubs, or resets
     it unconditionally.
2. **Audit entry/exit assembly, FFI shims, and compiler ABI assumptions:**
   - *Failure pattern:* User code enters verified C code with x86 `RFLAGS.NT`
     (Nested Task) or `RFLAGS.DF` (Direction Flag) set — violating both the C
     compiler's implicit ABI assumption (`DF = 0` on function entry) and `IRET`
     semantics (triple fault!) — or an assembler pseudo-mnemonic (`spsr` vs.
     `spsr_fsxc`) restores only half a status word.
   - *Check:* Inspect every line of entry/exit assembly, `unsafe` FFI wrapper,
     and wire deserializer by hand and with fuzzers; explicitly scrub flags,
     canonicalize addresses/lengths, and establish ABI invariants *before*
     entering verified functions.
3. **Verify `Init(s_0)` in startup/boot/migration code — never assume the loader did it:**
   - *Failure pattern:* Proofs start after boot (`Init` assumed), while boot code
     leaves hypervisor trap registers (`CPTR_EL2`, `HCPTR`) at whatever value the
     bootloader chose, initializes only controller `0` of `N`, or hands partial
     kernel-device MMIO pages to user space.
   - *Check:* Programmatically write every assumed initial value during startup
     and assert `ValidRep(s_0)` at runtime before enabling untrusted execution.
4. **Stress-test idealized platform axioms on teardown and reuse paths:**
   - *Failure pattern:* Abstract models treat `uint64_t` addresses as unconstrained
     64-bit numbers (missing x86-64 non-canonical address faults in `WRMSR`/`SYSRET`),
     abstract away split I-caches (`fence.i` missing on frame reallocation),
     truncate 16-bit ASIDs to `uint8_t` or flush the current VMID instead of the
     target VMID during TLB shootdowns, leave hardware virtual timers ticking
     after deleting a VCPU (IRQ livelock!), or allow `Execute` without `Read` on
     CPUs where execution discloses page contents.
   - *Check:* Every `unmap`, `delete`, `revoke`, `reset`, and `context_switch`
     operation must explicitly flush/stop **all** cached hardware/engine projections
     (TLB by target ASID/VMID, I-cache, IOMMU/DMA IOTLB, pending timers/IRQs) and
     validate hardware-specific domain constraints (canonical addresses, alignment,
     physical window bounds).
5. **Lock CI to the exact `#ifdef`, fastpath, SMP, and property matrix:**
   - *Failure pattern:* `X64` is verified with `fastpath=OFF`, `SMP=OFF`,
     `VT-x=OFF`, and proves C functional correctness without confidentiality —
     yet users deploy `X64` with `fastpath=ON` or `SMP=ON` (hitting unverified
     ASID-revocation bypasses and SMP TLS races) assuming "verified kernel"
     covers every CMake flag.
   - *Check:* Maintain an explicit table mapping **each build configuration** to
     the exact theorems proved on that build; require full sanitizer, fuzzing,
     and concurrency testing on every unverified `#ifdef`, fastpath, and
     multi-core path.
6. **Audit side channels, DoS teardown, and metastable load collapse:**
   - *Failure pattern:* Functional and safety proofs ignore microarchitectural
     timing/cache/PMU leaks, IRQ livelocks from unstopped timers, resource
     exhaustion, and retry-induced saturation collapse.
   - *Check:* Pair proofs with constant-time binary checks (`ctgrind`/`dudect`)
     for secrets, explicit resource/timer teardown checks, and open-loop
     queueing/load simulations.

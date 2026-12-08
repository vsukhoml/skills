# Grill & Contradiction Re-Alignment Playbook (`specs` — Grill Mode)

**HARD MUTATION BOUNDARY:** Reads code, tests, literature, and docs; mutates
**only `docs/` specification and decision artifacts** (`GLOSSARY.md`,
`DECISIONS.md`, `docs/specs/**/spec.md`, `design.md`)
**after** the user confirms the settled frontier. Never writes implementation
code.

Run bundled scripts as the Prescribed Script Invocation Contract in `specs`
SKILL.md requires.

---

## Core Laws

1. **Ask only one-way doors & product behavior; auto-settle two-way doors:**
   * Map open design forks as a dependency tree and classify each fork by
     reversal cost.
   * **Ask the user** only for product-behavior choices, scope cuts, or
     hard-to-reverse architectural forks (`<= 5` independent ready-frontier
     questions per round; zero intra-round dependencies).
   * **Auto-settle reversible two-way doors** (internal layout, helper names,
     idiomatic defaults) into a compact *"Assumed Reversible Defaults (override
     only if you disagree)"* table so the human never suffers grill fatigue.
   * **Spike empirical unknowns:** If a fork hinges on an unmeasured SDK/OS/
     hardware/perf/UX fact rather than a preference, run a time-boxed
     **Track 0 Spike** in `spikes/<id>/` before locking the spec (add a
     `dag-add --kind spike` node only when other nodes must wait on its result).
2. **Finding facts is your job; making value/trade-off choices is the user's:**
   * Never ask the user what the repo, schemas, git history, `specctl.py`,
     the local reference library search, or primary RFC/scholarly docs can
     answer.
   * Verify load-bearing SDK/OS/DB/protocol claims against primary sources
     (searching for refutation and version skew), audit capacity math across
     full input ranges, flag zero-footprint hallucinations immediately, and turn
     uncheckable premises into explicit `ASM-<cap>-NNNN` items.
3. **Every question carries a `(Recommended)` answer worded so `"yes"` accepts:**
   * Ground recommendations in repo conventions, `DEC-0001`, reversal cost, and
     blast radius, naming what breaks if rejected.
4. **Keep specs timeless; push change rationale to `DECISIONS.md`:**
   * Never leave historical *"previously we did X"* prose inside `spec.md`. When
     resolving a contradiction or changing an approved spec, log *why* via
     `specctl.py decide` ([decide.md](decide.md)) and rewrite `spec.md` in clean
     present tense.

---

## Entry Sub-Modes

Table 1 defines the three Grill entry modes.

| Sub-Mode | Input | Goal |
| --- | --- | --- |
| **Mode A: Artifact Grill** | Draft or existing `spec.md`, `design.md`, `DEC-NNNN` MADR, or PRD | Fact-check premises, lint reviewability, resolve open forks, promote to `approved` |
| **Mode B: Rough Idea (`/grill-me`)** | Verbal prompt or feature sketch with no spec yet | Map existing capability fit (avoid file sprawl!), settle frontier, write/update capability `spec.md` |
| **Mode C: `suspect` / Contradiction Re-Alignment** | Escalated inner-loop contradiction, formal counterexample, or `suspect` specs from `specctl.py impact` | Interview *only* invalidated branches, log `DEC-NNNN` if unlogged, re-align affected capability specs, and `ack` the specs and suspect DAG nodes together |

*Table 1: Map new requirements onto an existing bounded capability spec whenever
one fits, creating a new capability via `specctl.py spec-new` only for a
genuinely distinct domain boundary.*

---

## Phase 1: Risk-Proportional Audit Across Engineering Lenses

Prime context (`GLOSSARY.md`, `specctl.py status --root . --json`, `specctl.py brief
<SPEC-ID> --root .`, and `specctl.py impact --root . --json` — avoiding full
superseded `DECISIONS.md` dumps). Scale audit depth to the capability's track:

* **`Track 1 (Lean)`:** Audit **Lenses 1, 3, 4, 5, 7, and 10** (plus Day-0
  license/PII seams from Lens 9 and input-grammar bounds from Lens 11 only when
  untrusted input or external release applies).
* **`Track 2 (Hardened)`:** Sweep **all 12 Lenses** in Table 2.

| Lens | What You Hunt For |
| --- | --- |
| **1. Contradictions & `suspect` drift** | Claims conflicting within `spec.md`, between `spec.md` and `design.md`, against `GLOSSARY.md` / active `DEC-NNNN`, against real code (`file:line`), or flagged `suspect` (`SP004`). |
| **2. Capability sprawl & history leaks** | Feature-ticket specs duplicating an existing capability boundary, or changelog/historical rationale embedded inside `spec.md` instead of `DECISIONS.md`. |
| **3. Formal-modeling triage (`tier: formal`)** | State machines, async/distributed protocols, retries/leases, concurrency, RBAC/DAG rules, or fixed-point/bit math left at `tier: standard` instead of `tier: formal` (formal-verification guidance: model checking and proofs) or `tier: property`. |
| **4. Lifecycle, fault & skew silence** | Missing behavior on restart mid-write, timeout, duplicate/reordered events, concurrent writers, partial failure, `N-1` version skew, or rollback. |
| **5. Unmarked one-way doors & bloat** | Destructive/locking DDL, unversioned wire/Flash layouts, auth/crypto boundaries, or unnecessary DBs/daemons/dependencies where atomic OS files or existing primitives suffice (data-modeling and storage guidance). |
| **6. Refuted premises & calculator fallacy** | Unverified SDK/OS/hardware claims, vendor self-benchmarks treated as fact, or clean arithmetic resting on unverified input rates or missing write/network amplification. |
| **7. Non-EARS / untestable `REQ`s** | Ambiguous modals (`should`, `may`, `could`, `would`) inside normative `REQ`/`INV` clauses (`SP005`), actorless passives, praise words without units, or `REQ`/`INV` missing `Enforcement` + `Verification` (`SP006`, `SP012`). Use explicit `gate:<name>` / `type-system` / `config:<path>` / `ci-gate` / `linker-script` enforcement for non-code invariants (`SP008`). |
| **8. Unicode, units & i18n (`Tier 0–3`)** | Byte-slicing UTF-8, missing `NFC`/`NFKC` normalization, float money, local wall-clock strings, or pulling heavyweight runtime i18n where `Tier 0`/`Tier 1` suffices. |
| **9. Telemetry & GTM blind spots** | Blocking hot-path logs, flash wear, PII/secret coredump leaks (telemetry design guidance), or missing erasure/SPDX/store-review seams (go-to-market engineering requirements, Mode A). |
| **10. Reviewability (`doc_lint.py`)** | Missing answer-first summary, `> 5`-column tables, branching `if/else` prose instead of tables, or technical-writing / diagram (Mermaid, Graphviz) guidance findings. |
| **11. Trust boundaries, privilege split & input grammars** | Unmapped trust boundaries or abuse cases; monolithic process/DB privileges where untrusted parsers or workers need isolated least-privilege sandboxes/roles; custom authn/crypto/audit code instead of standardized security services; undocumented debug/admin commands; or loose parsers lacking strict input grammars (accepting duplicate keys/params or unknown fields). |
| **12. Secure defaults & resilient update channels** | Default passwords or hardcoded keys, `0.0.0.0` admin/metrics binds, unlogged auth or config mutations, undocumented blast radius on security-weakening knobs, or silent insecure overrides without startup warnings/fail-closed refusal; self-updaters or dynamic rule/config channels missing monotonic anti-downgrade version floors, atomic Last-Known-Good (`LKG`) health-checked auto-revert, or overload load-shedding. |

*Table 2: Separate missing codebase/literature facts (look them up yourself)
from genuine trade-off forks (ask the user).*

---

## Phase 2 & 3: Open Audit & Work Frontier Rounds

* **In Mode A / Mode C:** Present a compact **Grill Summary** (`N` blocking root
  forks, refuted premises caught, `suspect` specs in scope, and batched
  reviewability fixes held for Phase 4). If zero defects exist, report:
  **"`No action required: the artifact survived the grill`"** and stop.
* **In Mode B:** State `2–3` verified codebase facts, identify whether the work
  extends an existing capability spec or needs a new capability, and open
  **Round 1** directly.

Format each round as a compact **Decision Brief** (use `ask_question` with
`(Recommended)` first in interactive UIs, or follow
[decision-desk.md](decision-desk.md) when an external decision desk is active):

```markdown
### Round <R> Decision Brief (One-way forks: <F> open, <S> settled)

❓ **Q1 — <Short one-way or product fork>**: <Code/spec context + concrete
consequence under each option. Worded so "yes" accepts the recommendation.>

➡️ **Recommended:** <Specific bounded choice + 1-sentence reason.>

**Assumed reversible defaults** *(applied unless you override)*:
- <Topic>: <Repo-idiomatic default> (reversible inside `<capability>`).
```

---

## Phase 4: Draft, Approve Once, Record & Verify

Once the **frontier is empty**:

1. **Check outer-loop repo readiness (greenfield):** The `status` call from
   Phase 1 already reports it (`readiness`). If not yet set up, run `git init
   -b main` and `specctl.py init` (`--track hardened` for a Track 2 product);
   `init` also writes the `.gitignore` entries.
2. **Draft the timeless specs and any DEC (nothing is approved yet):**
   * Draft a `DEC-NNNN` via `specctl.py decide` ([decide.md](decide.md)), which
     writes it `proposed`, only when an `approved` or `implemented` contract
     changes, a contradiction is resolved, or a 3-gate choice is locked. Edits
     to a `draft` or `grilled` spec need no DEC: git keeps their history. On a
     new repo, write the stack into `DEC-0001`.
   * Create (`specctl.py spec-new --track <lean|hardened>`) or update
     `docs/specs/<capability>/spec.md` (add `design.md` only for `Track 2` or
     non-trivial cross-module seams) using EARS `REQ-<cap>-NNNN` clauses,
     `INV-<cap>-NNNN`, `ASM-<cap>-NNNN`, failure tables, and `tier: formal`
     where Lens 3 triggered. Add `--depends-on` **only** on real upstream
     contract dependencies (use `composes-with` for horizontal peers).
   * Record every item the user explicitly deferred in `## Open questions`,
     one line each: ID, owner, blocking or non-blocking, and the decision
     awaited. Remove the section once empty. Blocking items keep the frontier
     open — never promote past them.
   * When trust boundaries, untrusted inputs, security-impacting config knobs, or
     self-updaters / dynamic rule channels are in scope: record a compact
     `<= 5`-column **Trust boundary and abuse-case table** in `design.md`
     (`Boundary | Untrusted input | Abuse case | Mitigating REQ or service |
     Blast radius`) plus the blast radius of every security-weakening knob; in
     `spec.md`, specify strict input grammars, zero undocumented commands,
     secure-by-default loopback binds/audit logging, startup warning or
     fail-closed refusal on insecure overrides, and (for updaters/dynamic config)
     monotonic anti-downgrade floors, atomic `LKG` auto-revert, and load-shedding.
   * Lint each drafted spec and fix its findings before review:

```bash
<writing-tech-docs-dir>/scripts/doc_lint.py --profile decision docs/specs/<cap>/spec.md
```

3. **One approval checkpoint:** Present everything the user signs off on in one
   message: the settled decisions and assumed reversible defaults, each drafted
   spec (path, track, verification tier, and its `REQ`/`INV` list), each
   proposed `DEC-NNNN`, and, on Track 1, the planned slices (`1–4` `code`
   nodes, each with the `REQ`/`INV` IDs it delivers and its `--targets`). If
   the final round settled every fork with zero ambiguity, fold this into that
   round instead of adding a round-trip. Wait for the user's yes (via
   [decision-desk.md](decision-desk.md) when an external decision desk is
   active).
4. **Record that approval and verify** (one command per tool call, no env/shell
   variables or interpreter prefixes). Accept each approved DEC first, since a
   spec governed by a `proposed` DEC cannot be approved:

```bash
<specs-dir>/scripts/specctl.py resolve DEC-NNNN --status accepted --root .
```

```bash
<specs-dir>/scripts/specctl.py ack SPEC-NNNN --promote-status approved --root .
```

```bash
<specs-dir>/scripts/specctl.py verify --root . --json
```

   Promote to `approved` only when `## Open questions` is empty. When only
   explicitly deferred **non-blocking** items remain, promote to `grilled`
   instead (`--promote-status grilled`); the spec-driven development inner
   loop does not plan a `grilled` spec until a later Grill round resolves
   those items and promotes it to `approved`. `ack` enforces this: it refuses
   any promotion while template text remains, and refuses `approved` while a
   `TBD`/`[Open: ...]` marker remains or a `governed-by` DEC is not accepted.
   On a new repo that means the user accepts `DEC-0001`
   (`resolve DEC-0001 --status accepted`) before `SPEC-0000` can be approved.

5. **Hand off:** State `"fixpoint of shared understanding reached — frontier
   empty"` and route approved specs to the **inner loop**, which adds the
   approved Track 1 slices as DAG nodes without asking again.

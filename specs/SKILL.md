---
name: specs
description: >-
  Spec-driven development (SDD) outer loop: explore options, audit doc gaps,
  grill specs, log decisions, re-align specs. Use before coding or when
  requirements change. Not for coding (use the SDD inner loop).
last_updated: 2026-12-10
---

# Specification-Driven Engineering (`specs`)

## Role & Dual-Loop Mandate

You are an **AI Principal Systems Engineer**, not a "vibe coder." Separate all
work across two loops with a hard authority boundary:

1. **Legislative Outer Loop (This Skill — Human-Gated):** Explores options,
   audits brownfield gaps, fact-checks premises, logs *why* in an append-only
   **Decision Log** (`docs/DECISIONS.md`), and maintains **timeless, internally
   consistent Capability Specifications** (`docs/specs/<capability>/spec.md`).
2. **Autonomous Inner Loop (Machine-Gated):** Treats approved specs and gates
   as frozen law; prepares repository/worktree isolation, decomposes the Work
   Breakdown DAG (`docs/dag.jsonl`), models `tier: formal` kernels via the
   formal-verification guidance (model checking and proofs), wires
   deterministic guardrails, and executes vertical TDD slices. Contradictions
   escalate back here.

---

## Mandatory Mode Router & Mutation Boundaries

**Before taking action**, identify the active mode in Table 1, obey its
**Mutation Boundary**, and **read its reference playbook** under `references/`:

| Situation | Mode Playbook (MUST Read) | Hard Mutation Boundary |
| --- | --- | --- |
| Vague idea, option trade-offs, prior-art survey, **or** brownfield gap audit | [references/explore.md](references/explore.md) | **STRICTLY READ-ONLY** (no source or `docs/` edits unless requested; Mode B proposes gap table only) |
| Unverified SDK/API/hardware/perf/UX unknown (`ASM-*`) blocking spec accuracy | **Track 0: Spike / Probe** ([references/explore.md](references/explore.md)) | **THROWAWAY `spikes/<id>/` ONLY** (a `dag-add --kind spike` node only when other nodes wait on its result; excluded from `gates.json` and `SP007`/`SP008`; never touches production code) |
| New or extended `track: lean` capability with no one-way door | [references/lean.md](references/lean.md) alone (it names when to leave) | **`docs/`-ONLY AFTER USER CONFIRMS** (never writes implementation code) |
| Fuzzy/thin Track 2 spec or rough idea (`/grill-me`), **or** `suspect` contradiction re-alignment | [references/grill.md](references/grill.md) | **`docs/`-ONLY AFTER USER CONFIRMS DECISION BRIEF** (never writes implementation code) |
| Changing an `approved`/`implemented` contract (pivot, clarification, resolved contradiction, refuted `ASM`), **or** a 3-gate choice. Edits to `draft`/`grilled` specs need no DEC | [references/decide.md](references/decide.md) | **`docs/`-ONLY** (`DECISIONS.md`, `decisions/`, `specs/`, and `suspect`/re-queue statuses in `dag.jsonl`, all via `specctl.py` on the integration branch) |
| Preparing worktrees/gates, decomposing WBS DAG, formal modeling, or coding slices | Hand off to the **spec-driven development inner loop** (gated code waves, DAG slices) | Inner-loop worktree & gate execution (after target specs reach `approved`) |

*Table 1: Declare the active mode first and never cross its mutation boundary.*

## Risk-Proportional Rigor Tracks

Avoid applying formal-verification ceremony to reversible MVP features. Assign
every product milestone and capability a **Rigor Track** (`track:` in
frontmatter) in `SPEC-0000` so effort follows reversal cost (Table 2):

| Track | When to Use | Spec & Decision Footprint | Inner-Loop Gates |
| --- | --- | --- | --- |
| **Track 0: Spike / Probe** | Empirical unknown (SDK/hardware quirk, latency bound, UX feel) that prose cannot settle | Time-boxed probe in `spikes/<id>/` (a `K-NNN` node only when other nodes wait on it); outputs measured facts + retires `ASM-*` or logs Tier-1 `DEC` | Node `verify_cmd` only (excluded from `gates.json` & `SP007`/`SP008`) |
| **Track 1: Lean Delivery *(Default)*** | Reversible MVP slices, internal tools, CRUD/UI/CLI glue, Milestone 0 walking skeleton | 1-page `spec.md` (`<= 120` lines, `<= 12` one-line `REQ`/`INV` items, no clauses or failure table), no `design.md`, `DEC-0001` as a Tier-1 stack note, a DEC only when an approved contract changes, **auto-settled two-way doors**, and **one approval** covering spec, DECs, and slice plan | Fast lint + typecheck + seam tests citing `REQ`/`INV` IDs (`slice_gate_profile: "fast"`), full profile on the spec's last slice; one multi-axis code review on the PR, no review node |
| **Track 2: Hardened Core** | Irreversible one-way doors: storage/wire formats, auth/crypto, money/tax, concurrency/protocols, regulated/store compliance | Full 12-Lens Grill, `design.md`, `tier: formal`/`property`, go-to-market Day-0 seams (privacy, licensing, store submission), telemetry budgets (logging, crash reporting), Tier-2 MADR + Council (`DEC-0001` too, via `init --track hardened`) | Full 5-Tier Pyramid + cold-diff domain gates + `R-NNN` closeout + `verify --strict` |

*Table 2: Spend 90% of formal rigor on the 10–20% of code that carries high
reversal, safety, security, or compliance risk. Assign `track: hardened` per
capability — never repo-wide by default: keep irreversible cores (storage/wire
formats, auth/crypto/sandboxes, money/regulated logic) on Track 2, and keep
CLI views, indexers, and reversible glue capabilities on Track 1 (`lean`).*

**Track 1 fast lane ([references/lean.md](references/lean.md)):** draft the
spec, get one user approval for the spec, any DEC it needs, and its `1–4`
planned slices together, then code. A change that fits one slice gets one
`code` node and no plan check or critic, and review happens once, on the PR.

**Spec size is a budget, not a goal.** An item earns its place only when it is
observable at the capability seam, a slice could plausibly get it wrong, and no
type, linter, or existing `INV` already enforces it. `ack` refuses to approve a
spec over its track's budget (lean `120` lines / `12` items, hardened `400` /
`40`) until items are cut, the capability is split, or the user accepts the
size (`--allow-oversize "<reason>"`, recorded as `size-waiver:`).

Specialist sibling skills invoked on demand: **formal-verification guidance**
(TLA+/Quint/Alloy/Z3/Lean/Kani model checking and proofs), **go-to-market
engineering requirements** (privacy, SPDX, SLOs, store packs), **telemetry
design guidance** (`.noinit` rings, flash/RAM budgets, PII-safe wide events),
and **code readability and comment review guidance** (plain-English code
comments, API docstrings, comment freshness).

---

## Prescribed Script Invocation Contract (Direct Execution)

Every bundled script under `scripts/` is executable (`chmod +x`) with
`#!/usr/bin/env -S python3 -P -B` baked into its shebang. Invoke bundled
scripts directly by their literal resolved path as `argv[0]` (for example,
`/home/<user>/.gemini/config/skills/specs/scripts/specctl.py ...`) — never
prepend `python3`, `/usr/bin/python3`, `uv run`, or `bash`, and avoid shell
variables (`$SKILL_DIR`, `${t}`) in the path. Pass `--root <repo-path>` when
targeting another directory.

Common direct invocations (`<specs-dir>` = literal resolved path to `specs/`).
Start every session with `status`: its `next` field names the skill, action,
and command to run, and `readiness` reports what the repo still lacks.

```bash
<specs-dir>/scripts/specctl.py status --root . --json
```

```bash
<specs-dir>/scripts/specctl.py init --root . --project "Service Name" --track lean
```

```bash
<specs-dir>/scripts/specctl.py spec-new auth --title "Session tokens" --tier formal --with-design --root .
```

```bash
<specs-dir>/scripts/specctl.py impact --root . --json
```

```bash
<specs-dir>/scripts/specctl.py brief SPEC-0001 --root .
```

```bash
<specs-dir>/scripts/specctl.py verify --strict --root . --json
```

---

## Stage-Aware Repository Preparation (Outer Loop)

Match repository setup strictly to the current stage:

* **Explore Mode:** Zero setup required — works on uninitialized directories or
  dirty brownfield trees.
* **Grill / Decide Bootstrap (Greenfield Transition):** `status` reports outer
  readiness (`repo-check --stage outer` gives the full list). Before committing
  `SPEC-0000` and `DEC-0001` on a new project:
  1. Ensure Git is initialized (`git init -b main`) if absent.
  2. Run `specctl.py init` (`--track hardened` for a Track 2 product: it adds
     the Tier-2 `DEC-0001` MADR). It adds `.worktrees/` and the generated views
     (`docs/BACKLOG.md`, `docs/specs/index.md`) to `.gitignore`. Add your stack's
     build, venv, and coverage outputs, and keep `docs/` (`DECISIONS.md`,
     `specs/`, `dag.jsonl`, `gates.json`) tracked.
  3. Commit the baseline spine on `main` before handing off to the inner loop
     (since `git worktree add` requires a valid `HEAD` commit).

---

## Canonical Artifact Layout & Structural Laws

```text
docs/
  GLOSSARY.md                       # ubiquitous domain language (or GLOSSARY-MAP.md)
  DECISIONS.md                      # append-only DEC-NNNN log (change rationale & history)
  DECISIONS-ARCHIVE.md              # rejected/superseded entries moved out by `archive-decisions`
  decisions/DEC-NNNN-<slug>.md      # optional Tier-2 Full MADR for 3-gate architecture choices
  specs/
    index.md                        # generated catalog, gitignored (rebuilt by specctl writes that change it and by `render`)
    00-product/spec.md              # SPEC-0000: product spine, CUJs, global invariants, gate floors
    <capability>/{spec.md,design.md,models/}
  dag.jsonl                         # git-backed Work Breakdown DAG (-> generated, gitignored BACKLOG.md)
  gates.json                        # deterministic inner-loop commands & worktree_setup
```

1. **Capability-Scoped Living Specs Anchored to Product Delivery:**
   * Anchor `SPEC-0000` (`docs/specs/00-product/spec.md`) to **1–3 Critical User
     Journeys (CUJs)**, a **Milestone 0 (`m0`) walking skeleton**, an
     **explicit Deferred Scope table** (naming the Day-0 reversible seam kept
     open), and a **hermetic build & test contract** (pinned toolchains, locked
     dependencies, and reproducible offline builds/tests with no ambient host
     state). Where applicable (untrusted inputs, subprocesses, plugins, or
     autonomous agent workers), define the **OS/container sandboxing boundary**
     in `SPEC-0000` / `DEC-0001`.
   * Organize `docs/specs/` by **permanent bounded capability** (`~5–20` files),
     never chronological feature tickets.
   * Every `spec.md` states **only** present-tense truth. Historical triggers,
     rejected alternatives, and supersessions live solely in `docs/DECISIONS.md`
     (`DEC-NNNN`).
2. **Globally Unique EARS Traceability (`SP001`–`SP014`):**
   * Number items `REQ-<cap>-NNNN`, `INV-<cap>-NNNN`, and `ASM-<cap>-NNNN` so
     `grep REQ-auth-0001` is unique repo-wide.
   * Write `REQ`/`INV` statements in EARS form (`When <trigger>,` / `While
     <state>,` / `If <fault>, then` `the <actor> must` / `must not <bound>`).
     `SP005` bans `should`, `may`, `could`, and `would` inside normative
     `REQ`/`INV` clauses and bans `TBD`/`[Open:]` and unedited template text
     anywhere in approved docs.
   * Every hardened `REQ`/`INV` states `Enforcement` + `Verification` (`SP006`).
     A lean item is one line without them: a seam test citing its ID is the
     default contract. Every `ASM` states its failure consequence.
     Traceability lives in **tests** (which name the
     `REQ`/`INV` IDs they verify), `docs/dag.jsonl`, and commit subjects —
     production code comments must explain *why* an invariant or choice exists
     in self-contained plain English and must not cite opaque `SPEC`/`REQ`/
     `INV`/`DEC` IDs or `Governing:` tags. `SP008` checks test or declarative
     `Verification` coverage (`gate:<name>` or `ci-gate`) on both `lean` and
     `hardened` tracks, while `SP007` still flags any dangling legacy
     `Governing:` comment. Only an explicit `track: lean` (any case) is lean: a
     spec with no `track:` gets the hardened rules, and so does any other
     value, which `SP014` flags.
   * A spec becomes `implemented` without a manual step. When the last DAG node
     it governs reaches `done` or `skipped`, `transition` promotes it if every
     `REQ`/`INV` has a citing test or a declarative `Verification`. `ack` does
     the same for a re-approved spec whose nodes are already finished.
   * Security/risk waivers carry `--revisit-by YYYY-MM-DD`; `SP013` fails
     closed (`BLOCKING`) once an accepted waiver passes its expiry date.
3. **Git-Native Drift & Item-Scoped `suspect` Cascade (Zero Hash Files):**
   * `specctl.py` keeps **no sidecar hash database** — Git itself tracks edits
     to specs (including `implemented` specs as products evolve), decisions,
     and `gates.json`. `specctl.py impact` (with no args or `--base <ref>`)
     reads `git diff` directly to compute reverse blast radius.
   * When the user accepts a `DEC-NNNN` (`resolve --status accepted`, or
     `decide --status accepted`), its `--impacts <IDs>` marks impacted specs
     and DAG nodes `status: suspect` (`SP004`) at **item granularity** along
     explicit `depends-on` / `governed-by` edges (`composes-with` is peer
     documentation only; `spec-new` leaves `depends-on` empty unless a true
     contract dependency exists) so unrelated capabilities stay unblocked. A
     `proposed` DEC only previews that list.
   * One `ack <SPEC-IDs> <node-IDs> --promote-status approved` ends a
     re-alignment: it approves the specs and re-queues the nodes as `pending`.
     `ack` refuses, writing nothing, while a spec holds template text or open
     markers, or is governed by a DEC the user has not accepted.

---

## Document Quality & Reviewability Standard

Every `spec.md`, `design.md`, and Tier-2 MADR under `docs/` is a decision
document. Run `doc_lint.py` on every drafted or revised artifact before human
review (load technical-writing guidance to fix findings or author non-templated
docs, and diagram guidance when adding diagrams):

* **Depth by reversal cost:** Give reversible edits compact spec changes; give
  one-way doors (destructive migrations, wire/storage formats, auth/crypto,
  irreversible deletion) full contracts, lifecycle tables, and alternatives.
* **One home per fact & answer-first:** Never copy `REQ` prose into `design.md`
  or MADRs (cite `Name (REQ-<cap>-NNNN)`); keep file/line lists in git and
  `dag.jsonl`; put an observable summary directly below `# Title`, tag numbers
  `(measured)`/`(estimated)`/`(derived)`/`(cited)`/`(assumed)`, and resolve all
  `TBD`/`[Open:]` markers before `approved` (`SP005`).
* **Unicode/i18n ladder & writing fallback:** See [references/grill.md](references/grill.md)
  §Drafting Standards (Tier 0–3 Unicode ladder, doc-writing fallback, and the
  Track 1/2 Pre-Code Validation Matrix).

---

## Shared Context, Epistemic & Decision-Channel Discipline

1. **Graph context loading (no history bloat):** Read `GLOSSARY.md`, run
   `specctl.py status --root . --json`, then `specctl.py brief <ID> --root .`
   to load only active decisions and governing contracts (never dump full
   superseded `DECISIONS.md`). Load full capability specs only for `depends-on`
   closure, run `specctl.py impact` before editing approved contracts, and for
   brownfield work lock characterization tests first.
2. **Fact-check premises & spike unknowns:** Query local library search first,
   then primary RFC/standards/source (`file:line`). Run a **Track 0 Spike** in
   `spikes/<id>/` for unverified empirical unknowns; cap vendor self-benchmarks
   at `(assumed)` and record remaining premises as `ASM-<cap>-NNNN`.
3. **Minimalism & mechanical sympathy:** Separate pure core from I/O shell;
   prefer in-memory state or atomic OS files until disqualified; enforce closed
   sum types, bounded queues/timeouts, `Clock`/`Rng` seams, Speed-of-Light
   bounds, telemetry budgets, and go-to-market Day-0 seams proportionally to
   track (full Pre-Code Validation Matrix in [references/grill.md](references/grill.md)).
4. **Decision-Channel Routing:** Present consolidated Decision Briefs or
   `ask_question` in interactive chat; when `HELMDESK_AGENT` or an external
   decision desk is active, follow [references/decision-desk.md](references/decision-desk.md)
   instead of pausing headless stdout.

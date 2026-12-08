---
name: specs
description: >-
  Spec-driven development (SDD) outer loop: explore options, audit doc gaps,
  grill specs, log decisions, re-align specs. Use before coding or when
  requirements change. Not for coding (use the SDD inner loop).
last_updated: 2026-12-07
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
| Fuzzy/thin spec or rough idea (`/grill-me`), **or** `suspect` contradiction re-alignment | [references/grill.md](references/grill.md) | **`docs/`-ONLY AFTER USER CONFIRMS DECISION BRIEF** (never writes implementation code) |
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
| **Track 1: Lean Delivery *(Default)*** | Reversible MVP slices, internal tools, CRUD/UI/CLI glue, Milestone 0 walking skeleton | 1-page `spec.md` (CUJ link + `REQ`/`INV` + failure table), no `design.md`, `DEC-0001` as a Tier-1 stack note, a DEC only when an approved contract changes, **auto-settled two-way doors**, and **one approval** covering spec, DECs, and slice plan | Fast lint + typecheck + seam tests citing `REQ`/`INV` IDs (`slice_gate_profile: "fast"`); one multi-axis code review on the PR, no review node |
| **Track 2: Hardened Core** | Irreversible one-way doors: storage/wire formats, auth/crypto, money/tax, concurrency/protocols, regulated/store compliance | Full 12-Lens Grill, `design.md`, `tier: formal`/`property`, go-to-market Day-0 seams (privacy, licensing, store submission), telemetry budgets (logging, crash reporting), Tier-2 MADR + Council (`DEC-0001` too, via `init --track hardened`) | Full 5-Tier Pyramid + public-seam `Governing:` comments + cold-diff domain gates + `R-NNN` closeout + `verify --strict` |

*Table 2: Spend 90% of formal rigor on the 10–20% of code that carries high
reversal, safety, security, or compliance risk.*

**Track 1 fast lane:** draft the spec, get one user approval for the spec, any
DEC it needs, and its `1–4` planned slices together, then code. A change that
fits one slice gets one `code` node and no plan check or critic, and review
happens once, on the PR.

Specialist sibling skills invoked on demand: **formal-verification guidance**
(TLA+/Quint/Alloy/Z3/Lean/Kani model checking and proofs), **go-to-market
engineering requirements** (privacy, SPDX, SLOs, store packs), **telemetry
design guidance** (`.noinit` rings, flash/RAM budgets, PII-safe wide events),
and **code readability and comment review guidance** (code comments, API
docstrings, `Governing:` tags).

---

## Prescribed Script Invocation Contract (Direct Execution, Zero Variables)

Every bundled script under `scripts/` is executable (`chmod +x`) with
`#!/usr/bin/env -S python3 -P -B` baked into its shebang. To match permission
allowlists reliably in Antigravity and Claude Code, obey all three rules:

1. **Execute the literal resolved script path directly as `argv[0]`:** Substitute
   the concrete absolute path of this skill directory (for example,
   `/home/<user>/.gemini/config/skills/specs/scripts/specctl.py ...`) — **never**
   prepend `python3`, `/usr/bin/python3`, `uv run`, or `bash`.
2. **Zero environment or shell variables:** **Never** prepend `VAR=val`
   (`PYTHONSAFEPATH=1`, `PYTHONPATH=...`) and **never** use shell variables
   (`$SKILL_DIR`, `${t}`) in the command string — variables break permission
   matching.
3. **Zero shell chaining:** Run **one** command per tool call. Never prepend
   `cd <dir> &&`, and never use `&&`, `||`, `;`, `|`, loops, or redirections
   (`2>&1`, `>`). Pass `--root <repo-path>` and issue parallel tool calls when
   running multiple read-only checks.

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
     Journeys (CUJs)**, a **Milestone 0 (`m0`) walking skeleton**, and an
     **explicit Deferred Scope table** (naming the Day-0 reversible seam kept
     open) so delivery builds end-to-end value before horizontal polish.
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
   * Every `REQ`/`INV` states `Enforcement` + `Verification`; every `ASM` states
     its failure consequence. Tests name the `REQ`/`INV` IDs they verify. On
     hardened specs, code also cites `// Governing: SPEC-XXXX, REQ-<cap>-YYYY`
     at public seam entry points; `SP008` checks both there and only the tests
     on `track: lean`. Only an explicit `track: lean` (any case) is lean: a
     spec with no `track:` gets the hardened rules, and so does any other
     value, which `SP014` flags. For non-code/negative/CI invariants, declare
     `Enforcement: gate:<name> | type-system | config:<path> | ci-gate |
     linker-script` so `SP008` verifies honestly without dummy comments.
   * A spec becomes `implemented` without a manual step. When the last DAG node
     it governs reaches `done` or `skipped`, `transition` promotes it if every
     `REQ`/`INV` has a citing test or a declarative `Verification`; a hardened
     spec also needs a source `Governing:` comment or a declarative
     `Enforcement` per item. `ack` does the same for a re-approved spec whose
     nodes are already finished.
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

Every `spec.md`, `design.md`, and Tier-2 MADR under `docs/` is a technical
document people read to make a decision. The `specctl.py` templates already
give a spec its structure, so for a spec run only `doc_lint.py` (from the
technical-writing guidance, which owns the measurable size limits). Load the
full technical-writing guidance (plain English, doc lint rules) to fix its
findings, or to write a `design.md`, a Tier-2 MADR, or any document without a
template. Load the diagram guidance (Mermaid, Graphviz) only when adding a
diagram. These rules apply in addition:

* **Depth by reversal cost:** A reversible change inside one capability gets a
  compact spec edit. Mark every one-way step (destructive migration, public or
  wire format, auth/crypto boundary, deletion of data with no other copy — not
  scheduled retention) and give it full contracts, lifecycle coverage, and
  alternatives.
* **One home per fact:** Each requirement, number, and failure chain lives in
  one place. Never copy requirements into `design.md` or a MADR; point to
  `Name (REQ-<cap>-NNNN)`. Keep changed-file, function, and line lists out of
  specs and designs — version control and `docs/dag.jsonl` hold them.
* **Summary first, detail last:** Put a summary directly below `# Title`
  (observable problem and its effect, mechanism or scope, main cost), then
  purpose, overview, and detail. Move full schemas, raw measurements, and long
  listings to `## Appendix`.
* **Labeled claims, no open markers on approval:** Tag load-bearing numbers and
  claims `(measured)`, `(estimated)`, `(derived)`, `(cited)`, or `(assumed)`.
  Resolve every `TBD` and `[Open: ...]` before `approved` (`SP005`).
* **Lint before review:** Run `doc_lint.py` on every drafted or revised
  artifact and fix or report each finding before asking for approval.

**If no technical-document writing skill is available**, apply this minimum:
answer-first summary; one topic per screen-sized section; a table instead of
branching `if/else` prose; a lead-in sentence for each table, diagram, and code
block; short code blocks with a language tag and no tabs; one claim per
sentence with the acting component as the subject; numbers with units instead
of praise words; and no `should`, `may`, `could`, or `would`.

**Unicode & i18n tier ladder:** Decide the locale scope explicitly and pick the
lightest tier that meets known requirements (Table 3).

| Tier | Scope | Mechanism |
| --- | --- | --- |
| **0 — Locale-neutral spine** *(mandatory default)* | Every product, even single-language | UTF-8 end to end, `NFC` at compare/store seams (`NFKC` casefold on identifiers), grapheme-safe truncation (`UAX #29`), BiDi isolation of interpolated names, `UTC` + IANA zone, integer minor units + ISO-4217, SI base units; format only at the presentation edge |
| **1 — Static catalogs** | `2–N` LTR languages | Build-time compiled catalogs and plural rules (`MessageFormat 2`, `Fluent`, `gettext`, typed keys) + OS locale formatters; no runtime ICU blobs |
| **2 — Multi-script & BiDi** | RTL, CJK/Indic, TUI/Wasm/embedded | Logical `start`/`end` layout and compact generated Unicode tables (`libgrapheme`, `unicode-width`, data-sliced `ICU4X`) |
| **3 — Dynamic bundles** | Hot-swapped translations without redeploy | OTA locale bundles; only when that requirement exists |

*Table 3: Tier 0 costs almost nothing and prevents one-way schema debt; each
higher tier adds size and runtime cost.*

---

## Shared Context, Epistemic & Pre-Code Discipline

1. **Graph context loading (no history bloat):** Read `GLOSSARY.md` and run
   `specctl.py status --root . --json` (spec catalog, DAG progress, ready wave,
   open DECs, BLOCKING findings, and the `next` step; the generated views are
   not in git) first, then run `specctl.py brief
   <SPEC-or-NODE-ID> --root .` to load **only active (non-superseded) decisions
   and governing contracts** rather than reading all of `DECISIONS.md`; load
   full capability specs only for the task's `depends-on` closure and run
   `specctl.py impact` before editing any approved contract. For brownfield
   maintenance, also load the safe-refactoring guidance to extract observable
   behaviors and lock characterization tests before anyone touches structure.
2. **Fact-check premises & spike unknowns first:** Query the local reference
   library search first for algorithms, protocols, numerical methods, and
   standards, then primary RFC/ACM/IEEE/NIST/arXiv sources. Verify
   SDK/OS/DB/repo behavior against Tier-1 primary sources (`file:line`,
   headers, probes). When a load-bearing behavior cannot be confirmed from
   docs/source, run a **Track 0 Spike** in `spikes/<id>/` to measure it
   empirically before freezing contracts; cap vendor self-benchmarks at
   `(assumed)` and turn remaining uncheckable premises into `ASM-<cap>-NNNN`.
3. **Minimalism, mechanical sympathy & reviewability:** Separate functional/
   stateful core from I/O shell; prefer in-memory state or atomic OS files
   (data-modeling and storage guidance) until disqualified; enforce closed sum
   types, bounded queues/timeouts, `Clock`/`Rng` seams (root-cause debugging
   guidance), Speed-of-Light bounds (performance-engineering guidance:
   profiling, benchmarks), the lightest `Tier 0–3` Unicode/i18n tier (Table 3),
   telemetry budgets, go-to-market Day-0 seams, and technical-writing
   (`doc_lint.py`) + diagram (`diagram_lint.py`) checks before human review.
4. **Pre-Code Validation & Secure-by-Default Matrix:** Apply proportionally to the
   capability's track (`Track 1: Lean` requires Invariants, Trust Boundaries,
   Strict Input Grammars, Size/Timeout Bounds, Public Seam Contracts, and
   `Tier 0` UTF-8/UTC; `Track 2: Hardened` additionally requires full Abuse
   Cases & Privilege Separation, Secure-by-Default Config with zero default
   passwords/hardcoded keys, loopback admin binds, audit logging, documented
   blast radius + startup warnings/fail-closed overrides, Resilient Update
   Channels with monotonic anti-downgrade floors + atomic `LKG` auto-revert +
   load-shedding, Restart/Skew Failure Modes, and `tier: formal` modeling).
5. **Decision-Channel Routing:** Present consolidated Decision Briefs or
   `ask_question` directly in interactive chat. When `HELMDESK_AGENT` or an
   external decision desk is active, follow
   [references/decision-desk.md](references/decision-desk.md) instead of pausing
   a headless turn on stdout.

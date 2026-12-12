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

* **`Track 1 (Lean)`:** Use the fast lane in [lean.md](lean.md) instead of
  this playbook unless one of its triggers sent you here. Then audit
  **Lenses 1, 3, 4, 5, 7, and 10** (plus Day-0
  license/PII/regulatory-certification seams from Lens 9 and
  input-grammar/sandboxing bounds from Lens 11 when untrusted input,
  subprocess/agent execution, regulated domains, or external release applies).
* **`Track 2 (Hardened)`:** Sweep **all 12 Lenses** in Table 2.
* **Both tracks — Hermetic builds, sandboxing, project scripts, coverage & guardrail policy:**
  Always define a **hermetic build & test contract** in `DEC-0001` /
  `SPEC-0000` (pinned toolchains, locked dependencies, offline-reproducible
  build/test commands). On Track 1, each point below is one line in `DEC-0001`,
  written only when its trigger applies, never a spec section. Also state the project's **dependency, maintenance,
  security, privacy, and verification/coverage posture** so inner-loop
  guardrails match reality rather than dogma:
  * **Dependencies & tooling:** whether external packages and dev-linters
    (`ruff`, `golangci-lint`, `semgrep`, `ast-grep`) are welcome or restricted
    for supply-chain or maintenance reasons, and which `INV-*` / Trust-Boundary
    rows need compile-time newtypes or AST banned-sink checks.
  * **Code coverage level & test layers:** specify per capability (or in
    `SPEC-0000` / `DEC-0001`) the required coverage metric — **`none`**
    (throwaway spikes/thin glue), **`function`**, **`line`** (with floor), or
    **`branch` / `MC/DC`** (for safety-critical, auth, protocol, or financial
    kernels so every conditional branch traces to a specified requirement or
    failure row) — plus which test layers apply (unit/property, fuzz/parser,
    integration/fault/race, end-to-end/shipped-default smoke).
  * **Project scripts & sandboxing:** identify the project's common
    build/test/smoke/deploy/hardware sequences to abstract into
    **project-specific scripts (`scripts/`)**, and whenever untrusted inputs,
    external deploys, hardware targets, autonomous workers, or sensitive
    credentials apply, **ask the user about sandboxing** using
    [sandboxing-and-scripts.md](sandboxing-and-scripts.md).

| Lens | What You Hunt For |
| --- | --- |
| **1. Contradictions & `suspect` drift** | Claims conflicting within `spec.md`, between `spec.md` and `design.md`, against `GLOSSARY.md` / active `DEC-NNNN`, against real code (`file:line`), or flagged `suspect` (`SP004`). |
| **2. Capability sprawl & history leaks** | Feature-ticket specs duplicating an existing capability boundary, or changelog/historical rationale embedded inside `spec.md` instead of `DECISIONS.md`. |
| **3. Formal-modeling triage (`tier: formal`)** | State machines, async/distributed/crash-recovery protocols (`TLA+`/`Quint`), retries/leases/concurrency, complex algorithms or non-trivial data structures — trees, indexes, ring buffers, CRDTs, schedulers, automata, fixed-point/bit math (`Lean 4`/`Dafny`/`Verus`), relational/RBAC/graph/DAG rules (`Alloy 6`/`Z3`), or untrusted binary/wire parsers & `unsafe` memory loops (`Kani`/`CBMC` + fuzz) left at `tier: standard` instead of `tier: formal` or `tier: property`. Match the tool family to the failure mode (never use a pure algebraic proof alone to cover concurrent interleavings), and scope `tier: formal` to the tricky kernel even inside a `lean` track capability. |
| **4. Lifecycle, fault & skew silence** | Missing behavior on restart mid-write, timeout, duplicate/reordered events, concurrent writers, partial failure, `N-1` version skew, or rollback. |
| **5. Unmarked one-way doors & bloat** | Destructive/locking DDL, unversioned wire/Flash layouts, auth/crypto boundaries, or unnecessary DBs/daemons/dependencies where atomic OS files or existing primitives suffice (data-modeling and storage guidance). |
| **6. Refuted premises & calculator fallacy** | Unverified SDK/OS/hardware claims, vendor self-benchmarks treated as fact, or clean arithmetic resting on unverified input rates or missing write/network amplification. |
| **7. Non-EARS / untestable `REQ`s** | Ambiguous modals (`should`, `may`, `could`, `would`) inside normative `REQ`/`INV` clauses (`SP005`), actorless passives, praise words without units, a `REQ` without `must` (`SP012`), or a hardened `REQ`/`INV` missing `Enforcement` + `Verification` (`SP006`; a lean item needs neither). Use explicit `gate:<name>` / `type-system` / `config:<path>` / `ci-gate` / `linker-script` enforcement for non-code invariants (`SP008`). |
| **8. Unicode, units & i18n (`Tier 0–3`)** | Byte-slicing UTF-8, missing `NFC`/`NFKC` normalization, float money, local wall-clock strings, or pulling heavyweight runtime i18n where `Tier 0`/`Tier 1` suffices. |
| **9. Telemetry, regulatory, certification & GTM blind spots** | Blocking hot-path logs, flash wear, PII/secret coredump leaks (telemetry design guidance), or missing erasure, SPDX, store-review, accessibility (`WCAG`/`EAA`), regulatory/certification (`SOC 2`, `ISO 27001`, `HIPAA`, `PCI-DSS`, `FIPS 140-3`, `EU CRA`, `EU AI Act`, `FCC`/`CE`/`RED`, safety standards), or SDLC audit-evidence seams (go-to-market engineering requirements, Mode A). |
| **10. Reviewability (`doc_lint.py`)** | Missing answer-first summary, `> 5`-column tables, branching `if/else` prose instead of tables, or technical-writing / diagram (Mermaid, Graphviz) guidance findings. |
| **11. Trust boundaries, privilege split & action governance** | Unmapped trust boundaries or abuse cases; monolithic process/DB privileges where untrusted parsers or workers need isolated least-privilege sandboxes/roles; custom authn/crypto/audit code instead of standardized security services; undocumented debug/admin commands; loose parsers lacking strict input grammars (accepting duplicate keys/params or unknown fields); or external state-changing actions, credential handoffs, and software installs lacking an explicit governing rule and unambiguous scope. |
| **12. Secure defaults & resilient update channels** | Default passwords or hardcoded keys, `0.0.0.0` admin/metrics binds, unlogged auth or config mutations, undocumented blast radius on security-weakening knobs, or silent insecure overrides without startup warnings/fail-closed refusal; self-updaters or dynamic rule/config channels missing monotonic anti-downgrade version floors, atomic Last-Known-Good (`LKG`) health-checked auto-revert, or overload load-shedding. |

*Table 2: Separate missing codebase/literature facts (look them up yourself)
from genuine trade-off forks (ask the user).*

**Cost-vs-constraint check (lenses are risk detectors, not mandatory checklists):**
Before turning any Lens finding (especially Lens 8 Unicode/i18n, Lens 9
GTM/telemetry, or Lenses 11–12 hardening) into a normative `REQ-*`, check its
implementation cost against `DEC-0001` and the product's CUJs. If satisfying a
lens item conflicts with an existing constraint (such as a zero-dependency rule)
or requires `> 1` slice of non-domain plumbing (for example hand-rolling Unicode
UAX #15/#29 tables or crypto primitives), **never** add it silently: either
record it as `Deferred / N/A` in `SPEC-0000` with a 1-line rationale, or present
the concrete implementation cost to the user as an explicit trade-off fork.

**Requirement admission test (both tracks):** a spec's size is a budget that
`ack` enforces (lean `120` non-blank lines / `12` `REQ` + `INV` items, hardened
`400` / `40`). Keep an item only when all three hold, and cut the rest:

* it is observable at the capability's public seam;
* a slice could plausibly get it wrong;
* no type, default linter rule, or existing `INV` already enforces it.

Fold homogeneous cases (error codes, flags, field rules) into one `REQ` with a
table. A failure table lists only the transitions a slice could plausibly get
wrong, not every transition. Never write a requirement about the development
method itself (gates, traceability, review): `specctl.py` already enforces it.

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
   * Record every **blocking** item the user deferred in `## Open questions`,
     one line each: ID, owner, and the decision awaited. Blocking items keep
     the frontier open — never promote past them. Rewrite a **non-blocking**
     deferred item as an `ASM-<cap>-NNNN` that names the assumed answer and
     what breaks if it is wrong, or as a Deferred Scope row in `SPEC-0000`, so
     it never holds the spec back. Remove the section once empty.
   * When trust boundaries, untrusted inputs, security-impacting config knobs, or
     self-updaters / dynamic rule channels are in scope: record a compact
     `<= 5`-column **Trust boundary and abuse-case table** in `design.md`
     (`Boundary | Untrusted input | Abuse case | Mitigating REQ or service |
     Blast radius`) plus the blast radius of every security-weakening knob; in
     `spec.md`, specify strict input grammars, zero undocumented commands,
     secure-by-default loopback binds/audit logging, startup warning or
     fail-closed refusal on insecure overrides, and (for updaters/dynamic config)
     monotonic anti-downgrade floors, atomic `LKG` auto-revert, and load-shedding.
   * When external state changes (send, post, pay, push, deploy, delete),
     agent-supplied credentials, or package/binary acquisitions are in scope,
     enumerate **external actions** (performer, effect class, material origin,
     credential use, version pinning) and **declared rules** (permissions,
     prohibitions, restrictions, confirmation/approval gates — distinct from
     procedural steps and system limitations) independently in `design.md` or
     `spec.md` as a `<= 5`-column **Action-rule governance table** (`Action |
     Materials & creds | Governing rule | Scope & judgment | Status`). Mark each
     `(action, rule)` pair explicitly as `applies (<scope>)`, `does not apply`,
     or `unresolved`; treat any `ungoverned` or `unresolved` external state
     change, credential use, or unpinned acquisition (and any orphan rule with
     no target action) as a blocking fork before approval.
   * **Identify and run specialized domain reviewers:** For high-risk domains
     (security boundaries, tax/ledger, protocols, hardware/firmware safety,
     privacy/store compliance), name any required specialist review gate
     (`docs/agents/gates/<role>.md`, run on a heavy-tier model) in `design.md`
     or `spec.md` during Grill so the `brake` node wires it before coding
     starts. If `docs/agents/gates/<role>.md` files already exist with
     `triggers:` matching `docs/specs/<cap>/**` (and `stages:` omitting
     exclusions or including `spec-review`), run them cold on the drafted spec
     and design before the approval checkpoint. `specctl.py` attaches matched
     gates automatically on `spec` (`S-NNN`) and `review` (`R-NNN`) handoffs.
     (Run specification, detailed design, and trade-off resolution on a heavy
     model.)
   * Lint each drafted spec and fix its findings before review (use
     `--profile docs` for a lean spec):

```bash
<tech-docs-dir>/scripts/doc_lint.py --profile decision docs/specs/<cap>/spec.md
```

3. **One approval checkpoint:** Present everything the user signs off on in one
   message: the settled decisions and assumed reversible defaults, each drafted
   spec (path, track, verification tier, size as "N lines, K items", and its
   `REQ`/`INV` list), each
   proposed `DEC-NNNN`, and, on Track 1, the planned slices (`1–4` `code`
   nodes, each with the `REQ`/`INV` IDs it delivers and its `--targets`). If
   the final round settled every fork with zero ambiguity, fold this into that
   round instead of adding a round-trip. Wait for the user's yes (via
   [decision-desk.md](decision-desk.md) when an external decision desk is
   active).
4. **Record that approval and verify** (invoke `specctl.py` directly by its
   literal resolved path). Accept each approved DEC first, since a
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

   Promote to `approved` only when `## Open questions` is empty. Use `grilled`
   (`--promote-status grilled`) only to park a spec whose **blocking**
   question awaits the user: the spec-driven development inner loop does not
   plan a `grilled` spec. `ack` enforces this: it refuses any promotion while
   template text remains, and refuses `approved` while a `TBD`/`[Open: ...]`
   marker remains, a `governed-by` DEC is not accepted, or the spec exceeds
   its size budget (cut items or split it; `--allow-oversize "<reason>"` only
   when the user accepts the size).
   On a new repo that means the user accepts `DEC-0001`
   (`resolve DEC-0001 --status accepted`) before `SPEC-0000` can be approved.

5. **Hand off:** State `"fixpoint of shared understanding reached — frontier
   empty"` and route approved specs to the **inner loop**, which adds the
   approved Track 1 slices as DAG nodes without asking again.

---

## Drafting Standards (Loaded Only While Drafting or Grilling)

**Unicode & i18n tier ladder:** Pick the lightest tier that meets known locale
requirements (Table 3).

| Tier | Scope | Mechanism |
| --- | --- | --- |
| **0 — Locale-neutral spine** *(mandatory default)* | Every product, even single-language | UTF-8 end to end, `NFC` at compare/store seams (`NFKC` casefold on identifiers), grapheme-safe truncation (`UAX #29`), BiDi isolation of interpolated names, `UTC` + IANA zone, integer minor units + ISO-4217, SI base units; format only at the presentation edge |
| **1 — Static catalogs** | `2–N` LTR languages | Build-time compiled catalogs and plural rules (`MessageFormat 2`, `Fluent`, `gettext`, typed keys) + OS locale formatters; no runtime ICU blobs |
| **2 — Multi-script & BiDi** | RTL, CJK/Indic, TUI/Wasm/embedded | Logical `start`/`end` layout and compact generated Unicode tables (`libgrapheme`, `unicode-width`, data-sliced `ICU4X`) |
| **3 — Dynamic bundles** | Hot-swapped translations without redeploy | OTA locale bundles; only when that requirement exists |

*Table 3: Tier 0 prevents one-way schema debt; each higher tier adds size and
runtime cost.*

**Pre-Code Validation & Secure-by-Default Matrix:** Apply proportionally to
track:
* **`Track 1: Lean`:** Invariants, Trust Boundaries, Strict Input Grammars,
  Size/Timeout Bounds, Public Seam Contracts, and `Tier 0` UTF-8/UTC.
* **`Track 2: Hardened`:** All Track 1 items plus full Abuse Cases & Privilege
  Separation, Secure-by-Default Config (zero default passwords/hardcoded keys,
  loopback admin binds, audit logging, documented blast radius + startup
  warnings or fail-closed overrides), Resilient Update Channels (monotonic
  anti-downgrade floors, atomic `LKG` auto-revert, load-shedding), Restart/Skew
  Failure Modes, and `tier: formal` modeling where triggered.

**Minimum writing bar (when no technical-writing skill is available):**
answer-first summary; one topic per screen-sized section; a table instead of
branching `if/else` prose; a lead-in sentence for each table, diagram, and code
block; short code blocks with a language tag and no tabs; one claim per
sentence with the acting component as subject; numbers with units instead of
praise words; and zero `should`, `may`, `could`, or `would`.

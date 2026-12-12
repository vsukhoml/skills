# Unified Decision Log & Re-Alignment Playbook (`specs` — Decide Mode)

**HARD MUTATION BOUNDARY:** Mutates **only `docs/` decision and specification
artifacts** (`DECISIONS.md`, `docs/decisions/DEC-NNNN-*.md`, `docs/specs/**`,
and the `suspect` and re-queued `pending` statuses that `resolve` and `ack`
write to `docs/dag.jsonl`) — never implementation source code.

Run `specctl.py` as the Prescribed Script Invocation Contract in `specs`
SKILL.md requires.

---

## Two-Tier Decision Proportionality

**When a DEC is needed:** log one only when an `approved` or `implemented`
contract changes (requirement pivot, clarification, resolved contradiction,
refuted `ASM-*`, scope cut) or a 3-gate architectural choice is made. Edits to
`draft` or `grilled` specs and reversible choices settled during Grill need
none: git history and the Grill summary already record them, and every extra
entry is noise that `brief` has to filter out.

**One cohesive decision per `DEC-NNNN` (no mega-DECs):** Never bundle unrelated
topics (for example CLI flags, Unicode normalization, GTM policy, and telemetry)
into one catch-all alignment DEC. Mega-DECs widen `--impacts` across unrelated
`done` nodes and stall the whole DAG behind `suspect` cascades. Split
independent changes into separate Tier-1 DECs with narrow `--impacts` lists.

Every decision receives a sequential `DEC-NNNN` ID. `DEC-0001` is always the
**Foundational Blueprint** (stack, language, hermetic build/script contract,
sandboxing profile when applicable per
[sandboxing-and-scripts.md](sandboxing-and-scripts.md), and repo conventions).
`specctl.py init` scaffolds it as a `proposed` Tier-1 stack note of a few lines;
`init --track hardened` scaffolds a Tier-2 entry with a MADR stub instead, which
gets the Tier-2 research and council below. Explore/Grill fill it in before the
user accepts it. Size every other decision strictly by **reversal cost**
(Table 1):

| Tier | When to Use | Artifact Footprint | Review Process |
| --- | --- | --- | --- |
| **Tier 1: Compact Decision *(Default)*** | Requirement change, inner-loop seam `clarification`, resolved contradiction, refuted `ASM-*` premise, scope cut, local boundary `"no"` rule, or reversible design pivot | `<= 80` words appended inline to `docs/DECISIONS.md` (`--tier 1`) | Direct human confirmation of `DEC-NNNN` + re-aligned spec diff (a non-weakening `--trigger clarification --no-cascade` the agent accepts itself is listed for the user at closeout or in the PR) |
| **Tier 2: Full MADR** | Passes **all 3 Gates**: **(1) Hard to reverse**, **(2) Surprising without context**, and **(3) Real trade-off among viable options** (Track 2 `DEC-0001`, storage engine, auth/crypto model, cross-context wire protocol) | Compact summary in `docs/DECISIONS.md` **plus** `docs/decisions/DEC-NNNN-<slug>.md` (`--tier 2`) | Pre-draft codebase + literature research, `"No change"` comparison table, and 2-subagent **Critic / Advocate Council** |

*Table 1: Default to Tier 1 so everyday requirement pivots take seconds; reserve
Tier 2 for irreversible 3-gate architectural commitments.*

**Status lifecycle & consent:** `proposed | proposed (blocked) | rejected |
accepted | superseded by DEC-NNNN`. `decide` writes `proposed`; **only the
user moves a DEC out of `proposed`** (`specctl.py resolve`). The one exception
is a non-weakening Tier 1 `--trigger clarification`, which the agent may record
as `accepted` itself and must list for the user at closeout or in the PR. Edit
the spec prose first, then run `decide`: it compares the uncommitted specs with
`HEAD` and refuses a self-accepted clarification that adds, removes, or changes
a `must` sentence of an approved `REQ`/`INV`. Record that one `proposed`.
Otherwise never accept, reject, or supersede a DEC without explicit user
consent, and never delete rejected or superseded records. A `proposed` entry may be revised freely in
place before approval; an `accepted` entry is immutable — change it
with a new DEC that supersedes it.

**Keep the log short:** when `status` warns that `DECISIONS.md` is over budget,
move its rejected and superseded entries to `docs/DECISIONS-ARCHIVE.md`. The
entries stay immutable there, their IDs still resolve, and no new DEC reuses
one. An entry that a spec's `governed-by` still cites stays in the log:

```bash
<specs-dir>/scripts/specctl.py archive-decisions --root .
```

---

## Workflow: The Legislative Re-Alignment Loop

### 1. Frame & Inspect Blast Radius First

1. Classify `--trigger`: `contradiction` (conflicting `REQ`/`INV` or formal
   counterexample), `requirement-change`, `assumption-refuted`, `architecture`,
   `scope-cut`, or `clarification` (non-weakening inner-loop seam refinement
   that preserves every existing `INV-*` and external guarantee — may use
   `--status accepted --no-cascade` so the active wave stays unblocked; the
   user sees it at closeout or in the PR).
2. Inspect reverse dependencies before editing:
   ```bash
   <specs-dir>/scripts/specctl.py impact <SPEC-or-REQ-IDs> --root . --json
   ```
3. For **Tier 2**, verify repo prior art (`verified in source`) and query the
   local reference library search + primary RFC/ACM/IEEE/NIST/arXiv sources
   before drafting, evaluating `>= 2` viable options plus `"No change"` (when
   viable).

### 2. Append `DEC-NNNN` as `proposed`

Run `specctl.py decide` (preview with `--dry-run` first). It writes `Status:
proposed`. Pass `--status accepted` only for a Tier 1 decision the user has
already approved word for word in the conversation, or for a non-weakening
clarification. A Tier 2 decision always starts `proposed`: the user accepts it
with `resolve` once its MADR is written, and `decide` refuses `--tier 2
--status accepted`.

```bash
<specs-dir>/scripts/specctl.py decide --tier 1 --trigger contradiction --title "Enforce sub-second seat revocation via local epoch cache" --problem "Stateless 15m JWTs in SPEC-0001 conflict with <1s seat suspension in INV-org-0002." --decision "Validate token epoch against an in-process cache synchronized within 500 ms." --rejected "15m stateless JWT (disqualified: leaves 15m access window)." --cost "Adds <50 us cache read and invalidation subscriber." --supersedes DEC-0003 --impacts REQ-auth-0001,INV-org-0002 --root .
```

`specctl.py decide` allocates `DEC-NNNN` and records `--supersedes`. A
`proposed` DEC changes nothing else: its output lists the `approved`/
`implemented` specs and `done`/`pending`/`in_progress` DAG nodes that
acceptance will mark **`suspect`** (`suspect_on_accept` in `--json`). Work on
them continues until the user accepts, so a rejected proposal costs no
re-verification. With `--status accepted`, the supersession and the `suspect`
cascade apply at once.

* **Security-exception & risk-acceptance rule:** Whenever a `DEC-NNNN` waives,
  defers, or relaxes a security boundary, default-deny rule, cryptographic floor,
  or vulnerability gate, never bury the exception in silent config flags or lint
  ignores. Every security-exception `DEC-NNNN` **must** specify:
  1. **Bounded blast radius** in `--problem` and `--cost` (exact exposed
     interface, tenant/data scope, and worst-case compromise consequence);
  2. **Compensating `REQ-<cap>-NNNN` controls** passed in `--impacts` and encoded
     in the target `spec.md` (such as network isolation, strict rate/egress caps,
     or read-only credentials bounding exposure while active); and
  3. **Explicit `--revisit-by YYYY-MM-DD` expiry date and hard invalidation
     trigger** passed to `specctl.py decide --revisit-by YYYY-MM-DD` (and in
     the Tier-2 MADR `Revisit trigger` section), which `specctl.py verify`
     enforces deterministically via **`SP013` (`BLOCKING`)** once expired unless
     remediated or superseded.

### 3. Enrich Tier-2 MADR & Convene Council (Tier 2 Only)

When `--tier 2` is selected:

1. Complete `docs/decisions/DEC-NNNN-<slug>.md` per the technical-writing
   guidance (`--profile decision`) and the diagram guidance (Mermaid,
   Graphviz): answer-first summary, solution-free context with labeled
   numbers, framed comparison table (`<= 5` columns, `<= 15` words/cell) with
   `"No change"`, explicit disqualifier per rejected option, and measurable
   Confirmation + Revisit trigger. Replace the stub's `Primary constraint` and
   `Reversal cost` lines: `resolve --status accepted` refuses a DEC whose log
   entry or MADR still holds template text.
2. Lint the MADR file directly in a standalone call:
   ```bash
   <tech-docs-dir>/scripts/doc_lint.py --profile decision docs/decisions/DEC-NNNN-<slug>.md
   ```
3. Spawn two parallel review subagents (`<= 3` reconciliation rounds):
   * **Critic:** Audits consistency with `GLOSSARY.md` and active `DEC`/`SPEC`
     files, verifies claim labels, attacks strawman options, and checks
     falsifiable Confirmation.
   * **Advocate:** Challenges reversal cost — does `"No change"` or a simpler
     in-memory/OS-file option satisfy the drivers?
4. If the council has not converged after 3 rounds, mark the DEC blocked,
   record the dispute under the MADR's `## Related artifacts`, and present both
   sides to the user:
   ```bash
   <specs-dir>/scripts/specctl.py resolve DEC-NNNN --status blocked --root .
   ```

### 4. Re-Align Impacted Living Specifications

1. Draft the spec changes beside the proposed DEC, so the user reviews both
   together. Rewrite affected `REQ-*`, `INV-*`, `ASM-*`, failure tables, and
   `governed-by: [DEC-NNNN]` across every impacted `spec.md` (and `design.md`)
   **in clean present tense** — removing superseded requirements cleanly rather
   than leaving changelog prose.
2. If the pivot opens new downstream design forks, switch to **Grill Mode**
   ([grill.md](grill.md), Mode C) to settle the frontier first. Otherwise lint
   each updated spec via `doc_lint.py`.
3. Inspect the full code/model/DAG impact cone:
   ```bash
   <specs-dir>/scripts/specctl.py impact DEC-NNNN --root . --json
   ```

### 5. Human Approval, Acceptance & Re-Queue

1. Present `DEC-NNNN`, the re-aligned capability specs, and the
   `suspect_on_accept` list of specs, DAG tasks, and citing test (or legacy
   `Governing:`) sites.
2. Once the human approves the decision and the updated specs (in chat or via
   [decision-desk.md](decision-desk.md) when an external decision desk is
   active), accept the DEC. Acceptance applies its `Supersedes:` list, marks
   the impacted specs and DAG nodes `suspect`, and prints the one `ack` that
   approves the re-aligned specs and re-queues the suspect nodes:

```bash
<specs-dir>/scripts/specctl.py resolve DEC-NNNN --status accepted --root .
```

   When the answer came from the desk, add `--desk-item Q<n>`: `resolve` checks
   that question's answer and records it. On a bound desk, a Tier 2 acceptance
   needs it, and only the operator's own answer, given on the desk or relayed
   from chat, accepts it.

```bash
<specs-dir>/scripts/specctl.py ack SPEC-0001 SPEC-0002 T-001 --promote-status approved --root .
```

   `ack` checks every listed spec before it writes anything. It refuses a spec
   that still holds template text or `TBD`/`[Open: ...]` markers, or one
   governed by a DEC the user has not accepted. Re-queued nodes return to
   `pending`, and the spec-driven development inner loop re-runs each one:
   `transition <id> in_progress`, then `transition <id> done --run-gates`.
   `transition` cannot resume a `suspect` node itself; only `ack` re-queues it.
   A re-approved spec whose nodes are all still `done` or `skipped` and whose
   items are still covered (for example after a decision that touched only an
   `ASM-*`) returns to `implemented` in the same `ack`.

   The cascade records on each node the DEC, the node's own items it changed,
   and the node's status at that moment. The node's handoff opens with that
   record, for example "Re-queued by DEC-0007, which changed REQ-iss-0003".
   Two `ack` options keep re-alignment small:

   * **`--delta`:** A node that was `done` stays `done`. `ack` adds one
     `pending` delta node per such node, governing only the changed items,
     with the same targets. Unfinished nodes that waited for the original
     now wait for the delta too. Use it when the finished work mostly stands.
   * **Replanning:** `ack` lists every `REQ`/`INV` of an approved spec that
     no DAG node governs, with a ready `dag-add` command per spec. `status`
     routes there until the items have nodes. Add `--targets` before you run
     the command.
3. If the human rejects the decision, run `specctl.py resolve DEC-NNNN --status
   rejected --root .` and revert the drafted spec edits with git. Nothing was
   marked `suspect`, so there is nothing to `ack`.
4. Hand off to the **inner loop** to re-verify formal models and code until
   `specctl.py verify --strict` reaches `0` findings.

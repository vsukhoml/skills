# Step 1: Work Breakdown DAG Decomposition

Load this when `status` routes to decomposition (Step 1) or lists unplanned
`REQ`/`INV` items.

Decompose `SPEC-0000` (prioritizing **Milestone 0 `m0` walking-skeleton CUJs**
via `--milestone m0 --priority 0`) or approved `SPEC-NNNN` specs into typed
nodes in `docs/dag.jsonl` (`specctl.py dag-add`) without demanding leaf specs
for every future feature upfront. Table 1 lists the node kinds:

| Kind (`ID`) | Role & Ordering | Completion Gate |
| --- | --- | --- |
| **`spike` (`K-NNN`)** | Time-boxed **Track 0** empirical probe in `spikes/<id>/` validating an `ASM-*`, SDK/hardware quirk, or perf bound (runnable while `SPEC` is still `draft`). Add the node only when other nodes wait on its result; otherwise just run the probe | `node.verify_cmd` (if set) + measured finding logged in `DEC`/`SPEC`; excluded from `gates.json` & `SP007`/`SP008` |
| **`spec` (`S-NNN`)** | Draft and grill a follow-up low-level capability spec (the spec-driven development outer loop's Grill Mode) once parent seams settle | `SPEC-NNNN` `approved`, `doc_lint.py` clean, `ack`ed |
| **`formal` (`M-NNN`)** | **Mandatory pre-code gate** for `tier: formal` kernels (state machines, protocols, concurrency, tricky algorithms and data structures, relational rules, binary parsers); the formal-verification guidance matches the tool family to the failure mode | Formal-verification check matching the failure mode + saboteur mutation + `proof_gate.py --freeze` + MBT/golden export |
| **`brake` (`B-NNN`)** | Prepare worktree setup, `docs/gates.json`, AST/boundary/license checks, golden vectors, `docs/agents/gates/`, and `docs/agents/implementer.md` (sized to `lean` vs `hardened` track) | Passes on clean tree (`exit 0`); each **custom** check also **fails (`exit != 0`)** on a synthetic fault |
| **`code` (`T-NNN`)** | Cohesive vertical TDD slice (`~100–400` LOC, 1 PR-sized seam increment) with explicit `--targets`, `--milestone`, `--priority`, and `--verify-cmd` | Seam tests citing their `REQ`/`INV` IDs (plain-English rationale comments in production code, no spec/REQ IDs) + `transition T-NNN done --run-gates` (`exit 0`, fast profile) |
| **`review` (`R-NNN`)** | Track 2 capability or milestone closeout, blocked by all `code` slices in scope. Track 1 adds none: a multi-axis code review runs once on the PR | Cold-diff multi-axis code review + domain gates + full gate profile + `verify --strict` (`exit 0`) |

*Table 1: `SP009` blocks any `tier: formal` `code` node until its governing
`formal` (`M-NNN`) node reaches `done`. `next` orders ready nodes by
`--priority` then `--milestone` so `m0` walking-skeleton slices ship first.
Omit `--id` on `dag-add` so `specctl.py` auto-generates a concise, readable
suffixed ID (`<PREFIX>-<NNN>-<slug>`, `<= 32` chars, e.g. `T-004-quote-check`,
`R-001-desk-core`, `M-002-issues-model`), or pass an explicit suffixed `--id`.
When omitting `--id` across a chain of new nodes, wire downstream edges via
`--blocks <ID>` or read the created `id` from `dag-add --json` before passing
it to `--blocked-by` or `claim` — never guess the auto-generated suffix.*

**Decompose and formally model only the active milestone:** Keep `dag.jsonl`
focused on the milestone currently shipping (`m0`, then `m1`, ...). Do not build
and freeze `formal` (`M-NNN`) models for future capabilities upfront before
earlier milestones merge and prove their seams; leave downstream capabilities as
coarse `S-NNN` nodes or unexpanded specs until the preceding milestone closes.

**Schedule every required test layer:** Unit/seam tests live inside each `code`
slice, and any capability touching persistence, DBs, IPC/sockets, subprocesses,
auth, or CLI/HTTP entry points must also include explicit integration/fault/
concurrency coverage and an unmodified shipped-default end-to-end smoke check
(inside the boundary slice or as a dedicated integration slice before `R-NNN`),
matching the coverage level (`none`, `function`, `line`, or `branch`) specified
in `SPEC-0000` / `DEC-0001`.

**Unlock parallel waves (avoid linear snakes & coarse targets):** Split small
interface/seam slices first so they unblock `2–4` parallel leaf slices, and
keep cross-package CLI/wiring slices at the end instead of chaining every node
linearly. Use file-level `--targets` when multiple slices share a package;
`plan-check` warns on nodes claiming `4+` whole-package directories or on
near-linear pending code chains.

Work invalidated by an accepted `DEC-NNNN` is re-done on its original node:
acceptance marks the node `suspect`, and `ack` re-queues it as `pending`.
`ack --delta` instead keeps a finished node `done` and adds a delta node for the
changed items. There is no separate `realign` kind: a `kind: realign` node in
an older `dag.jsonl` loads as `code`.

**Acceptance criteria live in the spec, not the DAG:** a node is accepted when
the `Verification` clauses of its `--gov` `REQ`/`INV` IDs hold and its
`--verify-cmd` exits `0`. When a slice needs a criterion the spec lacks, add the
`REQ` through the outer loop first. Record every one-way step (destructive
migration, wire/format change, auth/crypto boundary, data deletion) on its
node with `dag-add --id <ID> --update --note "One-way: <step and rollback cost>"`.

A Track 1 change that fits one slice gets one `code` node and goes straight to
Step 2C: no decomposition, plan check, or critic. A Track 1 slice plan the user
approved together with the spec needs no second confirmation; confirm the wave
only for Track 2 or a plan of `5+` nodes. Track 1 adds no `review` node, so the
spec's last `code` slice runs the `full` gate profile by itself: wire `test`
commands in `docs/gates.json` even for a one-slice change.

For larger plans, run the deterministic plan check and fix every gap it lists
(a `REQ`/`INV` that no node governs, a `code` node without `--targets`, or a
`tier: formal` spec without a `formal` node). Amend an existing node with
`dag-add --id <ID> --update` plus the missing `--gov` or `--targets`; a node
whose `--gov` names a whole spec governs all its items. Its handoff lists them
all only when the node names none of that spec's items: next to named items,
the spec ID just says which spec governs. `verify` already rejects cycles
(`SP003`):

```bash
<specs-dir>/scripts/specctl.py plan-check --root .
```

Spawn a fresh **critic** subagent only for plans of `5+` nodes or any `Track 2:
Hardened` milestone, and only for what the check cannot judge: slice sizing,
`m0`/foundation blockers first, one-way-door notes, and `GLOSSARY.md` terms
(zero `Avoid:` synonyms). Fix findings in `<= 3` rounds before coding.

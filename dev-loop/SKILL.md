---
name: dev-loop
description: >-
  Spec-driven development (SDD) inner loop: worktrees, guardrail gates, Work
  Breakdown DAG, formal models first, TDD slices. Use when building from
  approved specs (automatically bootstraps missing or unapproved specs via the
  SDD outer loop first). For standalone spec writing without coding, use the
  SDD outer loop.
last_updated: 2026-12-12
---

# Specification-Driven Development Loop (`dev-loop`)

Turns approved specs into a git-backed Work Breakdown DAG (`docs/dag.jsonl`)
and delivers it node by node. Formal models come before tricky code, every node
passes deterministic gates, and contradictions go back to the spec-driven
development outer loop. This file holds the loop every session runs. Each
stage's detail lives in one reference, which Table 1 names. Load it only when
`status` routes there.

## Run Scripts Directly

Run each bundled script by its literal resolved path as `argv[0]`, without
prepending `python3`, `bash`, `VAR=val`, or a shell variable (`$SKILL_DIR`).
`<specs-dir>` is the resolved `specs` skill directory.

## Laws

1. **Frozen spec:** Approved specs, frozen models (`.fv-frozen.json`), golden
   fixtures (`tests/golden/`), and `docs/gates.json` are law. Never weaken a
   `REQ`/`INV`, lower a coverage floor, suppress a linter error, alter a golden
   oracle, or add a `proof_gate` waiver to make work pass.
2. **Evidence first:** A disproved `INV-*`, a falsified `ASM-*`, unclear
   externally observable behavior, or a slice that fails 3 times goes `blocked`
   and back to the outer loop. Only a strictly non-observable mechanical
   clarification is logged as an accepted DEC without pausing
   ([contradictions.md](references/contradictions.md)).
3. **Coordinator-only ledger:** `docs/dag.jsonl` changes only on the
   integration branch: by the coordinator (`claim`, `transition`), or by the
   outer loop (`decide`, `resolve`, `ack`) while no slice is mid-flight. A
   slice touches only its node's `--targets`, and `slice-check` rejects more.

## Session Loop

Start every session here:

```bash
<specs-dir>/scripts/specctl.py status --root . --json
```

It reports the stage, the repo readiness the next step needs, BLOCKING
findings, decisions awaiting the user, and `next`: the owning skill, the
action, and the command. Do what `next` says, and load only the reference Table
1 names for its step:

| `next` routes to | Load |
| --- | --- |
| `uninitialized`, `outer`, or missing/unapproved specs (`next.skill == "specs"`) | The `specs` skill (`SKILL.md` + its `lean.md` fast lane for Track 1, else `explore.md` / `grill.md`) to bootstrap specs to approval, then resume here |
| A repo stage that is not ready | [worktrees-and-repo-prep.md](references/worktrees-and-repo-prep.md) |
| A `suspect` spec or node, or a DEC awaiting the user | The outer loop's Decide Mode or Grill Mode C (decision log, contradiction re-alignment) |
| Decomposition (Step 1) or unplanned `REQ`/`INV` items | [decompose.md](references/decompose.md) |
| A `formal` or `brake` node (Step 2A/2B) | [formal-and-brake.md](references/formal-and-brake.md) |
| A code wave (Step 2C) | This file, plus [worktrees-and-repo-prep.md](references/worktrees-and-repo-prep.md) §5 for worktrees |
| A finished capability (Step 2D) or a security fix (Step 2E) | [closeout.md](references/closeout.md) |
| A contradiction or clarification (Step 3) | [contradictions.md](references/contradictions.md) |

*Table 1: Each step loads one reference, so context holds only the stage in
play.*

**Bootstrapping missing specs or harness pieces:** Never bounce the user to
another command when `/dev-loop` is invoked on a repo with missing or draft
specs. If `status` reports `uninitialized`, `outer`, or an unapproved spec (or
the user asks to build a capability not yet specified), load the `specs` skill
directly: initialize the docs spine (`specctl.py init`), run brownfield Explore
Mode B first if source files already exist (otherwise its Track 1 fast lane,
or greenfield Grill Mode A for Track 2), take the drafted spec(s) and `DEC-NNNN` through `specs`'s single
approval checkpoint, record approval (`ack` / `resolve`), and continue straight
into `dev-loop` (`decompose` -> `formal`/`brake` -> `code` waves). If approved
specs already exist and only `docs/dag.jsonl`, `docs/gates.json`,
`docs/agents/implementer.md`, or the `slice-implementer` agent definition is
missing, bootstrap those directly via Step 1 and Step 2B without extra
round-trips.

**Interruption & crash recovery:** If a fresh session resumes after CTRL+C,
network drop, sleep, or killed subagents and `status --json` shows existing
`claims`, `stale_claims`, or `readiness.warnings`, recover before claiming new
work (never blindly discard passing work with `git reset --hard`):

1. **Abort interrupted git operations:** Clear any `interrupted git rebase` or
   `merge` warning in the integration checkout or `.worktrees/<ID>` (`git
   rebase --abort` / `git merge --abort`).
2. **Triage each `in_progress` node** via `git status --short` and `git worktree
   list`:
   * *Already merged into `HEAD` (interrupted mid-`land`):* Run `specctl.py
     transition <ID> done --run-gates --root .`, then remove `.worktrees/<ID>`
     and `git branch -d slice/<ID>`.
   * *Clean worktree with commits ahead of `HEAD`:* Run `land <ID> --dry-run`;
     if ready, land directly without re-running the worker.
   * *Partial commits or uncommitted edits in `.worktrees/<ID>`:* Never run
     unbounded tests on uncommitted drafts during triage—an unfinished RED test
     or infinite loop may be what OOM-killed the prior session. Inspect drafts by
     reading files (or test only with a short timeout and memory cap), then
     dispatch a fresh `slice-implementer` in that worktree (or clean broken
     untracked drafts with `git clean -fd` when `0` commits exist).
   * *Empty/unstarted worktree or dead claim:* Remove `.worktrees/<ID>` and
     `slice/<ID>`, run `transition <ID> pending --note "recovered interrupted
     claim" --root .` (releasing any desk claim), and re-claim cleanly.
   * *Interrupted in-place work (dirty integration checkout, e.g. mid-`R-NNN`):*
     Inspect `git diff`, run tests on what already exists, and finish/commit
     before cutting new worktrees.
3. **Prune leftovers:** Clean any orphaned worktrees/branches flagged by
   `readiness.warnings` (`git worktree remove`, `git branch -d`, `git worktree
   prune`), then resume the normal loop.

## Step 2C: Code Waves

Claim a node before working on it. `claim [ID ...]` orders ready nodes by
priority, milestone, and **critical-path depth** (longest downstream chain
first), picks nodes whose `--targets` overlap neither each other nor active
claims, and honors any `max_parallel_slices` WIP cap in `docs/gates.json`.
`transition <ID> in_progress` skips that check, so use it only for a node you
know is free. With `HELMDESK_AGENT` set, `claim` also claims each node on the
desk (see the outer loop's helmdesk decision-desk adapter guidance).

* **Claim & WIP Cap:**
  * *`1–2` ready nodes in one capability:* Run small slices serially in place
    (`claim --kind code --handoff` -> implement -> `transition <ID> done
    --run-gates`), then re-run `status --root . --json`. After `2–3` in-place
    slices (or for heavy slices), delegate via `claim --create-worktrees --json`
    + `slice-implementer` + `land` so diffs stay out of coordinator context.
  * *`3+` disjoint ready nodes, or cross-capability waves:* Claim and provision
    worktrees in one call (`claim --wave --kind code --create-worktrees --json`,
    [worktrees-and-repo-prep.md](references/worktrees-and-repo-prep.md) §5; cap
    concurrency via `max_parallel_slices` in `docs/gates.json`, typically `3–4`).
  * *Sandbox git writes:* When `.git` is read-only in the sandbox, run
    git-mutating calls (`claim --create-worktrees`, `land`, `git worktree`,
    `git commit`) with git-write permission on the first try.
* **Dispatch & Model Tiering:** Spawn one `slice-implementer` per claimed node
  (installed per §6 from [assets/slice-implementer.md](assets/slice-implementer.md)
  or [assets/slice-implementer.agy.md](assets/slice-implementer.agy.md)) with the
  node's `prompt` as its whole prompt — add nothing to it. Use a **heavy model**
  for planning, detailed design, trade-off resolution, formal models (`M-NNN`),
  security boundaries, and final/specialist reviews; request a **mid-tier
  workhorse model** (e.g., `model: "sonnet"` in Claude Code or `Model: "flash"`
  in AGY, at `medium` effort where configurable) for well-specified routine
  `code` slices (even when `tier: formal` because `M-NNN` is frozen) and
  first-pass reviews. Never route multi-turn `code` slices down to ultra-weak
  Haiku-class models (their extra retries and cache reads cost more than a
  workhorse model); reserve tiny/fast models strictly for single-shot
  classification or routing. Escalate failing slices monotonically to a heavy
  model after `1–2` failed gate cycles, and never step down model or top-level
  effort mid-session (each top-level switch rewrites the cached conversation).
* **Watchdog & Mid-Flight Steering:** Where your harness supports one-shot
  watchdog timers (e.g., AGY `schedule` with `DurationSeconds: 600`,
  `TimerCondition: "any"`), set one `10`-minute watchdog before ending your turn
  to wait on background subagents if none is active; never schedule duplicate
  active watchdogs. When checking on a slow worker, inspect its worktree and
  progress, **steer drifting workers mid-flight** via a 2-sentence message
  (`SendMessage` / `send_message`) instead of killing good work, or terminate
  and escalate if oscillating. Prefer `SendMessage` / `send_message` only for
  quick (`< 5` min) mid-flight steering or hardening while the subagent's prompt
  cache is warm; after a longer (`> 5` min) human-decision pause—especially if
  the worker escalated before writing code—spawn a **fresh** worker on the
  existing worktree branch instead of rewriting a cold `150K+` context.
* **Outcome Routing (line 2 `Outcome:`):**
  * **`READY`:** Read the reply's item lines first: an item it says no test
    proves sends the slice back instead. Otherwise land in one call (`land
    <ID> --root .`, which rebases, runs `slice-check --run-gates`,
    fast-forward merges, transitions `done`, and cleans up the
    worktree/branch); inspect readiness with `land <ID> --dry-run` or
    `slice-check` instead of guessing from `git diff --shortstat`.
  * **`SPLIT`:** Land or preserve bounded green commits (never `git reset
    --hard`), split the remainder via `dag-add` (omit `--id` so new nodes get
    readable suffixed IDs, and use `--blocks <ID>` or read the printed/JSON `id`
    before referencing it in `--blocked-by` or `claim`—never guess the
    auto-generated suffix; narrow `--gov` on `--update` alongside `--note` so
    the next handoff reflects the split boundary) + `plan-check`, and keep going.
  * **`ESCALATE_SPEC`:** Follow [contradictions.md](references/contradictions.md)
    (strictly non-observable clarification — including internal spec-prose typos
    already unambiguously resolved by the normative clause and frozen formal
    model — logged via `decide --trigger clarification` and fixed immediately
    rather than parked in a DAG note; otherwise blind-critic ->
    `blocked --disputed <IDs>`).
  * **`ESCALATE_SCOPE`:** Wait for the holding slice to land, widen/re-sequence
    via `dag-add`, or escalate the contested claim on `helmdesk`.
  * **`ESCALATE_STUCK`:** Re-dispatch light-model failures to a **heavy model**
    with only the worktree, `brief --handoff`, and a compact **verbatim**
    failure digest (exact failing command/error lines and `file:line` quotes,
    never raw transcripts or speculative root-cause narratives that trigger
    herding onto wrong hypotheses); after a heavy-model failure or 3 strikes,
    move the node to `blocked` (or `helmdesk escalate`). Leaf workers
    (`slice-implementer`, reviewers) run at strict delegation depth `1` and
    never spawn nested subagents.
  If your harness keeps finished subagents alive in a pool (e.g., AGY
  `manage_subagents` `kill` on the completed `conversationId`; Claude Code
  background `Agent` runs auto-exit on `SubagentHandback`), terminate each
  completed worker after landing its `READY` slice or finishing with a
  non-resumed `SPLIT` / `ESCALATE_*` so long autonomous runs do not accumulate
  idle subagents. Write every user-facing `ESCALATE_*` message as the
  escalation brief in [contradictions.md](references/contradictions.md)
  (plain-English problem, IDs expanded inline, 2–3 options with pros and cons,
  one `(Recommended)`). Claim again as slots free up.

**Ask without stopping the run:** Keep looping across waves via `specctl.py
status --root . --json` while ready work remains. A question for the user (an
open decision, a `blocked` node, an `ESCALATE_*` brief) holds back only the
nodes it touches. Before asking, land every `READY` slice, then keep claiming
the ready nodes it does not govern (`status` lists that wave ahead of blocked
nodes). Ask once nothing else can move, a user-set scope limit is reached, or
the DAG is done: every pending question in one message, the one holding back
the most work first, each written as the escalation brief. Never guess an
answer to keep going; the node stays `blocked` until it comes. Ask first, and
right away, only before an irreversible or externally visible step: a push, a
publish, deleting work, or anything that needs credentials or payment.

**Record standing instructions before acting on them:** Chat is lost at
`/clear` and never reaches implementers; the decision log and DAG notes reach
every later session and handoff. When the user adds a constraint mid-run:

* *It changes what gets built* (behavior, scope, a "never do X" rule): log it
  through the outer loop's Decide Mode (`--trigger requirement-change` or
  `scope-cut`; the user's own words are their confirmation) and re-align the
  spec text it changes.
* *It concerns particular nodes* (approach, order, files to avoid): append it
  to each, quoting the user: `dag-add --id <ID> --update --note "User: <their
  words>" --root .`. The latest note reaches the handoff whole; a worker
  already running also needs the message sent to it.
* *It only steers how you run the loop* (when to stop, what to report): follow
  it, and list it under "Standing instructions" whenever you stop, so a new
  session can be given it again.

**Cache stability and context hygiene:** Never halt an autonomous run just to
suggest `/compact`: `slice-implementer` subagents always start with fresh
contexts and the runtime auto-compacts when needed. Mention
`/compact` only when already stopping for a blocker, decision, or finished
user-requested milestone. Protect the prompt cache across long sessions: **never
edit always-loaded instruction files** (`AGENTS.md`, `CLAUDE.md`, or
`docs/agents/implementer.md`) mid-wave (each edit invalidates the system-prompt
prefix and rewrites `100K+` cached tokens on every resumed turn — defer updates
to `R-NNN` closeout right before a session boundary or `/compact`), never
re-read a skill or doc already in the active context, and read `<= 400`-line
source files whole instead of paging through partial summaries. When reporting
progress, checklists, or summaries to the user, always pair any bare ID
(`T-041`, `R-001`, `SPEC-0002`, `DEC-0008`) with a short plain-English title —
never refer to nodes by opaque IDs alone.

A `slice-check` `BLOCKING` item sends the slice back. It names one of these:

* a file another slice holds, or the spec spine;
* a failed gate, an unapproved escalation (`escalate.*`), or an anti-cheat
  violation (newly added lint/type/arch/SAST suppression, skipped test, deleted
  test, or production test-mode branch);
* a stale slice: its node is `suspect`, `blocked`, `done`, or `skipped`, or
  every commit predates the decision that re-queued it.

Warnings are your call. When `claim` notes that `slice/<ID>` already exists,
rebase and rework the old branch, or drop it with `git branch -D`. When a slice
needs splitting, move the node back to `pending` (or land its first bounded
commit), split the rest with `dag-add`, run `specctl.py plan-check --root .` to
catch coarse targets or linear chains, and claim again. Never discard
already-passing commits via `git reset --hard` when splitting — preserve or
cherry-pick them onto the follow-up `slice/<ID>` branch instead of
re-implementing them from scratch.

The handoff carries the contract, scope, done criteria, gate commands, and
reply format. Distilled stack rules live in `docs/agents/implementer.md` (plus
path-scoped `docs/agents/implementer/<stack>.md` files with `triggers:` globs
for polyglot repos), which a `brake` node writes once from the stack's coding
standards (plus any UI/web trigger lines); `specctl.py` matches them to each
slice's `--targets`, and slices load specialist skills (`coding` topic guides,
`ui`, `web-hardening`, `api-design`) only when a trigger fires. Until it exists,
the handoff names `tdd` plus the project's coding standards for the stack.

```bash
<specs-dir>/scripts/specctl.py transition T-NNN done --run-gates --root .
```

`--run-gates` exits `1` when `docs/gates.json` has no commands for the node's
profile, because an empty gate proves nothing. Wire them in a `brake` node.
Only when the user accepts finishing without them, add `--allow-empty-gates`,
which records the exemption. The `full` profile runs the `fast` stage too. A
spec's last open `code` slice runs `full` when no `review` node closes the
spec, since nothing else would run its whole test suite; `land` and
`transition` pick that profile themselves. When the last node a spec governs
finishes, `transition` marks the spec `implemented` if every item is covered.

## Escalate, Never Work Around

When the spec is wrong, unclear, unspecified, or blocks a slice, never guess
observable behavior, commit a workaround, add test-mode hacks, or weaken a
check. Follow [contradictions.md](references/contradictions.md): log a strictly
non-observable mechanical clarification only when external behavior is
unaffected; otherwise move the node to `blocked --disputed <IDs>` and send the
escalation brief that reference defines.

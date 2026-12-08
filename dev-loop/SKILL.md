---
name: dev-loop
description: >-
  Spec-driven development (SDD) inner loop: worktrees, guardrail gates, Work
  Breakdown DAG, formal models first, TDD slices. Use when coding from
  approved specs. Not for writing specs (use the SDD outer loop).
last_updated: 2026-12-07
---

# Specification-Driven Development Loop (`dev-loop`)

Turns approved specs into a git-backed Work Breakdown DAG (`docs/dag.jsonl`)
and delivers it node by node. Formal models come before tricky code, every node
passes deterministic gates, and contradictions go back to the spec-driven
development outer loop. This file holds the loop every session runs. Each
stage's detail lives in one reference, which Table 1 names. Load it only when
`status` routes there.

## Run Scripts Directly

Run each bundled script by its literal resolved path as `argv[0]`. Never
prepend `python3`, `bash`, `VAR=val`, or a shell variable (`$SKILL_DIR`), and
never chain with `cd &&`, `&&`, `||`, `;`, `|`, or redirections. `<specs-dir>`
is the resolved `specs` skill directory. Issue independent read-only queries as
parallel calls.

## Laws

1. **Frozen spec:** Approved specs, frozen models (`.fv-frozen.json`), golden
   fixtures (`tests/golden/`), and `docs/gates.json` are law. Never weaken a
   `REQ`/`INV`, lower a coverage floor, suppress a linter error, alter a golden
   oracle, or add a `proof_gate` waiver to make work pass.
2. **Evidence first:** A disproved `INV-*`, a falsified `ASM-*`, or a slice that
   fails 3 times goes `blocked` and back to the outer loop. A clarification
   that weakens nothing is logged as an accepted DEC, and the wave continues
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
| A repo stage that is not ready | [worktrees-and-repo-prep.md](references/worktrees-and-repo-prep.md) |
| A `suspect` spec or node, or a DEC awaiting the user | The outer loop's Decide Mode or Grill Mode C (decision log, contradiction re-alignment) |
| Decomposition (Step 1) or unplanned `REQ`/`INV` items | [decompose.md](references/decompose.md) |
| A `formal` or `brake` node (Step 2A/2B) | [formal-and-brake.md](references/formal-and-brake.md) |
| A code wave (Step 2C) | This file, plus [worktrees-and-repo-prep.md](references/worktrees-and-repo-prep.md) §5 for worktrees |
| A finished capability (Step 2D) or a security fix (Step 2E) | [closeout.md](references/closeout.md) |
| A contradiction or clarification (Step 3) | [contradictions.md](references/contradictions.md) |

*Table 1: Each step loads one reference, so context holds only the stage in
play.*

## Step 2C: Code Waves

Claim a node before working on it. `claim` takes ready nodes whose `--targets`
overlap neither each other nor any in-progress node, and a node holds its claim
until it leaves `in_progress`. `transition <ID> in_progress` skips that check,
so use it only for a node you know is free. With `HELMDESK_AGENT` set, `claim`
also claims each node on the desk, as the outer loop's helmdesk decision-desk
adapter guidance (desk claims and answers) describes.

* **`1–2` ready nodes in one capability:** Run them serially in place on the
  integration branch: `claim --kind code --handoff`, implement to the printed
  handoff, `transition <ID> done --run-gates`, repeat.
* **`3+` disjoint ready nodes, or nodes in different capabilities:** Claim with
  `claim --wave --kind code --json` and cut one worktree per node from the
  claim's `base` ([worktrees-and-repo-prep.md](references/worktrees-and-repo-prep.md)
  §5). Spawn one `slice-implementer` subagent per node, installed per §6 from
  [assets/slice-implementer.md](assets/slice-implementer.md) for Claude Code or
  [assets/slice-implementer.agy.md](assets/slice-implementer.agy.md) for
  Antigravity, with the node's `prompt` as its whole prompt. The prompt
  names the worktree and the `brief --handoff` command that prints the task.
  Add nothing to it. For each returned slice: rebase it, run `slice-check
  --run-gates` so the gates test the exact commit that merges, fast-forward,
  and run `transition <ID> done --run-gates`. Claim again as slots free up.

A `slice-check` `BLOCKING` item sends the slice back. It names one of these:

* a file another slice holds, or the spec spine;
* a failed gate, or an escalation the user has not approved;
* a stale slice: its node is `suspect`, `blocked`, `done`, or `skipped`, or
  every commit predates the decision that re-queued it.

Warnings are your call. When `claim` notes that `slice/<ID>` already exists,
rebase and rework the old branch, or drop it with `git branch -D`. When an
implementer proposes a split instead of commits, move the node back to
`pending`, split it with `dag-add`, and claim again.

The handoff carries the contract, scope, done criteria, gate commands, and
reply format. Stack rules live in `docs/agents/implementer.md`, which a `brake`
node writes. Until it exists, the handoff names `tdd` plus the project's
coding standards for the stack. Tests name the `REQ`/`INV` IDs they verify,
and on hardened specs public seams carry `// Governing: SPEC-XXXX, REQ-<cap>-YYYY` comments.

```bash
<specs-dir>/scripts/specctl.py transition T-NNN done --run-gates --root .
```

`--run-gates` exits `1` when `docs/gates.json` has no commands for the node's
profile, because an empty gate proves nothing. Wire them in a `brake` node.
Only when the user accepts finishing without them, add `--allow-empty-gates`,
which records the exemption. When the last node a spec governs finishes,
`transition` marks the spec `implemented` if every item is covered.

## Escalate, Never Work Around

When the spec is wrong, ambiguous, or blocks a slice, never commit a workaround
or a weakened check. Follow [contradictions.md](references/contradictions.md):
log a clarification that weakens nothing and continue, or move the node to
`blocked --disputed <IDs>` and route it to the outer loop.

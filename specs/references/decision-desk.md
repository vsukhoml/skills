# Optional helmdesk Adapter (`specs` / Spec-Driven Inner Loop)

In an interactive chat, ask the user directly. Load this reference only when
`HELMDESK_AGENT` is set or the project's rules bind helmdesk. helmdesk is a desk
service. Agents post questions, issues, and review requests to it, and the
operator, desk rules, or a council of agents answers them.

Run `specctl.py` and `desk_contract.py` by their absolute paths, as `specs`
SKILL.md requires. Below, `<specs-dir>` is the resolved path of the `specs`
skill.

---

## 1. Who Owns What

Table 1 splits the work so that neither tool keeps a second copy of the other's
state.

| Concern | Owner | How the other side sees it |
| --- | --- | --- |
| Plan: DAG nodes, targets, status, gates | `specctl.py`, in `docs/dag.jsonl` on the integration branch | helmdesk imports each node as issue `dag:<ID>` |
| Runtime path claims across checkouts | helmdesk | `specctl.py claim` claims each pick on the desk |
| Answers to decision questions | The operator, on the desk | `specctl.py resolve --desk-item` records them |
| Suspect cascade, `ack`, gates, `done` | `specctl.py` | The desk reads the result from `docs/` |
| Escalations and councils | helmdesk | A blocked node's `disputed` IDs route the escalation |

*Table 1: Ownership between specctl and helmdesk.*

`claimed_by`, `claimed_at`, and `disputed` in `dag.jsonl` are mirrors. The desk
shows them on the `dag:<ID>` issue, but they grant no claim.

## 2. Rules Both Tools Share

helmdesk computes these the same way `specctl.py` does:

- **Targets:** a target is a relative glob. `*` matches within one segment and
  `**` matches zero or more segments. Every target also claims the subtree of
  each path it matches, so `src/auth` holds `src/auth/token.go` but not
  `src/authz`. A leading `./`, a trailing `/`, and `.` segments are dropped.
- **Untargeted nodes:** an untargeted node claims by kind (Table 2). These
  claims hold without helmdesk too.
- **Claim lifetime:** a node holds its claim only while it is `in_progress`.
  Any move out of `in_progress`, to `suspect` included, releases it.
- **Stage, wave, and coverage:** the lifecycle stage, the ready nodes, the
  active wave, and lean or hardened coverage follow `specctl.py status`.

Table 2 lists what an untargeted node claims while it is `in_progress`.

| Kind | Claim without `--targets` |
| --- | --- |
| `code`, `review` | `**`, the whole repo |
| `spec` | `docs/specs`, `docs/DECISIONS.md`, `docs/decisions` |
| `formal` | `docs/specs/*/models` |
| `brake` | `docs/gates.json` |
| `spike` | Nothing: it works in its own `spikes/` directory |

*Table 2: Untargeted claims cover the files each kind edits, so two spec or
brake nodes never run side by side.*

[`../assets/desk-contract.json`](../assets/desk-contract.json) records
`specctl.py`'s answers on fixed cases, and helmdesk vendors it for its contract
test. Every key under a workspace's `expect` is part of the contract. After
changing one of these rules, run `<specs-dir>/scripts/desk_contract.py --write`,
bump `contract_version`, and copy the new file into helmdesk. `specctl_test.py`
fails while the file is stale.

## 3. Asking the Operator (`specs`, Go-to-Market and Telemetry Guidance)

Never end a worker turn waiting on prose. Ask with a blocking call: Mode B gap
approvals, Grill Decision Briefs (up to 5 independent one-way forks), and Phase
4 confirmations.

```bash
helmdesk ask --wait --file question.json --json
```

`question.json` holds one question or a `{"questions": [...]}` batch:

```json
{"key": "grill:SPEC-0003:retention", "topic": "spec-grill", "title": "How long do we keep audit logs?",
 "about": "Brief: options, consequences, and the recommended default.",
 "options": [{"key": "a", "title": "30 days"}, {"key": "b", "title": "1 year"}], "hold": "all"}
```

A stable `key` lets a retried turn find its earlier question instead of asking
twice. Wait for the answer inside the turn:

- **Claude Code:** run with `Bash` `timeout: 3600000` and
  `run_in_background: false`.
- **Antigravity:** invoke `run_command` with `WaitMsBeforeAsync: 5000` and
  `NotificationTimeoutSeconds: 3600`. When it backgrounds, end the turn so
  Reactive Wakeup resumes on the answer; never poll `manage_task`.

## 4. Decision Answers

1. `specctl.py decide` records the decision as `proposed`.
2. Put it to the desk with `key` `dec:<DEC-ID>` and options `accept` and
   `reject`. Write the Decision Brief in `about`: the problem, the decision,
   the rejected options, the cost, and the MADR path for Tier 2.
3. When it is answered, record the answer:

   ```bash
   <specs-dir>/scripts/specctl.py resolve DEC-0007 --status accepted --desk-item Q12 --root .
   ```

   `resolve` reads `helmdesk show Q12 --json`. It refuses when the key is not
   `dec:DEC-0007`, when no answer exists yet, or when the answer is not the
   option `--status` names. It then appends a `Desk answer:` line naming the
   answer's producer to the decision entry, and cascades `suspect` as usual.

**Tier 2 needs the operator.** Only an answer whose producer is `operator` or
`relayed` accepts a Tier 2 decision. A council, rule, or advisor can brief or
reject one, but not accept it. While `HELMDESK_AGENT` is set, `resolve` refuses
to accept a Tier 2 decision without `--desk-item`.

A `relayed` answer is as trusted as an agent recording the user's chat answer
without a desk. Relay only the operator's own words, given in chat, with
`helmdesk relay`.

**Escalated slices.** When `slice-check` blocks a slice on a rule in the
`escalate` block of `gates.json` (or an anti-cheat check for a lint/type
suppression, skipped test, or deleted test), put the findings to the desk with
`key` `esc:<ID>` and options `approve` and `reject`. Once the operator answers,
record it:

```bash
<specs-dir>/scripts/specctl.py slice-check T-005 --base main --head slice/T-005 --approve-escalations "operator approved" --desk-item Q14 --root .
```

Only an `operator` or `relayed` answer approves. While `HELMDESK_AGENT` is set,
`--approve-escalations` refuses to run without `--desk-item`.

**Slice `Outcome:` routing on helmdesk.** Every `slice-implementer` reply
starts with `Node: <ID>` and `Outcome: <TOKEN>`. Map each outcome cleanly so
the operator only sees genuine escalations:

- **`READY`:** Run `specctl.py land <ID>` (policy/anti-cheat escalations route
  via `esc:<ID>` above).
- **`SPLIT`:** Land or preserve bounded commits and split the rest via `dag-add`
  — no operator interrupt.
- **`ESCALATE_SPEC`:** Strictly non-observable mechanical clarification only
  (never self-decide externally observable behavior), or
  `transition <ID> blocked --disputed <IDs>` -> `dec:<DEC-ID>` / `realign_spec`
  (council allowed for Tier 1; operator required for Tier 2).
- **`ESCALATE_SCOPE`:** Wait for the holding `dag:<ID>` claim to release, or
  run `helmdesk issue claim dag:<ID> --escalate` for an operator `issue_ruling`.
- **`ESCALATE_STUCK`:** If the slice ran on a light/worker model, re-dispatch
  to a heavy model first with the worktree + compact failure digest; after 3
  unprogressed strikes, call `helmdesk escalate` on `dag:<ID>` with a 1-line
  impasse summary for an operator `issue_ruling`.

**Escalation writing bar (all `ESCALATE_*` & `esc:<ID>` cards):** Optimize every
operator-facing message for fast human review — high signal-to-noise, plain
English, minimal cross-references or code names, every numeric/requirement/node
ID expanded concisely inline, and 2–3 concrete options with pros, cons, and a
`(Recommended)` default so the operator can decide without opening files.

## 5. Claiming and Finishing Slices (Inner Loop)

**One coordinator (the default).** The inner loop's main agent runs `claim` in
the integration checkout:

```bash
<specs-dir>/scripts/specctl.py claim --wave --kind code --root . --json
```

With `HELMDESK_AGENT` set, `claim` first reads every claim on the desk. It
skips nodes whose claims overlap them, except a desk claim on the node's own
`dag:<ID>`. It then claims each pick on the desk as `dag:<ID>`:

- If the desk refuses a node, `claim` skips that node and reports it under
  `refused`. Another agent might hold the node, or the desk might lack the issue.
- If `claim` cannot read the desk's claims, or the first desk claim fails,
  `claim` claims nothing and exits 2.
- If a later desk claim fails, `claim` keeps the claims made before it and
  reports why it stopped under `stopped`.
- If this helmdesk build has no `progress` command, `claim` warns and claims in
  `dag.jsonl` only.

The claim belongs to the agent name in `HELMDESK_AGENT`. Finish with
`specctl.py transition <ID> done --run-gates`. When `dag.jsonl` syncs, the desk
releases the claim and resolves the issue. Never run `helmdesk issue done` on a
`dag:` issue: the desk refuses it, since `specctl.py` runs the gates.

**Independent workers.** Agents in their own worktrees take work from the desk
instead:

1. The worker claims on the desk: `helmdesk issue claim dag:T-005 --json`.
2. It reads its brief with `specctl.py brief T-005 --handoff --root .` and never
   edits `dag.jsonl` (the inner loop's coordinator-only ledger law).
3. Before handing the branch over, it runs `specctl.py slice-check T-005 --base
   <base>`. That check also blocks files that other agents' desk claims hold.
4. The integrator merges, then runs `transition T-005 in_progress` and
   `transition T-005 done --run-gates` on the integration branch.

To give up a slice, the coordinator runs `transition <ID> pending`. An
independent worker runs `helmdesk issue release dag:<ID>`.

Does the project's desk setup install hooks per checkout? Then put that command
in `worktree_setup` in `docs/gates.json`, once the installed helmdesk build has
it. No slice worktree then runs without the hooks.

## 6. Escalations and Councils

When a slice proves a contradiction in the spec, record it on the node:

```bash
<specs-dir>/scripts/specctl.py transition T-005 blocked --disputed REQ-auth-0002 --note "TTL contradicts INV-auth-0001" --root .
```

`disputed` stays on the node while it is blocked, so the desk can route it to
the operator or a council. The fix comes back as a decision: `decide`, then a
desk answer, then `resolve`, which marks the impacted work `suspect` until
`ack`.

Councils fit three points: Tier 1 decision forks, review of a slice, and
triage of a disputed contradiction. A council never accepts a Tier 2 decision.

## 7. What specctl Calls

`specctl.py` uses only the three desk commands in Table 3, each with `--json`.
It reads a reply that is not a JSON object as a failure.

| Command | Caller | On failure |
| --- | --- | --- |
| `helmdesk progress` | `claim`, `brief --handoff`, `slice-check` | 2 with `unknown subcommand`: no path claims, so claim locally. A missing `claims` array or any other failure stops `claim`. The handoff and `slice-check` say the claims went unchecked. |
| `helmdesk issue claim dag:<ID>` | `claim`, once per pick | 4 or 5: skip the node. Any other failure stops `claim` and keeps earlier claims. |
| `helmdesk show <Q-id>` | `resolve --desk-item`, `slice-check --desk-item` | Any failure refuses the answer. |

*Table 3: Desk commands that specctl runs.*

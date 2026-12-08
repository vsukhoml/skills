# Stage-Aware Repository & Git Worktree Preparation (`dev-loop`)

Running parallel subagents in shared working trees corrupts `.git/index` and
`HEAD`, while naive `git worktree add` fails on unborn `HEAD`s, leaks duplicate
files into linters, or stalls reinstalling dependencies. Prepare repository
mechanics progressively at the exact stage that requires them.

Check readiness before advancing stages (direct execution, zero variables or chaining):

```bash
<specs-dir>/scripts/specctl.py repo-check --stage worktree --root . --json
```

---

## 1. Stage-by-Stage Readiness Matrix

Table 1 maps each SDD stage to the exact repository state it requires.

| Stage (`--stage`) | When Needed | Required Repository State | Why It Matters |
| --- | --- | --- | --- |
| **`outer`** | Spec-driven development outer loop: Grill / Decide | `git init -b main` + `docs/DECISIONS.md` + `SPEC-0000` | Version-controls decisions and capability contracts from Day 1. |
| **`formal`** | `dev-loop` `formal` (`M-NNN`) | Committed `HEAD` SHA + pinned prover config (`lean-toolchain`, etc.) | `.fv-frozen.json` must commit cleanly onto a real branch tip. |
| **`brake`** | `dev-loop` `brake` (`B-NNN`) | `.worktrees/` in `.gitignore` (`specctl.py init` adds it) + wired `docs/gates.json` commands | Stops linters, `pytest`, `specctl.py`, and `git status` from scanning `.worktrees/`. |
| **`worktree`** | `dev-loop` parallel `code` wave (the threshold is in `dev-loop` Step 2C) | Clean tracked tree (`git status --porcelain --untracked-files=no` empty, except `docs/dag.jsonl`) + `worktree_setup` | Prevents dirty integration edits from diverging across concurrent slice branches. Claims rewrite `dag.jsonl` on the integration branch only, so it may stay dirty. |

*Table 1: Small waves run in place after `brake`; worktrees are created only
for the parallel waves `dev-loop` Step 2C names, or when isolation is
requested.*

---

## 2. `.gitignore` & Tracked SDD Artifacts

During `outer` / `brake` setup, ensure `.gitignore` **ignores** transient
worktree and build directories and the generated views, while **tracking**
canonical SDD state. `specctl.py init` adds the first three lines below; add the
rest for your stack:

```gitignore
# Added by specctl.py init: dev-loop worktrees and the views specctl regenerates
.worktrees/
/docs/BACKLOG.md
/docs/specs/index.md

# Claude EnterWorktree checkouts & local caches (MUST ignore)
.claude/worktrees/
worktrees/
.coverage
coverage.xml
htmlcov/

# Keep tracked in Git (DO NOT ignore):
# docs/GLOSSARY.md, docs/DECISIONS.md, docs/specs/** (except index.md)
# docs/dag.jsonl, docs/gates.json, .fv-frozen.json
```

---

## 3. Fast, Offline-Safe Toolchains Inside Fresh Worktrees (`worktree_setup`)

A new `git worktree` contains **only tracked Git files** — untracked `.venv/`,
`node_modules/`, generated bindings, and local untracked agent hooks/settings
(such as `.claude/settings.local.json` and `.agents/hooks.json` installed via
`.git/info/exclude`) are absent. Configure `"worktree_setup"` in
`docs/gates.json` (including decision-desk hook setup per the outer loop's
helmdesk decision-desk adapter guidance when active) during the `brake` node so
subagents start in `< 2 s` without network downloads:

| Stack | Worktree Strategy (`worktree_setup` / Config) | Concurrency Caveat |
| --- | --- | --- |
| **Python (`uv`)** | `"uv sync --locked --offline"` (uses global hardlink/reflink cache) or read-only `VIRTUAL_ENV` pointing to root `.venv` when `pyproject.toml` is untouched | Create a private worktree `.venv` whenever the slice modifies `pyproject.toml` or `uv.lock`. |
| **Rust (`Cargo`)** | Share `~/.cargo` registry + `RUSTC_WRAPPER=sccache`, or set a shared `CARGO_TARGET_DIR` sequentially | Concurrent `cargo test` runs sharing one `CARGO_TARGET_DIR` contend on the `.cargo-lock` file; keep per-worktree `target/` when RAM/disk permits (`sccache` caches `.rlib`s). |
| **Go** | None required — `GOMODCACHE` and `GOCACHE` share safely across worktrees automatically | Pass `-count=1` only when intentionally bypassing test cache. |
| **Node / TS (`pnpm` / `bun`)** | `"pnpm install --frozen-lockfile --offline"` (instant hardlinks from content-addressed store) | Re-run codegen (`prisma`, `graphql`, `buf`) in `worktree_setup` if generated files are gitignored. |
| **C / C++ (`CMake` / `Ninja`)** | `"cmake -B build -G Ninja"` + `CMAKE_C_COMPILER_LAUNCHER=ccache` | Never point two worktrees at the same `build/` directory. |

*Table 2: Prove `worktree_setup` + the `commands.fast` gate succeed inside one test worktree
before fanning out `N` parallel subagents.*

---

## 4. Zero-Collision Test Isolation Across Concurrent Worktrees

Before running `2+` worktrees simultaneously on one host, verify tests obey
three isolation rules:

1. **Ephemeral network ports (`127.0.0.1:0`):** Never bind fixed ports (`:8080`,
   `:5432`) in tests — two worktrees running `gates.json` concurrently will
   fail spuriously with `EADDRINUSE`.
2. **Scoped temp paths (`tmp_path` / `t.TempDir()`):** Never write to fixed
   `/tmp/<app>.db` or `/tmp/socket` paths across runs.
3. **Coordinator-only ledger updates:** Implementer subagents in `.worktrees/`
   never edit the ledger files (`dev-loop` Core Law 3); the coordinator records
   each slice on the integration branch after merging it.

---

## 5. Parallel Worktree Wave Lifecycle

When `status` routes the wave to parallel worktrees (`dev-loop` Step 2C):

1. **Confirm readiness, then claim the wave:** Check that `repo-check --stage
   worktree` reports `ready`, then claim. The JSON names each node's `branch`,
   `worktree`, and `prompt`, and the `base` SHA to cut from:
   ```bash
   <specs-dir>/scripts/specctl.py claim --wave --kind code --root . --json
   ```
2. **Cut one worktree per node** from that literal `<BASE_SHA>` (paste the
   value; no shell `$BASE_SHA` variable), then run `worktree_setup` inside it:
   ```bash
   git worktree add .worktrees/T-001 -b slice/T-001 <BASE_SHA>
   ```
3. **Dispatch one `slice-implementer` subagent per node** with the node's
   `prompt` as its whole prompt. The prompt names the worktree and the
   `brief --handoff` command, run against the integration checkout, which
   prints the task. The handoff carries the contract, scope, gate commands,
   commit rules, reply format, and the commands that fetch more context, so
   the coordinator never reads or copies it. Add nothing but the
   `worktree_setup` command if the worktree still needs it. Never paste specs,
   `DECISIONS.md`, or the brief into the prompt. Install the implementer
   definition first (§6).
4. **Check, integrate, and record on the integration branch:**
   For each completed slice:
   * Rebase the slice onto the integration tip inside its worktree:
     ```bash
     git -C .worktrees/T-001 rebase main
     ```
   * From the integration checkout, check the slice and run its gates in the
     worktree. The gates run only in a clean worktree at `slice/T-001` that
     contains the integration tip. The tested commit is then the one that
     merges:
     ```bash
     <specs-dir>/scripts/specctl.py slice-check T-001 --base main --head slice/T-001 --run-gates --root .
     ```
     Exit `1` means a `BLOCKING` item: a file another slice holds, the spec
     spine, an escalation the user has not approved, a failed gate, or a
     stale slice. A slice is stale when its node is `suspect`, `blocked`,
     `done`, or `skipped`, or when every commit predates the decision that
     re-queued the node. Commit author times survive a rebase, so a rebase
     alone does not clear it.
   * Fast-forward the integration branch with `git merge --ff-only
     slice/T-001`.
   * Run `<specs-dir>/scripts/specctl.py transition T-001 done --run-gates --root .`
     on the integration branch. When HEAD is the commit `slice-check` tested,
     and nothing but `dag.jsonl` differs, it reuses that pass instead of
     running the gates again. Leaving `in_progress` ends the claim, in
     `dag.jsonl` and on a bound desk, so the next `claim` can take the files
     it held.

   `slice-check` keeps gate results and approvals in
   `.git/specctl/slices/<ID>.json`, outside every working tree. `transition`
   moves the counts onto the node, which `status` reports as first-pass yield.
5. **Mandatory cleanup (even on failure or 3-strike abort):** Remove the
   worktree in every case:
   ```bash
   git worktree remove .worktrees/T-001
   ```
   * **Merged slice:** delete the branch (`-d` refuses unmerged work):
     ```bash
     git branch -d slice/T-001
     ```
   * **Failed or aborted slice:** keep `slice/T-001` as evidence, cite it in the
     `transition T-001 blocked --note "..."` record, and delete it with
     `git branch -D slice/T-001` only after the escalation resolves.
   * **Re-queued slice:** when a decision made the node `suspect`, its old
     branch survives the next `claim`, which notes it and sets
     `branch_exists`. Resume it in a worktree cut from the branch
     (`git worktree add .worktrees/T-001 slice/T-001`, then rebase) when most
     of the work still stands. Otherwise delete it with `git branch -D` and cut
     a new one.

   Run `git worktree prune` if an interrupted session left stale metadata.

---

## 6. Implementer Definitions

Install the `slice-implementer` definition once per project, unedited:

* **Claude Code:** copy [slice-implementer.md](../assets/slice-implementer.md)
  to `.claude/agents/slice-implementer.md`.
* **Antigravity (`agy`):** copy
  [slice-implementer.agy.md](../assets/slice-implementer.agy.md) to
  `.agents/agents/slice-implementer.md`.

The implementer inherits the project's tools, MCP servers, hooks, `AGENTS.md`,
and skill list. It can then load project skills and coding, hardening, or API
guidance when the work calls for them. In Claude Code it also starts with `tdd`
loaded. The agy copy lists its tools, because agy gives a custom agent without
a `tools:` list no tool to edit files or run commands. Add any other tool the
project's work needs to that list.

After upgrading either CLI, check that the implementer still gets all of this.
To check an installed copy, add `--agent agy=.agents/agents/slice-implementer.md`:

```bash
<dev-loop-dir>/scripts/subagent_probe.py --model claude=sonnet
```

The script plants random markers in a throwaway workspace, then asks the
implementer which tools, skills, and markers it sees. Exit `1` names what it
lacks.

---

## 7. Optional Stop Cord (Claude Code)

A `SubagentStop` hook can send a slice implementer back when it stops with
uncommitted work or a failing `fast` gate profile, at most 3 times per slice. To
use it,
the user registers it once in the project's `.claude/settings.json`, with the
literal path of the `specs` skill:

```json
{"hooks": {"SubagentStop": [{"matcher": "slice-implementer", "hooks": [
  {"type": "command", "timeout": 900,
   "command": "<specs-dir>/scripts/specctl.py stop-cord"}]}]}}
```

The hook finds the slice in one of two ways. Its working directory names it when
that is a `slice/<ID>` worktree. Otherwise, the `Node: <ID>` line that starts
the implementer's reply names it. Either way, the hook runs gates only in a
registered worktree on `slice/<ID>`.

Each block counts as a failed gate run in the node's yield. If the hook cannot
read its input or the workspace, it lets the agent stop, since `slice-check
--run-gates` checks the slice again. Antigravity has no subagent stop hook, so
there `slice-check --run-gates` is the only check.

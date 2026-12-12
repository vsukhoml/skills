# Workspace Agent Rules (`skills`)

Follow these command-hygiene and script-authoring rules whenever editing or verifying skills in this repository so agent runs never trigger avoidable permission prompts or dirty the working tree:

1. **Bundled scripts (`*/scripts/*.py` and `*/scripts/*.sh`):**
   - Every Python script must start with `#!/usr/bin/env -S python3 -P -B` (`-P` isolates `sys.path`; `-B` suppresses `__pycache__/*.pyc` creation) and carry `0755` (`chmod +x`) mode.
   - Every shell script must start with `#!/usr/bin/env bash` (or `#!/bin/sh` for strictly POSIX drop-in assets) and carry `0755` (`chmod +x`) mode.
   - Invoke bundled scripts **directly by their literal resolved absolute path** as `argv[0]` — **never** prepend `python3`, `/usr/bin/python3`, `bash`, `sh`, or `VAR=val` / `$VAR` variables.

2. **Zero prompt-triggering shell commands during maintenance & verification:**
   - **Never** invoke `bash` (including `bash -n`), `sh`, or `python3` directly via `run_command`; use `shellcheck` for shell static analysis when needed.
   - **Never** use shell chaining, redirection, or pipes (`&&`, `||`, `;`, `|`, `>`, `$(...)`) in `run_command` calls — issue separate single-binary calls or use built-in file tools.
   - **Never** run `rm -rf`, `mv`, or `cp` for normal edits or bytecode cleanup: create files at their final path with `write_file`, edit in place with `edit_file`, and rely on `-B` / `--cache-dir=/dev/null` so temporary cache directories are never created.
   - Run `mypy` strictly in cacheless read-only mode: `mypy --no-incremental --cache-dir=/dev/null --strict <files>`.
   - Prefer built-in `read_file` over shell `cat`/`head`/`tail`/`ls`, and never read protected CLI configuration files outside the workspace (such as `~/.gemini/antigravity-cli/settings.json`).

3. **Verification before finishing edits:**
   - Run `<repo>/tech-docs/scripts/diagram_lint.py` directly on modified Markdown files and run the relevant `*_test.py` suite(s) directly via their `+x` shebangs.

4. **Skill-authoring bar (`*/SKILL.md`):**
   - Keep every `SKILL.md` compact (`<= ~300` lines where practical) so short sessions do not pay bloated turn-1 prefix costs; push reference tables and long worked examples into on-demand `references/` files and **trim examples first** when tightening a skill.
   - Invest most in **ordered procedures** and **executable validation commands** verified to run in the target sandbox (never prescribe dead-end commands); phrase recovery guidance to push commitment to the next concrete edit/check rather than abstract diagnosis trees.
   - Any skill describing external state changes, credentials, or downloads must state explicit governing rules and scopes (zero unpinned local installs or ungoverned external side effects).

# Steps 2D and 2E: Closeout and Security Remediation

Load this when a capability or milestone finishes (Step 2D), or when a node
remediates a security bug (Step 2E).

## D. Closeout (`Solidify`)

Before spawning review subagents for an `R-NNN` node, run the **full**
structural gate profile upfront (`specctl.py gates R-NNN --gate-profile full
--root .`) and check `specctl.py status --root . --json` for each closed spec's
`covered_reqs` vs `req_count` so proof-gate format upgrades, missing sandbox
binaries, or missing test coverage for `REQ`/`INV` items fail fast instead of
surfacing after review and remediation.

Run a multi-axis code review (correctness, security, spec conformance, design)
once across `<base>...HEAD`: on the PR for Track 1, or as the `R-NNN` node for
a Track 2 capability or milestone (with matched `docs/agents/gates/`
specialists). A Track 1 change with no PR still gets this review once, before
the user is told the capability is finished. Never approve a closeout — especially when implementation slices
ran on a lighter worker model — on a light-model review pass alone: require a
heavy-tier model confirmation pass (and heavy-tier specialist gates) before
closing `R-NNN`. Where the harness supports per-subagent model selection, pin
the confirmation and specialist passes to the heavy tier (or inherit from a
heavy coordinator); otherwise run the confirmation pass directly in a
heavy-tier reviewer session. Its standards axis covers comments and docstrings,
so no separate code readability and comment review pass is needed. List for the
user every `--trigger clarification` DEC the agent accepted since `<base>`
(from `git diff <base> -- docs/DECISIONS.md`), in the PR description or the
closeout summary, so the user can confirm each one or reopen it. Fix any
`BLOCKING` finding via a red regression test -> fix -> `--run-gates` cycle.
When closeout remediation exceeds ~300 changed lines or fixes security-boundary
bugs, split fixes into small logical commits (or delegate disjoint package fixes
to slice workers to keep coordinator context lean), apply Step 2E variant-class
eradication to every security finding, and run a targeted heavy-tier cold diff
confirmation on the remediation commits before closing `R-NNN`.

**Retrospective, RAID audit & brake promotion (`Learn -> Improve`):** Before
closing `R-NNN`, inspect `specctl.py status --root . --json` (`yield`,
`expiring_waivers`, `stale_claims`, `milestones`) alongside the heavy-tier
review findings:
* **Metrics & cache-health check:** Note **defect escape rate** (`R-NNN`
  `BLOCKING` count and remediation LOC), **split/requeue churn** (if `> 30%` of
  slices split mid-flight, tighten `Step 1` slicing granularity on the next
  milestone), and **prompt-cache health** (run `<dev-loop-dir>/scripts/cache_audit.py
  <transcript.jsonl>` when session logs are available: flag any resumed turn
  where `first_call_cache_read` drops `> 5k` tokens and `> 10%` below the prior
  turn's final prompt — indicating prefix/tool/effort rewrites — or where
  `fresh_input` spikes, indicating an uncached tail).
* **RAID assumption & waiver audit:** Check every unverified `(assumed)`
  `ASM-*` in the closed specs and every upcoming `--revisit-by` waiver
  (`expiring_waivers`): either retire each assumption with test/spike evidence
  or list it explicitly under **Residual Risks** for the operator.
* **Formal-to-code boundary closure *(only when closing a `tier: formal`
  capability; skip otherwise)*:** Confirm `commands.proof_gate` passed with
  zero unapproved waivers (`--fail-on-taint`) and `tests/golden/` vectors pass
  against production code. On **Tier B** models (or any target with `unsafe`,
  FFI, non-default build flags, or bounded-fallback models), verify
  `formal-boundary-reviewer` ran cold against the shipped implementation,
  update `Model <-> file:line` entries and external `taint_reasons` in
  `docs/specs/<cap>/models/receipt.json` to match the final code, and list any
  residual unverified perimeter under **Residual Risks**.
* **Brake promotion:** Promote each recurring mistake or escaped bug class
  downward into the lowest tier that can enforce it for this repository's
  dependency/maintenance policy:
  * For any `BLOCKING` security, trust-boundary, normalization, or invariant
    bug, a prose bullet in `docs/agents/implementer.md` alone is **not**
    sufficient: promote a **Tier 1 domain newtype** or a **Tier 2
    AST/banned-sink/gate check** in `docs/gates.json` (proved to fail on a
    synthetic violation) so future slices fail deterministically in `< 1 s`.
  * Reserve 1-line rules in `docs/agents/implementer.md` (or
    `docs/agents/implementer/<stack>.md`) and `docs/agents/gates/<role>.md` for
    judgment rules that genuinely cannot be checked mechanically. Batch all
    edits to always-loaded instruction files (`AGENTS.md`, `CLAUDE.md`,
    `docs/agents/implementer.md`) here, right before a session boundary or
    `/compact`, never mid-wave (`dev-loop` SKILL.md gives the cache cost).
* **Rule & spec pruning (anti-proliferation):** Inspect `status`/`repo-check`
  size warnings on `docs/agents/implementer.md`, `docs/specs/*/spec.md`, and
  `docs/DECISIONS.md`. Apply a **one-in, one-out** bias to rulebooks: delete any
  prose bullet now enforced by a deterministic gate or belonging to a retired
  phase. For a spec over its size budget, cut the items that fail the outer
  loop's admission test or split it by capability boundary. For an oversized
  decision log, move its rejected and superseded entries out:

  ```bash
  <specs-dir>/scripts/specctl.py archive-decisions --root .
  ```

**Milestone exit checkpoint:** When closing the final node of a milestone
(especially `m0` walking skeleton), run the milestone's end-to-end CUJ smoke
check against unmodified defaults and present a concise **Milestone Digest**
(what now works end-to-end, milestone progress, yield & escape metrics, and
residual risks / upcoming waivers) before expanding or starting the next
milestone.

For `R-NNN`, verify `covered_reqs == req_count` for each capability spec it
closes (adding any missing citing tests or declarative `Verification` first),
then run `transition R-NNN done --run-gates --gate-profile full --root .`.
Then verify `specctl.py verify --strict --root .` and `specctl.py repo-check
--stage worktree --root .` report zero blockers or orphaned worktrees, and
prune any completed slice worktrees.

When `status` says all DAG work is done and `verify --strict` exits `0`, ask
the user which capability to schedule next. `transition` and `ack` already
marked each finished spec `implemented`; use `ack <SPEC> --promote-status
implemented` only for a spec with no DAG nodes.

Before the capability ships, hand off:
* **Release & rollout:** release and CI/CD guidance (reproducible build,
  versioning, `N-1` compatibility, canary and rollback plan) and container
  image optimization guidance for images.
* **External launch, compliance review, or store submission:** go-to-market
  engineering requirements, Mode B (policy-to-code parity audit, `docs/gtm/`
  and `store/` packs).

## E. Security Remediation & Variant Class Eradication

Never close a security vulnerability, sanitizer/fuzzer crash, pentest finding,
or escaped auth/boundary bug with a single-site point patch. Execute all three
steps before transitioning the remediation node to `done`:

1. **Reproduce & seed (`RED`):** Add a behavioral regression test at the public
   seam **plus** a permanent fuzz/corpus seed (`tests/golden/` or fuzz corpus)
   that deterministically triggers the flaw and fails before the fix.
2. **Repo-wide variant sweep (`ERADICATE`):** Search the entire codebase via
   AST/type queries (`ast-grep`, `semgrep`, compiler diagnostics) for every
   sibling instance of the root-cause bug pattern (same unsafe sink, missing
   tenant/authz guard, loose input grammar, or insecure default) and remediate
   the whole class in lockstep.
3. **Permanent structural brake (`LOCK`):** Encode a domain newtype, visibility
   boundary, or Tier-2 AST/linter rule in `docs/gates.json` (verified to fail on
   a synthetic violation before reverting) so future slices cannot reintroduce
   the bug class.

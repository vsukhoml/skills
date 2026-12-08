# Steps 2D and 2E: Closeout and Security Remediation

Load this when a capability or milestone finishes (Step 2D), or when a node
remediates a security bug (Step 2E).

## D. Closeout (`Solidify`)

Run a multi-axis code review (correctness, security, spec conformance, design)
once across `<base>...HEAD`: on the PR for Track 1, or as the `R-NNN` node for
a Track 2 capability or milestone (with matched `docs/agents/gates/`
specialists). Its standards axis covers comments and docstrings, so no
separate code readability and comment review pass is needed. List for the user
every `--trigger clarification` DEC the agent accepted since `<base>` (from `git
diff <base> -- docs/DECISIONS.md`), in the PR description or the closeout
summary, so the user can confirm each one or reopen it. Fix any `BLOCKING`
finding via a red regression test -> fix -> `--run-gates` cycle. For `R-NNN`,
run `transition R-NNN done --run-gates --gate-profile full --root .`. Then
verify `specctl.py verify --strict --root .` exits `0` and prune completed
slice worktrees.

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

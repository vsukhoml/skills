# Steps 2A and 2B: Formal and Brake Nodes

Load this when `status` routes to a `formal` (`M-NNN`) or `brake` (`B-NNN`)
node. Both run before code slices. If `repo-check --stage formal` is not ready,
commit the baseline `SPEC`/`DEC` files so `HEAD` exists
([worktrees-and-repo-prep.md](worktrees-and-repo-prep.md)).

## A. `formal` Nodes (Formal Verification)

Load the formal-verification guidance (model checking and proofs: TLA+, Alloy,
Lean, Dafny, Kani) and model the pure transition/math kernel under
`docs/specs/<cap>/models/`:

1. Draft the **7-Part Contract** and pass the **3-Example Spec Sanity Test**.
2. Check with `Quint`/`TLA+`, `Alloy 6`, `Z3`, `Lean 4`, or `Kani`/`CBMC`;
   verify action reachability (`> 0` hits) and pass the **Saboteur Mutation
   Gate**.
3. Freeze contracts via a standalone direct call, and commit `.fv-frozen.json`
   to the integration branch before cutting code worktrees (`<fv-dir>` is the
   resolved skill directory of the formal-verification guidance):
   ```bash
   <fv-dir>/scripts/proof_gate.py --freeze docs/specs/<cap>/models
   ```
4. Export MBT traces or boundary vectors into `tests/golden/` for child `code`
   slices. If the checker proves `SPEC-NNNN` contradictory, follow
   [contradictions.md](contradictions.md).

## B. `brake` Nodes

Load [guardrails-and-gates.md](guardrails-and-gates.md) and
[worktrees-and-repo-prep.md](worktrees-and-repo-prep.md), then:

1. **Gates:** Configure `docs/gates.json` (`"enforce_on_done": true`,
   `"verify_specs": true`, `"slice_gate_profile": "fast"` so `code` slices run
   `< 10 s` `fast` + `lint` + `typecheck` while `review` `R-NNN` runs full
   `test` + `coverage` + `proof_gate`, `"worktree_setup"`,
   `coverage_min_percent`, and `fast`/`lint`/`typecheck`/`test`/`coverage`/
   `proof_gate` commands). Scale extra Tier 2–4 checks to the active track
   (`Track 1: Lean` keeps fast lint/typecheck/seam tests; `Track 2: Hardened`
   adds baseline SAST/secret/VEX-SCA checks, shipped-default-config smoke
   tests, structured JSON/SARIF output, and `docs/agents/gates/<role>.md`).
2. **Prove each brake bites:** Verify `specctl.py repo-check --stage brake
   --root .` exits `0`. Prove each custom check (AST or boundary rule, license
   check, golden vector) fails on a synthetic violation before reverting it;
   stock linters and type checkers need no such proof.
3. **Implementer rules:** Write `docs/agents/implementer.md` from
   [assets/implementer-rules.md](../assets/implementer-rules.md): at most 50
   lines of stack rules that apply to this repository and that no gate checks.
   Every `code` handoff then points at it instead of the stack's full coding
   standards.
4. **Integrity:** Gate and spec integrity is Git-native (zero sidecar hash
   files). Inner-loop `code` slices never edit `docs/gates.json`,
   `.fv-frozen.json`, or `docs/specs/**` without a `DEC-NNNN`. Verify with `git
   diff --name-only <base> -- docs/gates.json docs/specs/` during `R-NNN`
   closeout and PR review, and wire `proof_gate.py --check-frozen` into
   `gates.json` for `tier: formal` specs.

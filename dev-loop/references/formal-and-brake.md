# Steps 2A and 2B: Formal and Brake Nodes

Load this when `status` routes to a `formal` (`M-NNN`) or `brake` (`B-NNN`)
node. Both run before code slices. If `repo-check --stage formal` is not ready,
commit the baseline `SPEC`/`DEC` files so `HEAD` exists
([worktrees-and-repo-prep.md](worktrees-and-repo-prep.md)).

## A. `formal` Nodes (Formal Verification)

Load the formal-verification guidance (model checking and proofs: TLA+, Alloy,
Lean, Dafny, Verus, Kani, CBMC, or zero-install Python BFS fallback) and model
the pure transition/math kernel under `docs/specs/<cap>/models/`, scaling rigor
to the assurance tier:

1. **Contract & pre-freeze checks:**
   * *Small scope (Tier A — isolated math/config/schema check):* Place one
     model file under `docs/specs/<cap>/models/`, write the concise contract
     (`Pre`/`Post`/Assumptions), and pass the **3-Example Spec Sanity Test**.
   * *Full scope (Tier B — concurrent/distributed protocol, security assurance,
     or `unsafe`/FFI boundary):* Split `docs/specs/<cap>/models/specs/` and
     `proofs/`, write the full **7-Part Contract** (body-last from `>= 2`
     non-body channels on brownfield code), reject echo or missing-attribution
     specs, pass the **3-Example Spec Sanity Test** + mechanically evidenced
     **Black-Box Client-Sufficiency Gate** (`clauses: N, client-exercised: M`),
     and run a **context-isolated semantic alignment check** before freezing.
2. **Verify & mutate:** Check with the tool family that matches the failure
   mode (or the zero-install fallback); verify non-vacuity and action coverage (`> 0` hits + reachability
   witnesses) and pass the **Saboteur Mutation Gate**.
3. **Freeze & record receipt:** Freeze contracts directly into
   `docs/specs/<cap>/models/.fv-frozen.json` via `proof_gate.py`, and commit it
   to the integration branch before cutting code worktrees (`<fv-dir>` is the
   resolved skill directory of the formal-verification guidance):
   ```bash
   <fv-dir>/scripts/proof_gate.py --freeze --frozen-file docs/specs/<cap>/models/.fv-frozen.json docs/specs/<cap>/models
   ```
   On **Tier B**, also commit `docs/specs/<cap>/models/receipt.json` binding
   prover/fallback mode, bounds, and any external `taint_reasons` (e.g.,
   bounded fallback or unmodeled `unsafe` perimeter; `Model <-> file:line`
   entries are filled/verified at `R-NNN` closeout once `T-NNN` code lands).
   Skip `receipt.json` on small Tier A checks.
4. **Export golden fixtures for `T-NNN` slices:** Export machine-readable
   fixtures under `tests/golden/<cap>-*.json` / `.ndjson` — positive transition
   traces, rejected negative cases (fencing/invariant violations), and
   fixed-width boundary vectors (`0`, `1`, `T::MAX - 1`, `T::MAX`) whenever the
   target uses fixed-width integers — so `slice-implementer` `T-NNN` slices
   (which load `tdd`, not `formal-verification`) can assert directly against
   them. If the checker proves `SPEC-NNNN` contradictory, follow
   [contradictions.md](contradictions.md).

## B. `brake` Nodes

Load [guardrails-and-gates.md](guardrails-and-gates.md) and
[worktrees-and-repo-prep.md](worktrees-and-repo-prep.md), then:

1. **Gates & project-specific brakes:** Configure `docs/gates.json`
   (`"enforce_on_done": true`, `"verify_specs": true`, `"slice_gate_profile":
   "fast"` so `code` slices run `< 10 s` `fast` + `lint` + `typecheck` while
   `review` `R-NNN`, and the last slice of a spec with no review node, run
   `full` (`fast` plus `test` + `coverage` + `proof_gate`),
   `"worktree_setup"`, `coverage_min_percent`, and `fast`/`lint`/`typecheck`/
   `test`/`coverage`/`proof_gate` commands). Map every `INV-*` and `design.md`
   Trust-Boundary row to a Tier 1 newtype or Tier 2 check matching the repo's
   declared dependency, security, privacy, and maintenance policy in `DEC-0001`
   / `SPEC-0000` (ecosystem linters/SAST/SCA when external dev-tools are
   welcome, or zero-dep stdlib AST tests when dependencies are restricted). Run
   fast structural/AST checks inside `commands.fast` so every slice hits them in
   `< 1 s`, and protect structural test files, `docs/gates.json`, and `scripts/`
   in `escalate.paths`. Scale extra Tier 2–4 checks to the active track
   (`Track 1: Lean` keeps fast lint/typecheck/seam tests; `Track 2: Hardened`
   adds coverage floors, single vetted security-primitive seams with banned-sink
   checks, baseline SAST/secret/VEX-SCA checks, shipped-default-config smoke
   tests, structured JSON/SARIF output, and `docs/agents/gates/<role>.md`).
2. **Prove each brake bites and runs in the worker environment:** Verify
   `specctl.py repo-check --stage brake --root .` exits `0`. Execute every
   command named in `docs/gates.json` and `docs/agents/implementer.md` inside a
   real worker worktree/sandbox (confirming exact binary/interpreter names and
   runnable test paths so zero prescribed checks become dead ends). Prove each
   custom check (AST or boundary rule, license check, golden vector) fails on a
   synthetic violation before reverting it; stock linters and type checkers
   need no such proof.
3. **Project operational scripts (imperative):** Turn repeated build, test,
   smoke, deploy, and hardware sequences into self-contained, idempotent
   scripts under `scripts/` (called identically by humans, CI, and
   `docs/gates.json`) so agents never improvise fragile multi-flag command
   chains. Give `scripts/test` a short timeout, memory cap, and deterministic
   compact failure digest (`<= 8,000` chars on stdout/stderr, full log written
   to a temp file on failure). Protect privileged wrappers (`scripts/deploy*`,
   `scripts/flash*`) in `docs/gates.json` `escalate.paths` (read-only inside
   the agent sandbox) and keep secrets/hardware handles outside the sandbox per
   the outer loop's sandboxing-and-scripts reference.
4. **Implementer rules:** Distill `docs/agents/implementer.md` once from
   [assets/implementer-rules.md](../assets/implementer-rules.md) using the
   stack's `coding` language guide (and `ui` / `web-hardening` / `api-design`
   when those surfaces exist): at most 50 lines of repo-applicable rules that
   no gate in `docs/gates.json` checks, plus a short `## Load on demand`
   trigger list for specialist skills. For polyglot or multi-runtime repos,
   keep `docs/agents/implementer.md` to `<= 25` lines of repo-wide rules and
   split per-runtime rules (`<= 40` lines each) into
   `docs/agents/implementer/<stack>.md` with YAML `triggers:` path globs;
   `specctl.py` attaches only the stack files matching each slice's `--targets`
   instead of reloading full language guides on every slice.
5. **Integrity:** Gate and spec integrity is Git-native (zero sidecar hash
   files). Inner-loop `code` slices never edit `docs/gates.json`,
   `.fv-frozen.json`, or `docs/specs/**` without a `DEC-NNNN`. Verify with `git
   diff --name-only <base> -- docs/gates.json docs/specs/` during `R-NNN`
   closeout and PR review. Only when the repo has `tier: formal` specs (leave
   `commands.proof_gate: []` otherwise), wire `"@proof_gate --strict
   --fail-on-taint --check-frozen --frozen-file
   docs/specs/<cap>/models/.fv-frozen.json docs/specs/<cap>/models"` into
   `gates.json` (mechanically enforcing Law 1 against unapproved waivers); on
   **Tier B** `tier: formal` specs, also install
   `docs/agents/gates/formal-boundary-reviewer.md` from
   [gate-templates.md](gate-templates.md) §6E so `R-NNN` closes the
   model-to-code boundary loop.

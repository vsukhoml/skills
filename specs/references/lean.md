# Lean Fast Lane (`specs` — Track 1)

Load this file alone for a `track: lean` capability: it replaces
[grill.md](grill.md) and [decide.md](decide.md) unless Table 1 sends you there.

**HARD MUTATION BOUNDARY:** `docs/`-only, after the user confirms. Never writes
implementation code. Run `specctl.py` as the Prescribed Script Invocation
Contract in `specs` SKILL.md requires.

Table 1 lists what takes a change out of the fast lane.

| Trigger | Go to |
| --- | --- |
| Storage or wire format, auth/crypto, money, concurrency or protocol, regulated logic | Track 2: [grill.md](grill.md), all lenses |
| An `approved` or `implemented` contract changes | [decide.md](decide.md) |
| A fork hinges on an unmeasured SDK, hardware, perf, or UX fact | Track 0 spike: [explore.md](explore.md) |
| Untrusted input, external state changes, or agent credentials | [grill.md](grill.md) Phase 4 trust and action tables only |

*Table 1: Anything else stays here.*

## Procedure

1. **Prime:** run `status`. To extend an existing capability, run
   `brief <SPEC-ID>` and add to its spec; create a capability only for a new
   domain boundary.
2. **Ask little:** put only product-behavior and hard-to-reverse choices to
   the user (`<= 5`, each with a `(Recommended)` answer that "yes" accepts).
   Settle everything reversible yourself and list it as assumed defaults.
3. **Draft small:** `spec-new` writes the lean form (lean is the default
   track). Each item is one line:

   ```markdown
   - Reject expired tokens (REQ-auth-0002): When a token is past its expiry, the `auth` module must reject the request.
   ```

   * Write no `Enforcement` or `Verification` clause: a seam test citing the
     ID is the default contract. Add `Verified by gate:<name>` only when
     something other than a test verifies the item.
   * Write no `design.md`, no failure table, and no implementation detail.
     Design lives in the code and the slice plan.
   * Fold homogeneous cases (error codes, flags, field rules) into one `REQ`
     with a table, not one `REQ` per row.
4. **Admission test:** keep an item only when all three hold. Cut the rest.
   * It is observable at the capability's public seam.
   * A slice could plausibly get it wrong.
   * No type, default linter rule, or existing `INV` already enforces it.
5. **Budget:** `120` non-blank lines and `12` `REQ` + `INV` items. `ack`
   refuses an approval over budget. Cut items or split the capability; pass
   `--allow-oversize "<reason>"` only when the user accepts the size.
6. **Deferred questions:** rewrite a non-blocking open question as an
   `ASM-<cap>-NNNN` that names the assumed answer and what breaks if it is
   wrong, or as a Deferred Scope row in `SPEC-0000`. Only a blocking question
   holds the spec back.
7. **Project facts (new repo):** write one line each into `DEC-0001` for the
   stack, the build and test command, the dependency posture, and the coverage
   level. Add a sandboxing line only when untrusted input, autonomous workers,
   or credentials are in scope
   ([sandboxing-and-scripts.md](sandboxing-and-scripts.md)).
8. **Lint** with the lighter profile:

   ```bash
   <tech-docs-dir>/scripts/doc_lint.py --profile docs docs/specs/<cap>/spec.md
   ```

9. **One approval:** present the settled choices and assumed defaults, the
   spec (path, size as "N lines, K items", and its item list), and the `1–4`
   planned `code` slices with their item IDs and `--targets`. On the user's
   yes, record it. `resolve` applies only to a `DEC` still `proposed`, such as
   `DEC-0001` on a new repo:

   ```bash
   <specs-dir>/scripts/specctl.py resolve DEC-0001 --status accepted --root .
   ```

   ```bash
   <specs-dir>/scripts/specctl.py ack SPEC-NNNN --promote-status approved --root .
   ```

10. **Hand off** to the inner loop, which adds the approved slices as DAG
    nodes without asking again. The last slice of the spec runs the full gate
    profile, because a lean spec has no review node to run it.

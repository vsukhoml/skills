# Implementer rules

<!--
Template for docs/agents/implementer.md. A brake node distills it ONCE from
the stack's coding standards (and ui / web-hardening / api-design if the repo
has those surfaces), pushing every mechanical rule into docs/gates.json and
keeping only repo-applicable non-linter rules here (under 50 lines for a
single-stack repo).

For polyglot or multi-runtime repos, keep docs/agents/implementer.md as a
<= 25-line repo-wide core (TDD, canonical IDs, cross-cutting rules) and place
per-stack rules (<= 40 lines each) in docs/agents/implementer/<stack>.md with
YAML frontmatter `triggers: [firmware/**]` (or `targets:`). `specctl.py`
automatically attaches only the matching stack files to each `code` handoff.

Leave out anything AGENTS.md already says. Delete this comment when done.
-->

Stack rules for code slices. The handoff gives the contract, scope, and gates.
`AGENTS.md` gives the repository's hard rules.

## Tests first

- Write each test before the code and watch it fail. Name the `REQ` or `INV`
  ID it verifies in the test name or a comment. Once you have read the target
  seam (reading `<= 400`-line files whole), commit promptly to the first failing
  test and edit rather than looping on exploration reads, and batch edits with
  their fast check.
- Take expected values from the spec, a golden file, or an independent
  calculation, never from the code under test. Test through public seams with
  real in-memory implementations and real boundary/integration tests for I/O,
  storage, IPC, and concurrency; mock no internal collaborator.
- Never cheat tests: no test-mode branches or fixture special-casing in
  production code, no weakened/hollow assertions, no assertionless fuzzers, and
  no guessing unspecified external behavior (escalate with options, pros/cons,
  and a recommendation).
- Cover each row of the spec's lifecycle and failure table that the slice
  touches.
- Bound test loops and runs: cap turn/iteration counts inside fakes driving
  `for {}` / retry / fake-clock loops, and run inner-loop tests with a short
  timeout (e.g., `-timeout 30s`) so a RED test never spins or OOMs the session.
- A behavior-preserving restructure starts with characterization tests at its
  boundary.

## Input and errors

- <Where untrusted input enters, and the one gate that validates it.>
- <Size caps, and what must never panic or crash on bad input.>
- <Error style: how errors are typed and wrapped, and that each is logged or
  returned, never both.>

## Concurrency, time, and style

- <Who owns each goroutine, thread, or task, and what stops it.>
- <The clock and randomness seams tests use. Core code never reads the system
  clock.>
- Production code comments explain non-obvious invariants, bounds, and rationale
  in self-contained plain English — never cite opaque spec, requirement, or
  decision IDs (`SPEC-*`, `REQ-*`, `INV-*`, `DEC-*`, `ADR-*`, or `Governing:`
  tags) in production source files. Keep `REQ`/`INV` ID citations in tests and
  commit subjects.
- <Naming or module boundaries the linters miss.>

## Load on demand

- <Path or topic (e.g., `cmd/` CLI flags/output, web screens, HTTP routes, hot-path perf)>: load `<skill or topic file>` (for example `ui`, `web-hardening`, `modern-web-guidance`, `api-design`, or a `coding` topic guide). Otherwise rely on this file and `docs/gates.json`.

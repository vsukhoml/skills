# Implementer rules

<!--
Template for docs/agents/implementer.md. A brake node fills it in, and every
code handoff points at it instead of a whole coding-* skill. Keep it under 50
lines. Take from the stack's coding-* skill only the rules that apply to this
repository and that no gate, linter, or test in docs/gates.json checks; leave
out anything AGENTS.md already says. Delete this comment when done.
-->

Stack rules for code slices. The handoff gives the contract, scope, and gates.
`AGENTS.md` gives the repository's hard rules.

## Tests first

- Write each test before the code and watch it fail. Name the `REQ` or `INV`
  ID it verifies in the test name or a comment.
- Take expected values from the spec, a golden file, or an independent
  calculation, never from the code under test. Test through public seams with
  real in-memory implementations. Mock no internal collaborator.
- Cover each row of the spec's lifecycle and failure table that the slice
  touches.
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
- <Naming, comments, or module boundaries the linters miss.>

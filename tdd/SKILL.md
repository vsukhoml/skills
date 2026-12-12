---
name: tdd
description: >-
  Test-driven development: red-green-refactor in vertical slices with
  behavioral tests at public seams. Use when building a feature or fixing a
  bug test-first.
last_updated: 2026-12-08
---

# Test-Driven Development (`tdd`)

Builds features and fixes bugs through a **tight, repeatable vertical-slice
`RED -> GREEN` feedback loop** anchored at public module seams and backed by
independent expected-value oracles.

Consult [references/patterns-and-seams.md](references/patterns-and-seams.md) for
concrete multi-language examples of seam tests, independent golden/property
oracles, and system-boundary fakes vs. banned internal mocks.

---

## Step 0: Prime Vocabulary & Fast Runner (`< 5 s` Inner Loop)

Before writing the first test:

1. **Align with repo vocabulary & decisions:** Read `GLOSSARY.md` /
   `GLOSSARY-MAP.md` (in `docs/` or repo root, if present), `docs/DECISIONS.md`
   (or ADRs), and governing capability spec sections touching the module. Test
   names, fixture builders, and public interfaces must use canonical domain terms
   (never `Avoid:` synonyms). Test names or test comments cite requirement/
   invariant IDs (`REQ-<cap>-NNNN`, `INV-<cap>-NNNN`) when the repo tracks them,
   while production code comments explain invariants in self-contained plain
   English without citing spec/REQ/DEC IDs.
2. **Pin the fast single-slice command:** Check `AGENTS.md` or the project's
   build/test configuration for its single-file / single-case test filter
   command (e.g., `go test -run`, `cargo test`, `pytest -k`, `ctest -R`, `gradle
   --tests`, `dotnet test --filter`, `vitest run`).
   * **Speed rule:** The inner red-green command must run in seconds. Never run
     a slow full-repo suite on every slice; reserve the full structural & golden
     gate for slice/task completion.

---

## Step 1: Lock Public Seams & Required Test Layers

A **seam** is the public module entry point where callers observe behavior
without reaching inside private submodules, internal folders, or backing tables.

1. **Test only through public entry points:** Tests must import the exact public
   interface external callers import — never internal subfolders (`internal/`,
   `lib/`, `_private`), private helpers, or raw storage tables behind an
   interface's back. Code internals can be rewritten completely; behavioral seam
   tests must survive unchanged.
2. **Match test layers to the capability's surfaces** (never ship unit tests
   alone when real boundaries exist):
   * **Unit / seam & property tests (fast inner loop):** every pure logic,
     state-machine, algorithm, and invariant seam.
   * **Fuzz / adversarial input tests:** every untrusted wire, file, HTTP, or
     CLI parser/decoder — asserting round-trip or safety invariants (never
     discarding outputs).
   * **Integration & concurrency/fault tests:** every persistence, DB, socket/
     IPC, subprocess, auth, or multi-module seam — exercising real I/O, crash
     recovery, permissions, and race/sanitizer checks, not only in-memory fakes.
   * **End-to-end / shipped-default smoke tests:** primary CUJs and failure
     paths booted against the unmodified shipped default configuration.
3. **Confirm seams upfront:** Unless the user or an approved task definition
   already fixed the exact target seam, list the **1–3 public seams** you plan
   to test with a one-line note on *(a) what failure modes each catches* and
   *(b) what it intentionally leaves out*, and confirm with the user before
   writing tests.

---

## Step 2: Non-Negotiable Anti-Cheating & Spec-Grounding Guardrails

Every cycle must obey all four rules:

1. **Ban Tautological Oracles & Hollow/Weakened Assertions:**
   * **Forbidden:** Computing `expected` in the test using the same formula,
     rate expression, helper, or constant as production code
     (`expect(calcTax(x)).toBe(Math.round(x * RATE))`), snapshotting unverified
     output from code just written, weakening an existing assertion to make a
     failing test pass, asserting only `err == nil` / `len > 0` instead of the
     spec's exact output/state/error code, or writing `Fuzz*`/property tests
     that discard return values with zero invariant assertions.
   * **Required:** Derive expected values from an **independent oracle**:
     worked literal examples from the spec/statute/RFC, immutable fixture tables
     in `tests/golden/` / `testdata/golden/`, algebraic invariants
     (conservation, round-trip, idempotency, monotonicity), or a separate
     reference implementation.
2. **Ban Test-Mode Hooks & Fixture Overfitting in Production Code:**
   * **Forbidden:** Adding `testing.Testing()`, `NODE_ENV === "test"`,
     `PYTEST_CURRENT_TEST`, magic test flags, or hardcoded special cases for
     test fixtures inside production code to make tests pass.
   * **Required:** Inject true system boundaries via normal interfaces/options
     and implement the general spec rule cleanly.
3. **Ban Horizontal Bulk Slicing & Internal Collaborator Mocks:**
   * **Forbidden:** Writing 10 failing tests upfront before writing code,
     mocking your own internal classes/modules/functions, asserting internal
     call counts (`toHaveBeenCalledTimes`), or peeking at raw storage behind a
     public read API.
   * **Required:** Work in **vertical tracer-bullet slices** (one failing test
     -> minimal production code -> fast check -> next slice) and isolate **only
     true system boundaries** (external network APIs, wall-clock time, RNG,
     hardware/OS I/O) via narrow injected interfaces or realistic test adapters.
4. **Ground Behavior in Specs — Escalate Unclear Cases Instead of Guessing:**
   * **Forbidden:** Silently inventing unspecified externally observable
     behavior (defaults, tie-breakers, error semantics, retry/auth policy) and
     baking the guess into a test.
   * **Required:** Whenever the spec or requirement is unclear or silent on
     observable behavior, **stop and escalate to the user** with the exact spec
     gap, **2–3 concrete options** with **pros, cons, and blast radius**, and a
     **`(Recommended)`** choice.

---

## Step 3: The Repeatable Vertical Loop

Execute this exact sequence for each behavioral slice:

1. **RED — Write one failing behavioral test at the seam:**
   * Express *what* capability or rejection rule holds (`"rejects expired token
     with ErrExpired"`, `"phases out credit above $200,000 MAGI"`), never *how*
     internals execute.
   * Run the fast single-test command with a short timeout (e.g., `go test
     -timeout 30s`, `pytest --timeout=30`) and **verify it fails for the
     expected behavioral reason**. A test that passes immediately or fails on
     syntax/type errors does not count as RED — fix the setup until the
     assertion itself fails cleanly.
   * **Bound loop/fake-clock RED tests:** When testing a `for {}` supervisor,
     retry, or polling loop (especially inside fake clocks or `synctest`), cap
     iterations inside the test fake/harness (fail or cancel `ctx` after a small
     turn limit) so an unimplemented backoff or exit branch fails immediately
     instead of spinning infinitely and exhausting RAM.
2. **GREEN — Write the minimal production code to pass:**
   * Implement only what the red test demands; do not add speculative branches,
     config flags, or abstractions for unscheduled slices.
   * Run the fast single-test command + incremental typecheck until GREEN.
3. **LOCAL TIGHTEN — Keep slice debt near zero:**
   * Clean up dead locals or obvious duplication *inside the lines just touched*
     while keeping tests green. Defer cross-module structural refactoring to a
     dedicated refactoring pass or post-implementation code review.
4. **REPEAT — Next vertical slice:**
   * Cover happy path -> boundary/cliff edges -> explicit failure/error-table
     cases -> invariants (`INV-NNNN`), one tracer bullet at a time.
5. **STRUCTURAL GATE — Close out the task:**
   * Once all vertical slices for the task pass, run the repository's full
     deterministic gate command (`check-gates`: full typecheck, linter,
     module-boundary rules, and `tests/golden/` + unit/integration suite). Do
     not declare work complete while any structural check is red.

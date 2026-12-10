# Explore & Brownfield Discovery Playbook (`specs` — Explore Mode)

**HARD MUTATION BOUNDARY:** You are **strictly read-only** in this mode:

1. Never edit source code, run mutating commands, or create stub directories.
   * *Tiny-Change Exception:* Only when a request is genuinely `1–5` lines of an
     existing constant/config bound, show a minimal `diff` (`<= 72` chars/line)
     and ask: *"Do you want me to apply this change and update the governing
     spec?"* Touch nothing until confirmed in the next turn.
   * *Brownfield Discovery Rule (Mode B):* **Propose, do not draft.** Present
     the prioritized capability/decision inventory first and wait for selection.
2. Run bundled scripts as the Prescribed Script Invocation Contract in `specs`
   SKILL.md requires.

---

## Sub-Mode Selection

Table 1 selects between open design exploration and brownfield gap discovery.

| Sub-Mode | Trigger | Deliverable |
| --- | --- | --- |
| **Mode A: Architectural Exploration** | Vague idea, technology/algorithm comparison, bottleneck diagnosis, or mid-flight design pivot | Grounded findings, framed option comparison table (`+ "No change"`), `<= 9`-node Mermaid diagram, Track 0 spike proposal if an empirical unknown blocks design, and `1–4` one-way fork questions |
| **Mode B: Brownfield Gap & Drift Audit** | Undocumented repo, missing `DEC-0001` / `SPEC-0000`, or suspected code-vs-spec drift | Evidence-backed `P0/P1/P2` gap proposal table mapping real code boundaries to capability specs & decisions |

*Table 1: Mode A explores design choices; Mode B inventories an undocumented or
drifted codebase.*

---

## Mode A Workflow: Ideation, Trade-Offs & Prior Art

1. **Prime context:** Read `GLOSSARY.md` / `GLOSSARY-MAP.md`. If `docs/specs/`
   exists, run `specctl.py status --root . --json`, `specctl.py impact --root
   . --json`, and `specctl.py brief <SPEC-ID> --root .` on affected capabilities
   so context stays focused on active (non-superseded) decisions and contracts.
2. **Survey code & primary literature:**
   * Inspect real code seams (`file:line`, `verified in source`); delegate wide
     searches to a `research` subagent so exploration context stays lean.
   * For non-trivial algorithms, state machines, concurrency, numerical methods,
     or domain math, query the local reference library search first and
     primary scholarly/standards literature second — pitting proven published
     bounds against simpler in-memory or OS-file baselines.
3. **Model domain & compare real alternatives:**
   * Challenge overloaded nouns against `GLOSSARY.md` and test boundaries with
     concrete edge-case scenarios.
   * Compare **at least 2 distinct designs** (plus `"No change"` when viable) in
     a framed table (`<= 5` columns) across latency/memory bounds, operational
     cost, reversal cost, and the **concrete disqualifier** per option.
   * Flag whether a capability's core kernel needs `tier: formal` modeling before
     coding, matching tool family to failure mode: `Quint`/`TLA+` for
     concurrency, distributed protocols, and crash-recovery interleavings;
     `Lean 4`/`Dafny`/`Verus` for complex algorithms, bit/fixed-point math, and
     non-trivial data structures (trees, indexes, ring buffers, CRDTs,
     automata); `Alloy 6`/`Z3` for relational/RBAC/graph/scheduling rules; and
     `Kani`/`CBMC` (+ fuzzing) for untrusted binary/wire parsers and `unsafe`
     loops.
   * Draw a framed Mermaid diagram (`<= 9` nodes, one relation type) when
     component boundaries or state transitions clarify the trade-off.
4. **Spot empirical unknowns (Track 0 Spike escape hatch):** If an option's
   viability depends on unverified SDK/OS/hardware behavior, real-data latency,
   or UX feel that reading docs cannot prove, propose a time-boxed **Track 0
   Spike** in `spikes/<id>/` to measure reality before writing speculative EARS
   requirements (`spikes/` is excluded from `gates.json` and `SP007`/`SP008`).
   Add a `specctl.py dag-add --kind spike --targets spikes/<id>` node only when
   other nodes must wait on its result.
5. **Ask `1–4` targeted one-way fork questions:** Auto-settle reversible
   two-way defaults and ask the user **only** about product behavior or
   hard-to-reverse architectural consequences, with a `(Recommended)` default
   (if an external decision desk is active, route per
   [decision-desk.md](decision-desk.md)).

---

## Mode B Workflow: Brownfield Gap & Drift Audit

1. **Read baseline docs & check integrity:** Inspect existing `GLOSSARY.md`,
   `DECISIONS.md` (or legacy `docs/adrs/`), and `docs/specs/`. Run `specctl.py
   verify --root . --json` if `docs/specs/` exists. If no `docs/` exists,
   `DEC-0001` (Foundational Blueprint) and `SPEC-0000` (Product Spine) are
   automatic `P0` proposals; `specctl.py init` scaffolds both (`DEC-0001` as a
   Tier-1 stack note, or a Tier-2 MADR with `--track hardened`), and the
   brownfield evidence fills in `DEC-0001`'s stack while it is still `proposed`.
2. **Inventory load-bearing code boundaries** (use a `research` subagent on
   large repos):
   * Entry points (binaries, CLIs, services, libraries, background workers).
   * Trust, persistence, and wire boundaries (HTTP/RPC schemas, auth gates, DB
     transactions, file formats).
   * Stateful cores & tricky invariants (modules with state machines, retries,
     concurrency, financial/bit math, or dense test suites — tag candidates for
     `tier: formal` or `tier: property`).
   * Expensive-to-reverse choices embodied in code (storage, auth, cross-context
     events, deliberate deviations from repo conventions).
   * Domain vocabulary: the same noun meaning different things across packages,
     APIs, and docs (`account`, `user`, `order`). Drift makes `docs/GLOSSARY.md`
     a proposal (or `GLOSSARY-MAP.md` plus per-context glossaries when bounded
     contexts legitimately differ).
3. **Group by bounded capability (Anti-Sprawl Rule):**
   * Coalesce tightly coupled packages into **`5–15` cohesive domain
     capabilities** (`auth`, `ledger`, `sync`), never one spec per file or thin
     CRUD wrapper.
   * Apply the **3-Gate Filter** for retrospective Tier-2 `DEC-NNNN` proposals
     (hard to reverse + surprising without context + real trade-off).
4. **Present prioritized proposal table & wait for approval:**

```markdown
## Brownfield specification gap analysis

Inspected 14 packages across `cmd/` and `internal/` against 0 existing specs
(verified in source). Four P0/P1 artifacts establish the foundational spine and
highest-risk stateful capabilities, starting with `DEC-0001`.

Table 1 lists proposed decisions and capability specs ordered by reversal risk.

| Artifact | Capability / Title | Priority | Tier | Evidence (verified in source) |
| --- | --- | --- | --- | --- |
| DEC-0001 | Go + SQLite WAL stack | P0 | Tier 1 | 3 binaries in `cmd/`, `modernc.org/sqlite`. |
| SPEC-0000 | Product spine & gates | P0 | standard | No gate config; `Makefile` has lint/test. |
| SPEC-0001 | Lease fencing (`sync`) | P1 | formal | `internal/sync/` has 42 race/retry tests. |
| SPEC-0002 | Invoice settlement | P1 | property | Fixed-point ledger in `internal/billing/`. |

*Table 1: Two P0 spine records unblock capability specs and formal modeling.*
```

Ask the user to **Approve all**, **Select / adjust items**, or **Cancel**
(routing via [decision-desk.md](decision-desk.md) if an external decision desk
is active) before transitioning to **Decide Mode** ([decide.md](decide.md)) and
**Grill Mode** ([grill.md](grill.md)) one artifact at a time.

---

## Transition Routing

Table 2 maps settled insights to their single home once the user approves
capturing them.

| Settled Insight | Single Home | Next Mode / Skill |
| --- | --- | --- |
| Ubiquitous domain term & `Avoid:` synonyms | `docs/GLOSSARY.md` | Inline (with user consent) |
| Requirement pivot or 3-gate architecture choice | `docs/DECISIONS.md` (+ `decisions/DEC-NNNN-*.md`) | [decide.md](decide.md) |
| Empirical unknown (SDK/hardware/perf/UX) needing measurement | `spikes/<id>/` -> measured facts in `DEC`/`SPEC` | Track 0 spike (a `dag-add --kind spike` node only when other work waits on it) |
| Commercial, privacy, license, or store constraint | `docs/specs/gtm-constraints/spec.md` | Go-to-market engineering requirements (Mode A Day-0 seams) |
| Capability contract ready to nail down or re-align | `docs/specs/<capability>/spec.md` | [grill.md](grill.md) |
| Approved spec(s) ready for repo prep, WBS DAG & coding | `docs/dag.jsonl` | Spec-driven development inner loop (gated code waves, DAG slices) |

*Table 2: Every insight has one canonical home; historical rationale stays in
`DECISIONS.md`.*

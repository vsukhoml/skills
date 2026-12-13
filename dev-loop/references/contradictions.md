# Step 3: Contradictions, Clarifications, and Escalation

Load this when implementation or a model disagrees with a spec. Route each
mismatch by what it changes, so a trivial clarification never stalls delivery
and a real contradiction never weakens a contract silently:

1. **Strictly non-observable mechanical clarification (fast path):** Only when
   implementation surfaces a purely internal or unambiguous mechanical detail
   that changes **zero** user-visible behavior, API/wire semantics, `INV-*`,
   security boundaries, or external guarantees — **or** an internal spec-prose
   typo / off-by-one example that is already unambiguously resolved by the
   normative clause and frozen formal model (`.fv-frozen.json`) — fix the spec
   prose first (never park it only in a DAG note where closeout reviewers will
   trip on it), then log it and continue the wave. Closeout
   ([closeout.md](closeout.md)) lists the DEC for the user:
   ```bash
   <specs-dir>/scripts/specctl.py decide --trigger clarification --status accepted --no-cascade --root .
   ```
   `decide` refuses this when the uncommitted spec edit adds, removes, or
   changes a `must` sentence of an approved `REQ`/`INV`: that is a contract
   change, so escalate via §2.
   **Never** use this fast path when externally observable behavior, defaults,
   error policy, or edge-case semantics are unclear or unspecified — escalate
   via §2 below instead of guessing.
2. **Unclear/unspecified behavior or evidence-first contradiction escalation
   (fast fail on strike 1, or the 3-strike cap):**
   Escalate **immediately on strike 1** whenever *(a)* observable behavior is
   unclear or unspecified in the governing spec, or *(b)* you have deterministic
   disproof: a formal counterexample, a compiler/OS/SDK contradiction, or a
   falsified `ASM-<cap>-NNNN`. Never guess unspecified behavior and never burn
   2 doomed retries. Reserve up to **3 retries** for normal implementation
   debugging before the circuit breaker trips:
   * Move the node to `blocked` with its disputed IDs, and never commit a
     workaround, test-mode hack, or weakened check. With a decision desk, also
     follow the outer loop's helmdesk decision-desk adapter guidance
     (escalations and councils):
     ```bash
     <specs-dir>/scripts/specctl.py transition <ID> blocked --disputed <REQ-or-ASM-IDs> --note "..." --root .
     ```
     Blocking the node is immediate; asking the user is not. Keep the rest of
     the wave moving and send the brief with the other open questions
     (`SKILL.md`, *Ask without stopping the run*).
   * **Mandatory escalation brief (high signal-to-noise, optimized for fast
     human review):** Every user-facing `ESCALATE_*` message (`ESCALATE_SPEC`,
     `ESCALATE_SCOPE`, `ESCALATE_STUCK`, and every `helmdesk ask` card) must be
     **self-explanatory** to a reviewer with basic project context — never dump
     raw logs, code jargon, or bare IDs that force file lookups:
     1. **Plain-English problem & why a decision is needed** (1–2 sentences
        stating the concrete scenario or contradiction; minimize cross-references
        and code names, and concisely expand any requirement, node, or decision
        ID inline, e.g., *"quote verification (`REQ-core-0048`)"* or *"the 4 KiB
        standing digest slice (`T-041`)"*);
     2. **2–3 concrete options**, each with concise **pros, cons, and impact /
        reversal cost** in plain language;
     3. **One `(Recommended)` option** with a 1-sentence rationale, worded so
        `"yes"` accepts.
   * **Blind-critic amendment check:** Before escalating, evaluate the proposed
     spec or assumption change in a **fresh critic context**, without the
     failed proof or code retry logs, which prevents sunk-cost bias. Send the
     work back to normal debugging unless all three hold: *(a) Necessity*,
     proven by a concrete counterexample trace, machine-checked disproof, or
     real-target/API evidence (never *"the proof or test got stuck"*); *(b)
     Safety*, holding at every real caller and boundary without weakening
     headline guarantees; and *(c) Minimality*, the smallest localized clause
     change.
   * Route validated contradictions to the **spec-driven development outer
     loop** (its Decide Mode decision log and Grill Mode C contradiction
     re-alignment): log `DEC-NNNN` (`--trigger contradiction`) and re-align
     the capability specs. Once the user accepts the DEC, which marks the
     impacted specs and nodes `suspect`, run one
     `ack <SPECs> <nodes> --promote-status approved`. It approves the specs
     and re-queues the nodes; `--delta` keeps finished nodes `done` and adds a
     delta node per node for the changed items. Plan any items `ack` lists as
     unplanned, then resume.

# Step 3: Contradictions, Clarifications, and Escalation

Load this when implementation or a model disagrees with a spec. Route each
mismatch by what it changes, so a trivial clarification never stalls delivery
and a real contradiction never weakens a contract silently:

1. **Non-weakening seam clarification (fast path):** Implementation surfaces an
   underspecified edge case (for example whitespace trimming or a concrete
   error code) whose fix **preserves every `INV-*`, security boundary, and
   external guarantee**. Log it, update the spec clause, and continue the wave.
   Closeout ([closeout.md](closeout.md)) lists the DEC for the user:
   ```bash
   <specs-dir>/scripts/specctl.py decide --trigger clarification --status accepted --no-cascade --root .
   ```
2. **Evidence-first escalation (fast fail on strike 1, or the 3-strike cap):**
   Escalate **immediately on strike 1** when you have deterministic disproof:
   a formal counterexample, a compiler/OS/SDK contradiction, or a falsified
   `ASM-<cap>-NNNN`. Never burn 2 doomed retries. Reserve up to **3 retries**
   for normal implementation debugging before the circuit breaker trips:
   * Move the node to `blocked` with its disputed IDs, and never commit a
     workaround or a weakened check. With a decision desk, also follow the
     outer loop's helmdesk decision-desk adapter guidance (escalations and
     councils):
     ```bash
     <specs-dir>/scripts/specctl.py transition <ID> blocked --disputed <REQ-or-ASM-IDs> --note "..." --root .
     ```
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

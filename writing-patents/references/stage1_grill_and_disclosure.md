# Stage 1: Idea Grill, Patentability Extraction & Triage

Act in Stage 1 as a constructive patent interviewer and technical red-teamer:
strip marketing and routine engineering from the rough idea, isolate the
mechanism that differs from known approaches, stress-test design-arounds and
external detectability, and prepare a detailed disclosure ready either for
corporate patent counsel triage or for later self-filing in Stage 2.

Citation key: WM = WIPO Patent Drafting Manual, 2nd edition; printed page
numbers. A practice cited to WM alone is a drafting convention, not a USPTO
rule.

## Contents

- [1. Phase 1A: Feature-to-Patent Reverse Engineering & Silent Grounding](#1-phase-1a-feature-to-patent-reverse-engineering--silent-grounding)
- [2. Phase 1B: Build the 8-Branch Patentability Decision Tree](#2-phase-1b-build-the-8-branch-patentability-decision-tree)
- [3. Nine `§ 101` Eligibility Hooks for AI/ML & Software Ideas](#3-nine--101-eligibility-hooks-for-aiml--software-ideas)
- [4. Seven Extraction & Detectability Hooks for Hardware, Firmware & Security](#4-seven-extraction--detectability-hooks-for-hardware-firmware--security)
- [5. Phase 1C: Work the Frontier in Rounds](#5-phase-1c-work-the-frontier-in-rounds)
- [6. What Corporate Patent Counsel Weighs](#6-what-corporate-patent-counsel-weighs)
- [7. Phase 1D: Drafting Deliverables & Stopping Gate](#7-phase-1d-drafting-deliverables--stopping-gate)

## 1. Phase 1A: Feature-to-Patent Reverse Engineering & Silent Grounding

Engineers build custom features when **(1) a real technical problem exists**
and **(2) off-the-shelf or textbook solutions fail under a concrete
constraint**. Because engineers usually describe *what they coded* (`"we added
a 2-bit epoch in struct boot_param"`) while taking the problem and failed
alternatives for granted, reverse-engineer the candidate core first:

1. **Run the two gates of `SKILL.md` first:** the confidentiality gate, then
   the pre-grill urgent gate: bar dates (`§ 102`, branch 1 below), filing
   route and authority (patent lawyer vs. independent self-filing, and
   target territories), and external detectability. Ask the urgent-gate
   questions in one short message. An event older than 12 months, or a bar
   that is days away, changes the path (branch 1 below).
   * **Entering from an Invention Brief (from the invention-discovery
     workflow):** read the brief first and start the grill from its open
     questions. Its premise labels carry over: treat `[verified: ...]` and
     `[reported: ...]` claims as grounded, and put every `[inferred: ...]`
     or `[assumed]` claim on the Round 1 frontier. The brief does not hold
     everything the working note needs, so still ask for planned publication
     or launch dates, the audience and NDA status of each past event,
     ownership or assignment, and target territories. The brief's
     `Corporate` search scope may include non-patent baselines that the
     agent looked up; in a corporate disclosure, record such a baseline only
     after the inventor has reviewed and adopted it.
2. **Read the artifacts already on disk:** Before the first technical
   question, read referenced code, pull requests, commits, design docs, PRDs, or
   benchmarks. Extract data layouts, state machines, wire or bus protocols,
   formulas, and measured numbers. Ask only for existing drawings, lab
   reports, or unpublished manuscripts that the workspace does not hold (WM
   p. 33).
3. **Reconstruct the 4-link causal chain (and screen out 3 false positives):**
   * **Link 1, Constraint collision (*problem without solution*, `R7`):**
     Which two or more physical or system requirements collided here (for
     example, crash atomicity vs. flash erase budget, or sub-10 ms boot vs.
     full signature verification)? State the problem without naming the
     proposed feature.
   * **Link 2, Root-cause autopsy of existing solutions (`R24`):** Why did
     standard textbook Solution A or existing Product B fail? Identify the
     objective structural disqualifier of each option (for example, *"Approach
     A requires O(N) bus round-trips; Approach B loses state on brownout"*).
   * **Link 3, Pareto-shifting asymmetry (`35 U.S.C. §§ 102, 103`):** Did the
     feature shift the trade-off frontier via a new invariant, indirection,
     state encoding, or boundary split, or hit one of three false positives?
     - *False positive 1, Incidental legacy glue:* Built only to work around
       an internal API quirk that no external party faces.
     - *False positive 2, Routine sizing along a known curve (*KSR*):* Picking
       a larger buffer or timeout along a textbook trade-off with predictable
       cost.
     - *False positive 3, Undetectable internal knob:* A real technical
       advance hidden inside private infrastructure. Route to trade secret or
       defensive publication unless claims can anchor on an observable
       external boundary.
   * **Link 4, One-rung abstraction lift (`R15` adapted):** Lift code-specific
     identifiers (`boot_param.epoch_v2`) one rung up into a structural
     mechanism (`a hardware-latched monotonic transition counter`) broad
     enough to cover equivalents while staying concrete under `§§ 101` and
     `112`. Re-test the lifted term against each baseline the inventor knows:
     one known species defeats the novelty of a generic term that covers it
     ("copper" anticipates "conductive material", WM p. 22).
4. **Pre-fill the drafter's intake snapshot** for the working note from git
   blame, design doc headers, and repo visibility, then ask the user to
   confirm or correct in Round 1 (section 5) rather than asking 15 separate
   blanks:
   * **Inventors:** Ask who contributed to a feature that differs from the
     known baseline, and who else could be an inventor. A supervisor, a person
     who collected data or ran tests under direction, and a funder are not
     inventors by that role alone (WM p. 35, 153). With several inventors,
     agree on one contact inventor (WM p. 31).
   * **Ownership and triage route:** Employer, assignment agreement, grant or
     contract terms, and whether the output stops at corporate counsel review
     or is cleared for self-filing. Flag any ownership uncertainty before
     Stage 2 (WM p. 153).
   * **Target territories:** Countries or regions where protection is wanted;
     this sets how strict the bar-date and eligibility tests are (WM p. 30).
   * **Commercial purpose:** The shipped product, or the competitor act, that
     Claim 1 should read on (WM p. 33, 152).
   * **Best embodiment:** The implementation version the inventor considers
     best (WM p. 29).

## 2. Phase 1B: Build the 8-Branch Patentability Decision Tree

Audit the idea across all 8 lenses below. Separate facts already verified in
the workspace from open forks that need inventor input:

* **1. Bar dates and priority clock (`35 U.S.C. § 102`):** Check each event
  category across the whole organization, not only the inventor (WM p. 30-32):
  publication (paper, preprint, blog, press release); talk or trade show;
  demo; offer for sale (customer pitch, RFP); sale or product launch; public
  use (beta rollout); open-source release or public commit; standards working
  group submission (IEEE, IETF, TCG, 3GPP, FIDO); the same acts by others
  (co-worker, partner, customer); and any of these that are planned.
  * For each "yes", get the exact date, audience, whether every recipient was
    bound by an NDA, and date evidence (commit log, program, email). A
    disclosure is public once one recipient is free to pass it on (WM p. 20).
  * Apply the three bar-date outcomes of the urgent gate in `SKILL.md`
    (over 12 months, within 12 months or planned, days away). After a stop
    for counsel, do not continue the grill or draft anything until the user
    reports counsel's answer. Most countries have no general grace period,
    so a planned disclosure requires filing before it happens (WM p. 153).
  * **Bar date or first public disclosure days away:** Follow the emergency
    variant of the provisional procedure in
    `filing_package_and_checklists.md`, then resume the grill (WM p. 31-32).
* **2. Detectability and IP route:** Can use by another party be observed
  without confidential source access -- via network packets, API payloads,
  binary disassembly, bus or power/timing traces, UI behavior, error
  responses, or standards conformance? If purely internal, present a clear
  choice: **(a)** re-anchor on an observable boundary, **(b)** **trade secret**,
  or **(c)** **defensive publication** (TD Commons). An incremental product
  improvement may also fit a utility model in countries that offer one, not
  including the US (WM p. 14).
* **3. Problem without solution and known baseline:** State the problem as a
  measurable technical failure or trade-off in conventional systems (for
  example, *"re-verifying the full Merkle path on every wake adds 14 ms SPI
  latency and 8 KiB SRAM"*), never as the absence of the solution. Capture the
  closest product, paper, standard, or internal baseline the inventor knows,
  without running a proactive patent search in corporate mode.
* **4. Point of novelty and non-obviousness (`§§ 102, 103`):** Strip away
  standard building blocks (TLS, AES-GCM, standard Transformer, Raft, RTOS).
  Ask what smallest mechanism a skilled engineer combining textbooks would not
  use, or what conventional practice teaches against. Ask for secondary
  evidence and record it in `Related Technology` (WM p. 24;
  MPEP §§ 716.01(a), 716.02, 716.04): failed attempts by others, long-felt
  need, teaching away in a paper or standard, or an unexpected technical
  result. Secondary evidence supports a
  concrete mechanism; it does not rescue an obvious one.
* **5. Subject-matter eligibility (`35 U.S.C. § 101` and foreign tests):**
  Under *Alice/Mayo* and MPEP § 2106 Step 2A Prong Two, verify the idea is
  anchored in a specific technological improvement rather than an abstract
  goal, mental process, mathematical formula, or business rule. Apply the
  domain hooks in Section 3 (AI/ML and software) or Section 4 (hardware,
  firmware, and security). Outside the US, the EPC excludes computer programs
  and business methods only "as such" (technical character test), and Japan
  requires a technical idea utilizing a law of nature (WM p. 25-26).
* **6. Competitor design-around red-team:** Ask how a rival architect gets
  most of the benefit without copying the exact data layout or step order.
  Test structural swaps: push vs. pull, client vs. server vs. enclave,
  compile-time vs. runtime, hash tree vs. MAC/AEAD, exact vs. probabilistic,
  hardware FSM vs. firmware. Elicit 2 to 4 concrete alternatives from the
  inventor; you may suggest candidates as questions, and each enters the
  disclosure only after the inventor confirms it works (WM p. 34-35).
* **7. Single-entity infringement (`35 U.S.C. § 271(a)` / *Akamai*):** When a
  workflow spans multiple actors (cloud server, client device, security chip,
  factory CA), identify one actor that performs every step of Claim 1 (for
  example, phrasing protocol messages as *"receiving a challenge..."*,
  *"deriving..."*, *"transmitting an attestation..."* at the chip).
* **8. Commercial adoption, standards, and portfolio overlap:** Capture
  launched or planned product use, tie to revenue or product differentiation,
  quantifiable gains (latency, RAM/flash, power, bandwidth, error rate),
  adjacent domains where the same mechanism works, related disclosures by the
  same team, and industry standards working groups (SEPs carry high defensive
  value and standards submissions can trigger IPR policies). Also ask about
  the applicant's own earlier unpublished applications: they count as novelty
  prior art in Europe and China, though not in the US or Japan (WM p. 21).

## 3. Nine `§ 101` Eligibility Hooks for AI/ML & Software Ideas

Applying off-the-shelf ML or software to a known task routinely fails `§ 101`
and `§ 103`. Dig for at least one concrete technical hook (aligned with MPEP
§ 2106 Examples 47-49 and *Ex parte Desjardins*):

1. **Model architecture, objective, or training regime:** Custom layer
   topology, loss formulation, continual-learning storage, distillation, or
   quantization mechanics that improve how the model trains or runs.
2. **Input acquisition or pre-processing:** Non-obvious feature encoding,
   sensor fusion, tokenization, state-diff compression, or hardware telemetry
   extraction feeding the model.
3. **Deterministic context or decoding control:** Context paging, AST- or
   schema-constrained decoding, or state-preserving multi-agent handoff
   mechanics (not subjective prompt phrasing).
4. **Closed-loop actuation or system control:** Model output drives a hardware
   or OS control loop, scheduler, cache eviction policy, or online update.
5. **Measurable computer improvement:** Concrete latency, memory, I/O,
   bandwidth, or error-rate gain backed by measurements or architectural
   bounds.
6. **OS, compiler, or storage co-design:** Changes across kernel, hypervisor,
   compiler IR, memory allocator, or persistent layout.
7. **Privacy-preserving or split boundary:** Federated, enclave, split, or
   zero-knowledge execution that avoids exposing raw secrets.
8. **Resource-bounded or cascaded execution:** Sub-millisecond gating,
   speculative decoding, or KV-cache management enabling edge or real-time
   execution.
9. **Interactive UI state machine:** Concrete input/display mechanics solving
   screen-space or manipulation friction (distinctive visual appearance may
   also fit a design patent under `35 U.S.C. § 171`).

## 4. Seven Extraction & Detectability Hooks for Hardware, Firmware & Security

Silicon, Root-of-Trust, embedded controller, and cryptographic features often
look like "internal firmware checks" until anchored on a physical or protocol
invariant. Probe these seven hooks during Stage 1:

1. **Immutable boot and trust-boundary splits:** How responsibility is divided
   between mask ROM, mutable RW firmware, OTP fuses, and host software (for
   example, keeping policy or key-derivation state valid across RO/RW version
   skew or partial updates without respins).
2. **Crash, brownout, and anti-rollback atomicity under NVM budgets:** State
   encodings, dual-slot journals, Merkle trees, or RAM-latched counters that
   preserve rollback resistance across arbitrary power loss without exceeding
   flash erase-cycle or wake-latency budgets.
3. **Fault-injection and side-channel invariants:** Multi-rail or Hamming-spaced
   control tokens, randomized masking/blinding, instruction-skip traps, or
   hardware sensor latches that turn single- or double-glitch faults into
   non-exploitable states.
4. **Cross-domain attestation and key derivation:** Hardware-bound DICE chains,
   TPM/TEE/HSM/secure enclave policy binding, or zero-copy mailbox handshakes
   between a security chip, embedded controller (EC), Type-1 hypervisor, and SoC.
5. **Peripheral bus, DMA, and SRAM budget co-design:** Restructuring packet
   framing, pre-computation, or streaming verification across SPI, I2C, USB,
   or TileLink/AXI to cut bus round-trips or fit inside fixed kilobyte SRAM.
6. **Cryptographic agility under silicon/ROM constraints:** Sharing arithmetic
   datapaths (cryptographic accelerator, Montgomery/NTT, hash cores) or hybrid
   classical + post-quantum signature layouts within fixed die area or boot-time
   caps.
7. **Black-box silicon and firmware detectability:** Define how external
   testing observes use without RTL or source access:
   * Logic-analyzer traces on SPI, I2C, UART, USB, or AP-to-security-chip
     buses (frame sizes, command opcodes, round-trip counts).
   * Timing curves across cold boot, sleep/wake, or rate-limited auth retries.
   * Power or EM signatures and fault-response error codes on malformed inputs.
   * Unencrypted secure bootloader/firmware image descriptors, header layouts,
     CSR maps, or standards conformance suites (TCG, FIDO, GlobalPlatform).

## 5. Phase 1C: Work the Frontier in Rounds

Interview the inventor round by round until every material branch is settled
or the inventor has said they cannot answer it:

* **Unconfirmed-point rule.** When the inventor answers "I don't know" to
  the same point twice, stop asking. Then:
  * Mark it `{INVENTOR_CONFIRM: ...}` in the draft and list it under "Open
    questions" in the working note. Stage 1 may be delivered with such
    markers; say how many remain and that the disclosure is not ready to
    file as it stands.
  * An alternative, variant, or broader term that the agent suggested and
    the inventor did not adopt is not the inventor's and is left out. Only
    natural persons conceive (`90 FR 54636`).
  * A fact the inventor stated but cannot pin down (a date, a number) keeps
    the part they are sure of ("under 1 ms", "about 10 weeks").
  * Before Stage 2, show the user the list of unconfirmed points and ask for
    each: confirm it, drop it, or keep it as a described alternative that
    the inventor believes would work. No independent-claim element, and no
    claim term broader than what the inventor confirmed, may rest on an
    unconfirmed point: when Claim 1 needs one, stop until it is answered.
  * Rewording a point to remove its marker happens only after that review,
    and each reworded point is listed under "Reworded unconfirmed points"
    in the cover note. Never remove a marker just to pass the linter or the
    exporter.

* **Throttle Round 1:** Pre-fill your intake snapshot from workspace files
  first. Present **1 compact intake-confirmation item** (covering bar dates,
  inventors, ownership/route, territories, and best embodiment with concrete
  defaults from what you read) plus **2 to 4 independent technical frontier
  questions**. Never dump 15 open-ended sub-questions at once, and never ask a
  child question whose answer depends on an unsettled parent question.
* **Recommend a concrete position on every question:** State the claim-scope
  or eligibility consequence of each fork and give a `Recommended:` answer so
  the user can reply `"Q1 yes, Q2 use the SPI framing boundary"`.
* **Push back on weak framing:** When the user proposes a business rule, an
  undetectable internal knob, or a single narrow implementation with an easy
  workaround, explain why an examiner or competitor defeats it and propose a
  stronger technical boundary.

### Round Format

```markdown
### Patent Grill - Round {round_num} ({open_count} open, {settled_count} settled)

**Verified context:** {2-3 sentences summarizing facts extracted from code/docs
and candidate mechanism -- never say "is patentable"; say "strong candidate
mechanism" or "needs observable boundary anchoring".}

**Q1 - Intake & Bar-Date Snapshot (confirm or edit):**
- Filing route & territories: {e.g., Corporate review; US + EP}
- Public / external disclosures or sales (past or planned): {e.g., None found
  in git; confirm no external demos, pitches, or WG submissions}
- Contributors to novel mechanism: {names from commit/PR/doc, excluding reviewers}
- Target product / competitor act & best embodiment: {summary}
**Recommended:** Confirm the snapshot above, or note any external event/date.

**Q2 - {Short branch title, e.g., Irreducible Mechanism vs. Baseline}:**
{Specific contrast + consequence for Claim 1 breadth.}
**Recommended:** {Proposed irreducible mechanism.}
```

## 6. What Corporate Patent Counsel Weighs

Only a subset of disclosures are selected for patent filing. Counsel weighs
ten factors with no fixed formula, and Stage 1 often **stops after the
disclosure** so counsel can compare multiple disclosures and choose which to
file, combine, hold as trade secrets, or defensively publish. Raise any weak
factor openly during the grill:

* **Novelty:** Is the mechanism new and non-obvious, and how crowded is the
  field? Put the closest known approach and factual difference in `Related
  Technology`.
* **Technical details:** Is the write-up enabling or merely conclusory? Put
  data structures, flows, and a worked example in `Details of Invention`.
* **Commercialization:** Is it in launched or planned functionality, and is it
  a distinguishing feature? Record in `Use of Invention by {Organization}`.
* **Revenue:** Is it tied to revenue or market relevance? Record in `Use of
  Invention by {Organization}`.
* **Detectability:** Can external use be observed, or is it "under the hood"?
  Put the black-box detection protocol in `Use of Invention by Others`.
* **Maintain confidentiality:** If use is undetectable or hard to enforce, is
  trade secret protection better? Note in `Use of Invention by Others`.
* **Competitive landscape:** How mature is the area and who else would adopt
  it? Record in `Use of Invention by Others` and `Technology Area`.
* **Overlapping coverage:** Do sibling disclosures or patents already cover
  related features? List in the working note.
* **Timing:** Was it submitted before any public paper, launch, or talk?
  Record dates in the working note.
* **Evolving case law:** Would claims face eligibility headwinds? Keep the
  disclosure focused on concrete system mechanics.

## 7. Phase 1D: Drafting Deliverables & Stopping Gate

Once the grill frontier is settled, load `stage1_templates.md`, write the
seven-section Invention Disclosure and the separate Working Note, and run the
validation commands in `SKILL.md` on both files.

Draft before the frontier is settled in two cases only: the same-day
provisional of branch 1, and an explicit user request for an immediate
first-pass draft. In a first-pass draft, every unverified point carries an
`[Open: ...]` marker, and the grill continues afterwards.

Then stop: the Stage 1 stop gate is in `SKILL.md`.

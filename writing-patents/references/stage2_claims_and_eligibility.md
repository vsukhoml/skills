# Stage 2A: USPTO Claim Construction, Statutory Strategy & Eligibility Audit

Claims are the legal metes and bounds of a patent (`35 U.S.C. § 112(b)`). Draft
the complete claim set first: every word in the specification and every
reference numeral in the drawings exists to support and enable the claims.
Keep the draft in a claims-only working file (numbered claims and nothing
else) until the specification exists; the claims then move under `# CLAIMS`
in `<slug>_application.md`. The set is not final at that point; the Stage 2B
closing pass reopens it.

* WM = WIPO Patent Drafting Manual, 2nd edition; printed page numbers. A
  practice cited to WM is a drafting convention, not a USPTO rule. Where the
  manual states it for another office, the text names that office.
* Claim format for PCT and EPO filings is in `foreign_filing_pct.md`.

## Contents

- [Starting from an existing disclosure (with or without a working note)](#starting-from-an-existing-disclosure-with-or-without-a-working-note)
- [Designing the claim set](#designing-the-claim-set)
- [1. Fee-Optimal Claim Set Architecture (`37 CFR 1.16(h)-(j)`)](#1-fee-optimal-claim-set-architecture-37-cfr-116h-j)
- [2. The 4-Tier Dependent Claim Pyramid](#2-the-4-tier-dependent-claim-pyramid)
- [3. Twelve Claim Rules and Conventions](#3-twelve-claim-rules-and-conventions)
- [4. Hostile USPTO Examiner Self-Audit (Before and After the Specification)](#4-hostile-uspto-examiner-self-audit-before-and-after-the-specification)

## Starting from an existing disclosure (with or without a working note)

When Stage 2 starts from an existing detailed disclosure, rather than right
after a Stage 1 session:

1. **Check authority and dates before drafting:** If the disclosure was
   written in an employer or funded setting, ask the user to confirm they are
   authorized to self-file (as assignee, independent owner, or under a written
   employer release). Ask whether any publication, launch, sale, or standards
   submission happened after the disclosure was written (`35 U.S.C. § 102`).
2. **Synthesize the blueprint if no working note exists:** Do not force the
   user back through Stage 1. Start `<slug>_working_note.md` from the
   template in `stage1_templates.md` and fill the eight fields of its claim
   strategy blueprint from the disclosure: Commercial purpose; Recommended
   filing vehicle (if pursued); Single actor; Claim 1 core (method); Core vs.
   optional features; Best embodiment; Statutory classes; Dependent fallback
   layers. Put each `§ 112(a)` detail that the disclosure lacks under "Open
   questions". Get the user's confirmation in one turn before drafting the
   full claim set.

## Designing the claim set

Start from the confirmed claim strategy blueprint. Derive Claim 1
in this order, then build the set in sections 1 and 2.

1. **Strip an embodiment claim.** Write one claim to the implementation as
   built. Delete every element the mechanism works without, replace each
   remaining term with the broadest term the inventor agrees still names a
   working variant, and drop adjectives that do no work. The examiner has no
   duty to say that a claim is too narrow (WM p. 88-90, 94).
2. **Keep every necessary feature.** Claim 1 contains every feature the
   description presents as necessary for the mechanism, and the description
   must not call a feature necessary unless every independent claim has it.
   Reason: an examiner can require the feature in the claim, and the
   description often cannot be broadened after filing. Scope: stated for the
   EPO; the standard varies by office (WM p. 71, 94-95).
3. **Ladder and rank the elements.** For each element, list its terms from
   the embodiment term up to the broadest supported term, plus equivalents,
   and note how well the description supports each level. Claim 1 takes the
   broadest supported term; dependent claims step back down. Rank all
   elements, removed ones included, by importance to the applicant
   (allowance, commercial value, enforcement). Write dependent claims in that
   order, with mutually exclusive alternatives last (WM p. 71-73).
4. **Claim the novel component alone.** If one component is itself new, the
   principal claims recite only what makes up that component; the claim to
   the device around it is an additional claim. Add an independent claim on
   a second point of novelty only when it has commercial significance of its
   own or the prior art is unclear (WM p. 89-90).
5. **Read the claim on two targets.** Every element of at least one claim,
   preferably Claim 1, is present in the applicant's own product. Claim 1
   also reads on the competitor act named in the Stage 1 blueprint when that
   act is not prior art: narrower than the known prior art, broader than
   competing products (WM p. 97-98, 108).
6. **Match breadth to what the description shows works.** For each generic
   term, the description gives a reason to believe every covered variant
   works. If only one way to reach a claimed result is disclosed, recite that
   way. Do not use a generic term that covers a variant the inventor knows
   fails (WM p. 51-53, 99-100).
7. **Draft literally.** Choose the term that literally covers the known
   alternatives. Do not rely on the doctrine of equivalents; it is
   unpredictable and some jurisdictions lack it (WM p. 109).
8. **Cover every embodiment.** Map each embodiment in the description and
   drawings to a claim. If no claim covers one, broaden a claim where support
   allows, delete the embodiment, or relabel it as background or as an
   example useful for understanding. In the US, unclaimed disclosed subject
   matter may be treated as dedicated to the public (WM p. 94-95).

## 1. Fee-Optimal Claim Set Architecture (`37 CFR 1.16(h)-(j)`)

Unless the user explicitly authorizes excess-claim surcharges, target the
standard USPTO basic-fee envelope of **at most 3 independent claims and at most
20 total claims** with **zero multiple-dependent claims**:

* **Claims 1 to 7 (Claim 1 independent, 6 dependent): method or process.**
  Preamble `A computer-implemented method comprising:` or
  `A method performed by a security controller, comprising:`. Covers use or
  execution of the process (`§ 271(a)`), operational services, and
  method-level inducement (`§ 271(b)`).
* **Claims 8 to 14 (Claim 8 independent, 6 dependent): system, apparatus, or
  machine.** Preamble
  `A system comprising: one or more processors; and one or more memories...`
  or dedicated hardware blocks. Covers making, selling, offering to sell, or
  importing devices before a customer runs the method.
* **Claims 15 to 20 (Claim 15 independent, 5 dependent): manufacture or
  complementary actor.** A non-transitory CRM (*Beauregard*) claim,
  `A non-transitory computer-readable medium storing instructions that...`,
  covers software distribution, SDKs, firmware images, and app downloads
  directly (`§ 271(a)`). A complementary-actor claim covers the opposite side
  of a client-server or TX-RX protocol.

> **Strategic substitution for 3rd independent claim:** When a protocol has two
> commercially distinct sides (e.g., *Encoder* vs. *Decoder*, *Host SoC* vs.
> *Security Chip*, *Provisioning Server* vs. *Client Device*), ask whether the
> 3rd independent claim should be a *Beauregard* CRM claim or an independent
> claim from the **second actor's single-entity perspective**. A claim to a
> different endpoint can draw a restriction requirement (`35 U.S.C. § 121`),
> which forces an election and a divisional with new fees. Choose the
> complementary-actor claim only when that endpoint matters commercially.

Conventions for independent claims and preambles (WM):

* Data structure claim: when the mechanism includes a new data structure, an
  independent claim can recite a memory storing the data structure for access
  by a program, with each data object as an element. The manual gives this
  US format as a Lowry claim; accepted formats vary by country (WM p. 86).
* The preamble names the environment and can narrow the claim. Do not recite
  as an element the thing the claimed product works with; a seller of the
  product alone then does not infringe (WM p. 43-44).
* "For" in a product preamble means "suitable for". A known product suitable
  for the stated use anticipates, so do not rely on the purpose for novelty.
  Scope: many jurisdictions; no US statement in the manual (WM p. 78-79).
* Avoid "an X in a Y", which leaves unclear whether X or all of Y is claimed.
  Write "a Y with an X" or "an X for a Y", and first ask whether Y is needed
  at all. Scope: many jurisdictions (WM p. 93-94).

## 2. The 4-Tier Dependent Claim Pyramid

Never cram secondary optimizations or implementation specifics into Independent
Claim 1: every extra word there is a free **non-infringement escape hatch**
for competitors. Keep Claim 1 to the **minimum viable point of novelty + `§ 101`
practical application**, and build a defensive fallback pyramid in dependent
claims. Each dependent claim must add a limitation that could distinguish
prior art by itself. When the base claim is rejected and a dependent claim is
not, the examiner states that the dependent claim would be allowable if
rewritten in independent form (MPEP § 707.07(j)), which is the shortest path
to allowance. A dependent claim that names a routine choice ("wherein the
processor is a CPU") never earns that statement. The four tiers are:

1. **Tier 1 — Core Sub-Mechanisms (Claims 2–3, 9–10, 16–17):**
   Specific sub-steps of the core mechanism that provide ready-made Examiner
   amendment fallbacks if broad prior art surfaces under `§ 102 / § 103`, while
   enhancing Claim 1 breadth via **claim differentiation**.
   Chain a dependent claim to another dependent claim only when it narrows
   the same element (genus -> species: `wherein A is A1`, then
   `wherein A1 is A11`) or has no meaning without that parent (WM p. 72-73).
2. **Tier 2 — Competitor Design-Around Forks (Claims 4–5, 11–12, 18):**
   Sibling dependent claims (each depending directly on Claim 1, **not** chained
   linearly!) covering mutually exclusive or alternative embodiments discovered
   in Stage 1 (e.g., Claim 4 covers hardware-enclave execution; Claim 5 covers
   split cryptographic verification).
   Each independent fallback feature depends directly on its independent
   claim, so it can be moved up alone. The manual advises against hanging
   every dependent claim from Claim 1 (WM p. 74-75); the Tier 1 ladders and
   the Tier 4 chain answer that. The description, not the claim tree, carries
   the feature combinations (fallback ladder in
   `stage2_uspto_specification_and_drawings.md`).
3. **Tier 3 — Bounds, Data Formats & `§ 101` Anchors (Claims 6, 13, 19):**
   Concrete bit layouts, protocol handshakes, complexity/latency/memory bounds,
   or hardware coupling details that cement `§ 101` Step 2A Prong Two practical
   application and strengthen the answer to an *Alice* challenge.
   Every claimed parameter or bound needs a test method in the description
   or one known in the art. Scope: many jurisdictions; the EPO examines such
   claims closely (WM p. 80-81).
4. **Tier 4 — Flagship Commercial "Picture Claim" (Claim 7, 14, 20):**
   A deeper chain (`1 -> 2 -> 6 -> 7`) reciting the exact combination shipped in
   the flagship product — narrowest scope, and so the claim least exposed to prior
   art in litigation.

## 3. Twelve Claim Rules and Conventions

### Rule 1: Numbering & One-Sentence Grammar (`37 CFR 1.75`, MPEP § 608.01(m))
* Number claims consecutively with Arabic numerals and a period: `1.`,
  `2.`, ..., `20.` — **never** bracketed `[1]` (triggers Patent Center DOCX
  validator warning). Word list numbering is acceptable, and the USPTO DOCX
  template uses it; `AUTONUM` fields are rejected. Do not put the word
  "claim" in the number.
* **Single-sentence rule:** Every claim MUST begin with one capital letter after
  the claim number and end with **one single period at the very end** of the
  claim. Separate clauses with semicolons (`;`), placing `; and` before the
  final clause. Never put internal periods inside a claim!
* Layout: a comma after the preamble, a colon after the transitional phrase,
  and each element or step on its own indented line (WM p. 46-47, stated
  there for the US).

### Rule 2: Transitional Phrases (Open Scope by Default)
* Use **`comprising:`** (open-ended: an infringer adding extra steps or modules
  still infringes!) in virtually all electrical, software, mechanical, and
  firmware claims.
* Use **`consisting of:`** (closed) or **`consisting essentially of:`**
  (semi-closed) **only** in rare chemical/materials compositions or when an
  unclaimed element destroys novelty, and state why explicitly.
* Before using a closed phrase to get past a reference, try a clarifying
  limitation with `comprising`. A closed phrase may restore novelty while
  the office still cites the reference for obviousness (WM p. 45).

### Rule 3: Strict Antecedent Basis (`35 U.S.C. § 112(b)`)
* Introduce every countable noun element the **first** time with **`a`**,
  **`an`**, or **`one or more`** (or plural without article for
  uncountable/plural sets, e.g., `instructions`).
* Refer back to that exact element on every subsequent mention with **`the`**
  using the **exact same noun phrase** (`a routing policy` -> `the routing
  policy`, never switching silently to `the policy rule` or `the router table`).
* Prefer modern **`the`** over archaic **`said`**.
* When two instances of the same noun type exist, distinguish them cleanly at
  introduction: `a first cryptographic key` ... `a second cryptographic key` ->
  `the first cryptographic key` / `the second cryptographic key`.
* In dependent claims (`2. The computer-implemented method of claim 1, ...`),
  verify every `the {element}` has prior antecedent basis in Claim 1 or an
  intervening parent claim in the chain!
* For a minimum count, name each instance: `a first, a second, and a third
  antenna`. For pairs, write `each emitter comprising a respective receiver`.
  Do not add "different from the first" to a second element (WM p. 92, 95-96).
* Spell out each abbreviation at its first use in the claims, even when the
  description defines it (WM p. 92).

### Rule 4: Single-Entity Direct Infringement (`35 U.S.C. § 271(a)` / *Akamai*)
* Under *Akamai*, direct infringement of a method claim requires **every**
  step to be performed by, or attributable to, **one single entity** (another
  party's step is attributable only through direction or control, or a joint
  enterprise).
* ❌ **Divided-infringement trap:** `"transmitting, by a client device, a token
  to a server; validating, by the server, the token; and unlocking, by the
  client device, a resource."` (Neither the client vendor nor the server
  operator performs all three steps!)
* ✅ **Single-entity fix (server perspective):** `"receiving, by a server system
  from a client device, a token; validating, by the server system, the token...;
  and transmitting, by the server system to the client device, an authorization
  grant configured to unlock a resource."`
* Product claims follow the same rule. A system claim that mixes parts sold
  by different parties is directly infringed by neither seller. Write one
  independent claim per party (supplier, client, server) that names the
  counterpart only as environment, for example
  `adapted for coupling to a {counterpart}`.
* A combined-system claim may be kept as an additional claim for the case
  where one party makes or sells the whole system. It is never the only
  claim. The manual keeps one next to the single-actor claims (WM p. 102-105).

### Rule 5: No Unintended `§ 112(f)` Means-Plus-Function (*Williamson*)
* Under *Williamson v. Citrix*, reciting **`means for`** or **nonce words**
  (`module for`, `mechanism for`, `unit for`, `element for`, `device for`,
  `component for`; the list follows MPEP § 2181, and `logic for` is added by
  this skill as a caution) paired with functional prose can be read as
  invoking `§ 112(f)` (a rebuttable presumption): the claim is then narrowed
  to the structure/algorithm in the spec, and for software, if any sub-step
  lacks an explicit flowchart/algorithm in the spec, the claim **risks being
  held indefinite under `§ 112(b)`**.
* **Default rule:** Avoid all nonce words in System/Apparatus claims. Recite
  recognized hardware structure (`one or more processors; and one or more
  memories storing instructions that, when executed by the one or more
  processors, cause the system to perform operations comprising: ...`, or
  specific hardware circuits: `a Serial Peripheral Interface (SPI) controller`,
  `an Advanced Encryption Standard (AES) cryptographic core`, `a comparator
  circuit`).
* **Intentional `§ 112(f)` exception:** A deliberate `means for` claim is
  allowed as an additional claim only, and only when the description gives
  structure or an algorithm (a numbered flowchart and its steps) for every
  recited function. Reason: the manual treats a mixed set as a normal
  option, because the two claim types are read differently. It also warns
  that an opponent then argues that described structure, including drawing
  detail, is essential; describe only the structures that perform the
  function (WM p. 53-54). The default above stays for all other claims.
* Functional wording without `means` (`a fastener`, `a heater`, a trailing
  `configured to` clause) can broaden a structural term. Use it only where a
  skilled person could implement the function without inventive skill, and
  check the claim against Rule 7 (WM p. 53, 72).

### Rule 6: *Beauregard* CRM Eligibility (`non-transitory`)
* Always write: **`A non-transitory computer-readable medium storing
  instructions that, when executed by one or more processors, cause the one or
  more processors to perform operations comprising:`**.
* Never omit **`non-transitory`** — omitting it encompasses transitory
  propagating electromagnetic waves and triggers an immediate `35 U.S.C. § 101`
  rejection under *In re Nuijten* (MPEP § 2106.03)!

### Rule 7: Surviving `35 U.S.C. § 101` (*Alice* Step 2A Prong Two)
* **Never claim the result; claim the technical mechanism that achieves it.**
* **USPTO practice (`89 FR 58128`, July 2024; `2025-08-04` § 101 memo; *Ex
  parte Desjardins*, Nov. 2025; `2025-12-05` MPEP update, all read in full):**
  Examiners are instructed not to treat AI limitations that cannot practically
  be performed in the human mind as mental processes, to distinguish claims
  that merely "involve" training from claims that "recite" mathematical
  equations, to analyze the claim as a whole at Step 2A Prong Two without
  requiring a magic `"thereby..."` clause, and to issue a `§ 101` rejection
  only when ineligibility is more likely than not (`> 50%`). *Desjardins*
  (`MPEP §§ 2106.04(d), 2106.05(a)`) confirms that improving how a model is
  trained or stored improves computer functionality, while `MPEP §
  2106.04(d)(1)` warns that a conclusory bare assertion of improvement in the
  specification without technical explanation does not suffice.
* ❌ **Weak candidate (abstract claim):** `"receiving a query; applying a machine
  learning model to select an execution workflow based on predicted cost and
  quality; and returning a response."` (Recites an abstract mental/mathematical
  routing idea on generic computer parts.)
* ✅ **Stronger Prong-Two candidate:** `"receiving, at an orchestration engine, a
  request during active execution of a first execution harness holding an
  abstract syntax tree (AST) state graph in volatile memory; computing a
  differential state checkpoint encoding modified nodes of the AST state graph
  relative to a prior checkpoint; selecting, using a trained contextual routing
  model taking a structural embedding of the differential state checkpoint and a
  fixed-dimension capability vector of candidate models, a second execution
  harness; and instantiating the second execution harness from the differential
  state checkpoint without re-executing completed nodes of the AST state
  graph."` (Concrete state transformation plus a memory and compute
  improvement to computer operation.)

### Rule 8: Zero `§ 112(b)` Indefinite Phrasing in Claims
* **Strictly forbidden inside claims:**
  * Exemplary / open phrases: `for example`, `e.g.`, `i.e.`, `such as`, `etc.`,
    `or the like`, `including but not limited to`.
  * Optional / aspirational qualifiers: `optionally`, `preferably`, `ideally`,
    `may`, `can` (inside method steps; use `configured to` only on structural
    components).
  * Trademarks or proprietary brand names (MPEP § 2173.05(u): write `an
    append-only distributed database`, never `Spanner`).
  * Unanchored relative terms and terms of degree (`fast`, `large`, `optimal`,
    `lightweight`, `substantially`, `approximately`). Such a term is
    acceptable when it is anchored to another claimed element
    (`the first X is longer than the second X`) or when the description gives
    an objective standard or test method for it; a number is one way, not the
    only way (MPEP § 2173.05(b); WM p. 92-93). Reason: a bare term draws an
    objection and cannot distinguish prior art (test methods: Tier 3).
  * Ambiguous `and/or` in claims — write `one or more of A, B, or C` or `at
    least one of A or B` (and define `"at least one of A or B"` in the
    Specification's terminology section as covering `A alone, B alone, or both A
    and B` to avoid *SuperGuide* conjunctive construction!).
  * A bare `A or B`: say which sense is meant. Inclusive:
    `at least one of A or B`. Exclusive: `either A or B` (WM p. 51).
  * Commercial advantages, and references to the description or drawings
    such as `as shown in FIG. 4` (WM p. 40, 97).
* Alternatives (WM p. 51-53): `selected from the group consisting of X, Y,
  and Z` means one member at a time unless the claim adds
  `and combinations thereof`. If one member is in the prior art, the whole
  claim lacks novelty; when the novelty of one member is unsure, split the
  members into separate dependent claims.
* Negative limitations (`non-X`, `excluding X`): use one only when positive
  features cannot define the subject matter as clearly or would limit the
  claim unduly. The exclusion needs a basis in the application as filed, so
  describe the excluded variant before filing (WM p. 97).

### Rule 9: Active Step Recitation & Positive Linking
* Begin every method operation with an active gerund (`receiving`, `extracting`,
  `computing`, `verifying`, `writing`, `transmitting`), and explicitly tie each
  new element to prior elements (*"generating, based on **the** challenge nonce
  and **the** hardware root key, a session key"* — never leave floating,
  disconnected elements that perform no work!).
* Step order: steps are presumed to occur in any order unless the claim says
  otherwise, for prior art and for infringement. State an order only where
  the mechanism needs it, and ask whether each step is always necessary.
  Scope: many jurisdictions (WM p. 78).
* A claim body recites at least two elements and states how they interrelate
  (WM p. 49). Write each relationship into the description too: prior art is
  often overcome by defining how recited elements interoperate, and a
  relationship not disclosed at filing cannot be added (WM p. 105-106).

### Rule 10: Dependent Claim Syntax & Parent Ordering (`37 CFR 1.75(c)`)
* Every dependent claim must: (1) reference a **single** preceding claim number
  (`< N`), (2) repeat the exact statutory class preamble (`The
  computer-implemented method of claim 1,`), and (3) further narrow the parent
  claim (`further
  comprising:` to add a new step/element, or `wherein the {parent_element}
  comprises:` / `wherein {parent_gerund_step} comprises:` to narrow an existing
  one).
* Never write a dependent claim that replaces or removes an element of its
  parent claim (`§ 112(d)` improper dependent claim).
* Use `wherein` for a result only when the result necessarily follows from
  the structure or step already recited (WM p. 48-49).

### Rule 11: Parallel Mirroring Across Statutory Classes
* Keep Independent Claim 8 (System) and Independent Claim 15 (CRM) substantively
  parallel in scope to Independent Claim 1 (Method) so all three classes share
  the same prior-art defense and specification support, adapting only the
  statutory preamble (or intentionally scoping Claim 15 to the complementary
  protocol endpoint when agreed).

### Rule 12: Zero Reference Numerals in US Claims (Default)
* Unlike European practice (EPC Rule 43(7)), standard US practice **omits**
  drawing reference numerals `(102)` from claims. MPEP § 608.01(m) permits
  parenthesized reference characters and says they have no effect on claim
  scope, but US practitioners leave them out. If preparing a dual US + PCT/EP
  claim set on request, note where reference signs can be inserted for EPO
  entry.

## 4. Hostile USPTO Examiner Self-Audit (Before and After the Specification)

This is the only copy of the claim self-audit. Run it on the draft claim set
before Stage 2B, and again in the Stage 2B closing pass on every claim that
changed. Put on a skeptical Primary Examiner's hat and run every test:

1. **`§ 101` Rejection Test:** Can an examiner summarize Claim 1 as *"collect
   data -> analyze data with math/ML -> output result"*? If yes, pull one
   concrete structural/state/hardware mechanism up from Tier 1 into Claim 1.
2. **`§ 103` KSR Combination Test:** In a self-filing, first run a
   generic-term search for the closest known scheme (the search rule in
   `SKILL.md` allows it; never paste the claim or the novel combination) and
   log each material hit for the IDS, or record in the audit report that no
   search was run and Claim 1 is aimed only at the baselines the inventor
   named. Then: could an examiner combine Known Baseline A
   + textbook Paper B to hit every limitation of Claim 1? Verify Claim 1 recites
   the **interlocking interface** between components, not just a laundry list of
   parts.
3. **Competitor Workaround Test:** Read Claim 1 word-by-word: which single word
   can a competitor delete or substitute in 1 afternoon of coding to escape
   literal infringement? Broaden that noun, or move the narrow species to a
   dependent claim. Then test the minimum: removing any limitation of Claim 1
   makes it read on a known baseline or lose eligibility; an optimization
   that fails this test moves to a dependent claim.
4. **`§ 112(b)`, `§ 112(f)` & Format Scan:** Run the linter (validation
   commands in `SKILL.md`) with `--mode claims` on the claims-only file
   while no specification exists, and with `--mode uspto` on
   `<slug>_application.md` afterwards. Confirm that every `the X` has an
   antecedent, that each claim is one sentence, and that no forbidden claim
   word (Rule 8) or unintended nonce word (Rule 5) remains.
5. **`§ 271(a)` Actor Scan:** Confirm one entity executes 100% of Claim 1 and
   of every other independent claim, except an additional combined-system
   claim kept under Rule 4. Confirm that no product claim recites its
   environment as an element.
6. **Restriction Test (`35 U.S.C. § 121`):** Would an examiner treat any
   independent claim as a distinct invention that needs a separate search, for
   example a different endpoint or a method that a different apparatus could
   perform? If yes, expect to elect one group and file a divisional.
7. **Fallback Test (`35 U.S.C. § 132(a)`):** For each Claim 1 element, name the
   narrower term you would amend to. Each of those terms must be written into
   the specification before filing, because nothing can be added afterwards.
   Name also the relationship between elements that you would add (Rule 9),
   and confirm the description states which fallback features combine.
8. **Necessary-Feature Test:** Every feature the description presents as
   necessary is in every independent claim, or the description is reworded
   (design step 2).
9. **Breadth and Read Test:** For each generic term in Claim 1, point to the
   description text showing that the covered variants work. Confirm that a
   claim reads on the applicant's product and that Claim 1 reads on the
   competitor act from the Stage 1 blueprint (design steps 5 and 6).
10. **Term Test:** Read each claim term for its literal meaning and its
    meaning in the art. The description defines every term that is new,
    ambiguous, or has several meanings (WM p. 91-92). Every relative term is
    anchored and every claimed parameter has a test method (Rule 8).
11. **Element Test:** Each independent claim body has at least two elements
    and states how they interrelate; step order only where needed (Rule 9).

### Linter findings that need judgment (claims)

The claim checks are lexical heuristics. `patent_lint.py --list-rules` prints
every rule code with its severity and topic. Fix a finding, or record it in
the cover note under "Accepted linter findings" with a one-line reason. These
three need judgment (the specification codes are in
`stage2_uspto_specification_and_drawings.md`):

* **`USPTO-112B-ANTECEDENT`:** A `the X` has no earlier `a X`, `an X`, or
  `one or more X` in the claim or its parent chain. Fix: introduce the
  element first, or repeat the exact introduced noun phrase (Rule 3). Accept
  only when the introduction exists and the heuristic missed it; quote it in
  the reason.
* **`USPTO-271-ACTORS`:** The steps of one claim name more than one actor, so
  no single party may perform every step. Fix: rewrite every step from one
  actor's viewpoint (Rule 4). Accept only when every other name is a
  counterpart that performs no step, or for the additional combined-system
  claim that Rule 4 permits.
* **`USPTO-112F-NONCE`:** A phrase such as `module for` or `unit for` may
  invoke `§ 112(f)`. Fix: recite processor, memory, or circuit structure
  (Rule 5). Accept only in a deliberate extra `means for` claim whose every
  function has structure or a numbered algorithm in the description.

### Audit report format

Report each audit run in this form. Use it also when the user asks only for
an audit of a claim set they supply.

```markdown
### Claim audit: {claim_set_name} ({audit_stage})

**Claim {claim_number}** ({claim_type}; depends on {parent_claim})
* Findings: {test_or_rule_code}: {finding_text}
* Proposed rewrite: {rewritten_claim_text}
* Open questions: {question_for_inventor}

**Set-level findings**
* Fee envelope: {independent_count} independent, {total_count} total
* Statutory classes and mirroring: {class_findings}
* Single actor and restriction risk: {actor_findings}
* Fallback coverage: {fallback_findings}
* Linter ({linter_mode}): {blocking_count} BLOCKING, {check_count} CHECK
```

* Write one block per claim, in claim order. Write "None." for an empty
  entry and "No change." when no rewrite is proposed. A claim that only
  mirrors an audited claim in another statutory class gets one line:
  "Mirror of claim N; same findings."
* Each finding names a test above, a rule of section 3, or a linter rule
  code. Each proposed rewrite is the full claim text, never a fragment.

### User stop between Stage 2A and Stage 2B

After the first audit run, present the full claim set and the audit report,
then stop. Write the specification only after the user confirms the claim set
or supplies changes; re-audit every changed claim first. Reason: the
specification is built outward from the claims, so a late change to Claim 1
forces a rewrite. Skip the stop only for the same-day provisional (emergency
variant in `filing_package_and_checklists.md`), which has no claim set.

The claim set is still not final. After the description is written, the
closing pass in `stage2_uspto_specification_and_drawings.md` reopens it.

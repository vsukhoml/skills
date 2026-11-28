# Stage 1D: Invention Disclosure & Working Note Templates

Load this reference **only after** the Stage 1 grill frontier in
`stage1_grill_and_disclosure.md` is settled. Two exceptions: the user
explicitly asks for an immediate first-pass draft (marker rule in section 2),
or the user asks to lint or revise an existing disclosure. A same-day
provisional for an imminent bar does not use these templates; it follows the
provisional procedure in `filing_package_and_checklists.md`.

Citation key: WM = WIPO Patent Drafting Manual, 2nd edition; printed page
numbers.

## 1. Two Separate Stage 1 Files

Always produce two separate Markdown files so the disclosure is concise while
strategy and counsel/self-filing metadata stay isolated:

1. **Deliverable 1, Invention Disclosure (`{slug}_disclosure.md`):** Contains
   **only** the seven sections of *Method and Apparatus for Patent
   Disclosures*. Sub-headings inside `Details of Invention` are allowed; do
   not add any other top-level sections.
2. **Deliverable 2, Working Note (`{slug}_working_note.md`):** Holds
   inventors, ownership and disposition status (corporate counsel triage vs.
   cleared for self-filing), per-event disclosure dates, related disclosures,
   the eight-field claim strategy blueprint (including core vs. optional
   feature ranking; Stage 2A reads the fields by name), and open questions.

## 2. Authoring Rules for the Disclosure

* **Answer-first opening & problem without solution (`R2, R7, R16`):** Open
  `Problem` with measurable failure or cost quantities and units, marking each
  quantity's provenance (`measured`, `calculated`, `estimated`, or `not
  measured` per `R8`). Never write unrun estimates in the past tense.
* **Unbiased baseline disqualifiers (`R10, R12, R24`):** In `Related
  Technology`, list each closest known baseline (product, paper, standard, or
  internal baseline), give at least one dimension where a simpler baseline is
  cheaper (such as metadata size), and state each baseline's objective
  technical disqualifier without disparagement. Prefer a structured bulleted
  list by default; include a compact comparison table (`<= 5` columns) only
  when human reviewers benefit from a side-by-side matrix.
* **Enablement-grade prose & single vocabulary (`R5, R13-R15, R25-R32`):**
  Write 15-to-25-word active-voice sentences naming the acting component and a
  concrete verb (`"the controller latches..."`, not `"is latched"`). Keep one
  canonical noun phrase per component (`R25`), disambiguate overloaded words
  on first use (`"TPM-sealed key"`, not bare `"seal"`), explain behavior in
  domain words before citing code symbols, and omit synthetic stagecraft
  (`"serves as"`, `"underscoring"`, `"not merely X, but Y"`).
* **Source-backed diagrams (`tech-docs-diagrams` `D1-D8, D11`):** Include at
  least two `mermaid` diagrams in `Details of Invention` (3 to 9 boxes; about
  11 down a column or 3 side by side print without wrapping, and the
  builder wraps labels and turns the layout beyond that; at
  most 12 arrows, 1-to-5-word labels, double-ended `<-->` wherever flow is
  bidirectional): (1) a system or trust-boundary diagram and (2) an
  end-to-end operational flow or sequence diagram.
* **Facts, not legal conclusions:** Describe what differs from the closest
  known approach and what technical effect it produces. Leave legal labels
  (`"patentable"`, `"novel"`, `"non-obvious"`, `"infringes"`) out of the
  disclosure.
* **Implementation depth for both counsel triage and Stage 2 self-filing:**
  Give enough detail that **either** corporate counsel can judge filing value
  **or** a later Stage 2 session can draft a `35 U.S.C. § 112(a)` specification
  directly from the disclosure (`patent_lint.py` warns below 300 words in
  `Details of Invention`). Detail the features that differ; well-known parts
  need only their name (WM p. 28). Include the best embodiment known to the
  inventor without labeling it `"preferred"` or `"best"`.
* **Keep core-vs-optional ranking in the working note only:** In the
  disclosure, write `"in some implementations"` or `"can"`, never `"required"`,
  `"essential"`, `"indispensable"`, or `"must"` (WM p. 152). A provisional
  application may be filed directly from the disclosure, and at the EPO and in
  China a feature called essential as filed cannot later be removed from an
  independent claim (WM p. 139).
* **Markers (the only three in this skill):**
  * `{INVENTOR_CONFIRM: ...}`: a technical detail or alternative you proposed
    that the inventor has not yet confirmed (WM p. 35).
  * `{APPLICANT_FILL: ...}`: a fact that only the applicant can supply, such
    as a name, date, or number. Never invent one.
  * `[Open: ...]`: a point that the grill has not settled. Use it only in a
    first-pass draft that the user explicitly asked for before the grill was
    settled. Mark every unverified point, and list each one under "Open
    questions" in the working note.
  * Resolve every `{INVENTOR_CONFIRM: ...}` and `[Open: ...]` marker before
    final delivery where the inventor can answer. A point the inventor
    cannot confirm stays marked and follows the unconfirmed-point rule of
    the grill reference; never describe it as "not yet confirmed" in the
    disclosure prose, which would be filed with it.
* **Title:** Short and specific, naming the mechanism for internal triage
  (avoid `"System and method for ..."`). Stage 2 adjusts the title for a filed
  application so it names the subject matter without reciting the inventive
  feature.
* **Corporate firewall:** Unless `--independent` applies, cite zero
  third-party patent numbers and zero patent validity or infringement
  characterizations. Never fabricate names, dates, or citations.

## 3. Exact Deliverable 1 Template (7-Section Disclosure)

````markdown
# {Short, specific title naming the mechanism; avoid "System and method for"}

## Problem

{2-4 crisp paragraphs stating the concrete technical problem, bottleneck,
security gap, or failure mode in conventional systems -- framed strictly
without naming the proposed solution. Quantify the cost (latency, memory,
bandwidth, power, error rate, silicon area, or brownout/fault window) and
state whether each number is measured, calculated, or estimated.}

## Related Technology

{Describe ONLY the closest existing products, publications, standards, or
internal baselines the inventor knows, as a structured list:
- **{Baseline A}:** {How it works, any advantage such as simplicity, and its
  objective technical disqualifier under the problem constraints.}
- **{Baseline B}:** {How it works and its objective technical disqualifier.}
*(Note in Corporate Mode: No proactive patent search performed.)*}

## Details of Invention

### What is different
{1 short paragraph + 3-5 bullet points stating the mechanism that differs from
the closest known approach, why existing approaches do not use it, and the
measured or expected technical effect.}

### System Architecture & Primary Implementation
{Enabling walkthrough using standard technical terms: components, interfaces,
data layouts, bit/packet fields, cryptographic or mathematical formulations,
and state transitions so a skilled engineer can build it. Include the best
embodiment known to the inventor as a concrete example without calling it
"essential" or "preferred".}

```mermaid
flowchart LR
    %% System / Trust-Boundary Diagram (use <--> where flow goes both ways)
```

### Primary Use Case & End-to-End Operation
{Step-by-step worked example with concrete inputs, intermediate states,
fault/edge handling, and outputs.}

```mermaid
flowchart TD
    %% Operational Flowchart or sequenceDiagram
```

### Alternative Implementations & Competitor Design-Arounds
{Bulleted list of 2-4 inventor-confirmed alternatives a competitor might use
to achieve a similar benefit (e.g., client vs. server vs. enclave placement,
alternative encodings or primitives, hardware FSM vs. firmware partitioning,
static vs. dynamic triggers), each worded with "In some implementations, ...".}

## Use of Invention by {Organization_Name, or the inventor's name for an individual}

* **Current or Planned Production Use:** {Product or component name, internal
  vs. external deployment, and the launch window or an `{APPLICANT_FILL: ...}`
  marker.}
* **Strategic Importance & Differentiation:** {Why this solves a recurring
  constraint or differentiates the product.}
* **Quantifiable Engineering Impact:** {Measured or estimated improvements in
  latency, RAM/flash, compute, power, fault resistance, or accuracy.}

## Use of Invention by Others

* **Likely External Adopters / Competitors:** {Industry segments, device
  classes, or ecosystems facing the same constraint.}
* **External Infringement Detection Protocol (Black-Box Test):** {Concrete
  way to observe use without confidential source/RTL access: bus/network
  packet traces, API payloads, binary/ROM descriptors, timing/power curves,
  malformed-input error responses, teardown, or standards conformance. If
  external detection is weak, state that clearly and weigh Trade Secret or
  Defensive Publication.}

## Technology Area

* **Primary Technology Domain:** {Technical field(s) and candidate CPC areas
  if known, e.g., Hardware Security (`G06F 21/`), Cryptographic Protocols
  (`H04L 9/`), ML Inference (`G06N 3/`).}
* **Cross-Domain Applications:** {2-4 adjacent domains where the same
  mechanism applies.}

## Related Industry Standards

{Relevant standards bodies or specs (e.g., IETF, IEEE, 3GPP, FIDO, TCG,
USB-IF, JEDEC, W3C, PCI-SIG) where the mechanism could be essential or useful,
plus any past or planned working-group submissions. Write "None identified" if
inapplicable.}
````

## 4. Exact Deliverable 2 Template (Separate Working Note)

```markdown
> Draft working note for patent counsel triage or Stage 2 self-filing. Not a
> legal opinion.

# Working note: {same title as the disclosure}

## Inventors and ownership

* **Inventors:** {One bullet per contributor: name and the specific differing
  feature conceived. Note anyone excluded (e.g., reviewer/manager) and why.}
* **Ownership & disposition status:** {Employer/assignment/grant terms; status
  such as "Submitted for corporate counsel triage", "Independent invention",
  or "Employer release confirmed for self-filing: {APPLICANT_FILL: ref}".}
* **Target territories:** {e.g., US only, US + EP + JP, or PCT.}

## Dates and disclosure status

* **Conception, first internal doc, first working prototype:** {dates or
  `{INVENTOR_CONFIRM: ...}`}
* **Past external disclosures, sales, public uses, or WG submissions:**
  {"None", or one bullet per event: event type, actor, exact date, audience,
  NDA yes/no, and date evidence.}
* **Planned publication, talk, open-source push, or product launch:** {date or
  "None planned".}

## Related disclosures

{Earlier or parallel disclosures by the same team with overlapping features,
and the applicant's own unpublished patent applications (prior art in EP/CN),
or "None known". No proactive patent search in corporate mode.}

## Claim strategy blueprint

* **Commercial purpose:** {Applicant product and competitor act that Claim 1
  should read on.}
* **Recommended filing vehicle (if pursued):** {Provisional (`37 CFR 1.53(c)`),
  non-provisional (`37 CFR 1.53(b)`), trade secret, or defensive publication,
  with a 1-sentence reason.}
* **Single actor (`35 U.S.C. § 271(a)`):** {Single device or entity performing
  every step of Claim 1.}
* **Claim 1 core (method):** {3-5 plain-English steps stating the minimum
  mechanism that differs from the baseline.}
* **Core vs. optional features:** {Core: required for the technical effect
  (goes in Claim 1). Optional: optimizations and variants (dependent claims
  only). Keep this ranking out of the disclosure text.}
* **Best embodiment:** {Implementation the inventor considers best.}
* **Statutory classes:** {e.g., Claim 1 method, Claim 8 apparatus/system,
  Claim 15 non-transitory CRM or complementary endpoint.}
* **Dependent fallback layers:** {4-6 fallback themes: sub-steps, design-around
  variants, quantitative/protocol bounds, and flagship product combination.}

## Open questions

* {One bullet per unresolved question for the inventor or patent counsel, or
  "None."}
```

## 5. Pre-Delivery Lint & Handoff

Run the validation commands in `SKILL.md` on both files: `--mode disclosure`
for the disclosure and `--mode working-note` for the working note. Stage 1
rules that most often need action, all `CHECK`: `IDF-EXTRA-SEC` (a section
beyond the seven), `IDF-LEGAL-NOTICE` (the draft notice inside the
disclosure body), `IDF-PATENT-CHARACTERIZATION` (infringement or validity
wording about a patent or claim), and `GEN-SAMPLE-NAME` (a sample-looking
name such as "Jane Smith"; confirm it is real), and `WN-NO-NOTICE` (the
working note lacks its one-line draft notice). A marker name quoted in
backticks is not counted as an unresolved marker. Then stop: the Stage 1 stop
gate is in `SKILL.md`.

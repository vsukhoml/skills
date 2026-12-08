# Stage 2B: USPTO Specification, Drawings & Abstract (`37 CFR 1.52-1.84`)

Once the claim set passes the Stage 2A self-audit and the user confirms it
(user stop in `stage2_claims_and_eligibility.md`), draft the specification,
drawings, and abstract outward from the claims, so that every claimed term,
step, alternative, and range is enabled (`35 U.S.C. § 112(a)`) and illustrated
(`37 CFR 1.83(a)`). The claims are a starting point, not a locked input: the
closing pass at the end of section 3 reopens them (WM p. 112).

Citation key: WM = WIPO Patent Drafting Manual, 2nd edition; printed page
numbers. A practice cited to WM is a drafting convention, not a USPTO rule.

## Contents

- [1. Step 1: Build the Claim-to-Figure-to-Specification Matrix](#1-step-1-build-the-claim-to-figure-to-specification-matrix)
- [2. Official `37 CFR 1.77(b)` Specification Arrangement & Formatting](#2-official-37-cfr-177b-specification-arrangement--formatting)
- [3. Detailed Description Requirements (`35 U.S.C. § 112(a)`)](#3-detailed-description-requirements-35-usc--112a)
- [4. Adapting Technical-Writing Rules to USPTO Law & Zero "Patent Profanity"](#4-adapting-technical-writing-rules-to-uspto-law--zero-patent-profanity)
- [5. USPTO Drawings Guide (`37 CFR 1.81, 1.83, 1.84`)](#5-uspto-drawings-guide-37-cfr-181-183-184)
- [6. Abstract of the Disclosure (`37 CFR 1.72(b)` & MPEP § 608.01(b))](#6-abstract-of-the-disclosure-37-cfr-172b--mpep--60801b)

## 1. Step 1: Build the Claim-to-Figure-to-Specification Matrix

Before writing `[0001]`, map every independent and dependent claim limitation
to:
1. Its **Figure & Reference Numeral** (`37 CFR 1.83(a)` requires that every
   feature specified in the claims be shown in the drawings).
2. Its **Enabling Paragraphs** in the Detailed Description (concrete algorithms,
   formulas, data structures, hardware blocks, and 2+ species for every claimed
   genus).

Write the matrix as the **Claim Support Traceability List** of the cover note
`<slug>_cover_note.md` (template in `filing_package_and_checklists.md`), never
in the application body: each claim limitation with its `[00NN]` paragraphs
and `FIG.` numerals, so the applicant or counsel can verify `§ 112(a)` and
`1.83(a)` support quickly.

Then read the matrix in reverse (conventions):

* **Claimed combinations:** Where a claim combines features, point to one
  embodiment that shows them together; the EPO judges support strictly (WM
  p. 40).
* **Embodiments:** Map every embodiment to a claim (design step 8 in
  `stage2_claims_and_eligibility.md`). List each disclosed mechanism that no
  claim covers under "Unclaimed inventions" in the cover note; claiming it
  later needs a continuation or divisional application (WM p. 118).

## 2. Official `37 CFR 1.77(b)` Specification Arrangement & Formatting

Format the USPTO application so it imports cleanly into **USPTO Patent Center
DOCX** (`37 CFR 1.52`, MPEP § 608.01(a)):

* **Section headings:** Plain **UPPERCASE**, no bold or underlining, as
  `37 CFR 1.77(c)` recommends ("should") (in Markdown drafts,
  `# BACKGROUND` in uppercase maps cleanly to Heading 1 for DOCX
  conversion).
* **Sequential paragraph numbering:** Number every specification paragraph
  consecutively with 4-digit zero-padded Arabic numerals in square brackets:
  `[0001]`, `[0002]`, `[0003]`, ... with **zero gaps and zero duplicates**
  across the entire specification up to `CLAIMS` (do **not** put `[00NN]`
  numbers on Claims or on the Abstract).
* **Page breaks (`37 CFR 1.75`, `1.72`):** Start **SPECIFICATION**, **CLAIMS**,
  and **ABSTRACT OF THE DISCLOSURE** on separate pages (mark page boundaries in
  Markdown with `\newpage` or an explicit `<!-- PAGE BREAK -->` comment for DOCX
  export).
* **Page numbers:** Number the pages of the description, claims, and abstract
  consecutively from 1, centered below the text. Markdown cannot carry page
  numbers, so add them in the DOCX; Patent Center adds them when they are
  missing.
* **USPTO rule or convention:** `uspto_drafting_requirements.md` lists the
  format rules stated by the USPTO. Paragraph numbers are "desirable" there,
  not required, and Patent Center only warns when they are missing or out of
  sequence. Number every paragraph anyway.
* **Headings with "invention" (convention; WM p. 113, 115; IP5 CAF v2.0 Annex
  I):** US drafters often prefer `Title` and `Summary` without "invention",
  and the IP5 Common Application Format accepts both. Keep the template
  headings below (`37 CFR 1.77(b)` and the official DOCX template);
  `export_uspto_docx.py` maps short and full forms to the headings Patent
  Center accepts (bare `TITLE` becomes `TITLE OF THE INVENTION`).

### Exact `37 CFR 1.77(b)` Template

The section order follows `37 CFR 1.77(b)`, which lists the sections but
does not fix their heading text. The incorporation-by-reference heading
below is the long-standing one that the exporter and the linter recognise
(the exporter also accepts the short form `INCORPORATION BY REFERENCE`).
`1.77(b)(5)` (read 2026-11-28 on `ecfr.gov`) describes that material as
ASCII plain text files or a Sequence Listing XML file submitted through the
USPTO patent electronic filing system or on read-only optical discs; when
the section is used for anything but "Not Applicable.", name the files,
their creation dates, and their sizes in bytes as that paragraph requires.

Write the application source as `<slug>_application.md`. Fill each placeholder
using the notes that follow the template.

````markdown
# {TITLE OF THE INVENTION -- short and specific, at most 500 chars; see notes}

# CROSS-REFERENCE TO RELATED APPLICATIONS

[0001] {Either: "This application claims the benefit under 35 U.S.C. § 119(e) of U.S. Provisional Patent Application No. {APPLICANT_FILL: 63/XXX,XXX}, filed {APPLICANT_FILL: YYYY-MM-DD}, entitled '{APPLICANT_FILL: Title},' which is incorporated herein by reference in its entirety." OR "Not Applicable."}

# STATEMENT REGARDING FEDERALLY SPONSORED RESEARCH OR DEVELOPMENT

[0002] {Either exact Bayh-Dole 35 U.S.C. § 202(c)(6) grant clause if federally funded, OR "Not Applicable."}

# THE NAMES OF THE PARTIES TO A JOINT RESEARCH AGREEMENT

[0003] Not Applicable.

# INCORPORATION-BY-REFERENCE OF MATERIAL SUBMITTED ON A COMPACT DISC OR AS A TEXT FILE VIA THE PATENT ELECTRONIC SYSTEM

[0004] Not Applicable.

# STATEMENT REGARDING PRIOR DISCLOSURES BY THE INVENTOR OR A JOINT INVENTOR

[0005] {AIA 35 U.S.C. § 102(b)(1)(A) grace-period disclosure statement if applicable, OR "Not Applicable."}

# BACKGROUND

[0006] This specification generally relates to {1-2 broad sentences naming the technical field without narrowing scope, e.g., "hardware-anchored cryptographic state verification in computing systems"}.

[0007] {2-4 short, factual paragraphs describing conventional systems and the objective technical bottleneck (latency, memory, power, bandwidth, fault window). NEVER title this "Prior Art", NEVER disparage third-party products, NEVER admit unpublished internal architectures as prior art (AAPA), and NEVER hint at your solution here.}

# BRIEF SUMMARY OF THE INVENTION

[0008] {Open with a broad aspect mirroring Independent Claim 1 verbatim in declarative prose -- NEVER narrower than Claim 1, NEVER "An object of the present invention is...":
"In one general aspect, this specification describes a computer-implemented method that includes receiving...; computing...; and instantiating..."}

[0009] {Mirror Independent Claim 8 (System) and Independent Claim 15 (Non-Transitory Computer-Readable Medium):
"Other implementations of this aspect include corresponding computer systems, apparatus, and computer programs recorded on one or more non-transitory computer-readable storage devices, each configured to perform the actions of the methods."}

[0010] {Summarize key dependent-claim features using strictly permissive language: "These and other implementations can each optionally include one or more of the following features. In some implementations, ..."}

[0011] {Summarize concrete technical advantages cautiously: "Particular implementations of the subject matter described in this specification can be implemented so as to realize one or more of the following advantages..." -- so no single embodiment is required to achieve every advantage!}

# BRIEF DESCRIPTION OF THE DRAWINGS

[0012] FIG. 1 is a block diagram of an example system architecture for {mechanism}, according to some implementations.

[0013] FIG. 2 is a flow diagram of an example process for {Claim 1 method}, according to some implementations.

[0014] FIG. 3 is a diagram illustrating an example {data structure / protocol sequence / state machine}, according to some implementations.

[0015] FIG. 4 is a diagram illustrating alternative implementations of {design-around mechanisms}, according to some implementations.

[0016] FIG. 5 is a block diagram of an example computing system and hardware environment that can be used to implement the techniques described herein.

[0017] Like reference numbers and designations in the various drawings indicate like elements.

# DETAILED DESCRIPTION

[0018] FIG. 1 shows an example system 100. A request interface 102 passes each request to a checkpoint engine 104, and the checkpoint engine 104 sends a state checkpoint to an execution harness 106. {Continue the enabling disclosure -- see Section 3 below}

<!-- PAGE BREAK -->

# CLAIMS

What is claimed is:

1. A computer-implemented method comprising:
   ...; and
   ....

2. The computer-implemented method of claim 1, wherein ....

...

<!-- PAGE BREAK -->

# ABSTRACT OF THE DISCLOSURE

{Single narrative paragraph, <= 150 words (target 90-135 words), zero paragraph numbers, zero claim legalese.}

# DRAWINGS

## FIG. 1

```mermaid
flowchart LR
    subgraph S["System 100"]
        A[Request Interface 102] --> B[Checkpoint Engine 104]
        B --> C[Execution Harness 106]
    end
```
````

### Notes for filling the template (conventions unless marked)

* **Drawings (`# DRAWINGS`, last section of the source):** Write one
  `## FIG. N` heading and one `mermaid` or `dot` block per figure of the
  brief description. End each node label with its reference numeral, and
  give each numeral the same noun in the detailed description, as `[0018]`
  does. The exporter strips this section from the DOCX, and
  `build_drawings_pdf.py` renders it; an unparsable Mermaid line fails the
  build. Patent Center warns about figures inside the specification.
* **Title (USPTO rule governs):** As short and specific as possible, at most
  500 characters. Name the subject matter specifically, but do not recite
  the inventive feature (WM p. 112-113). No generic "System and method for"
  opening, no "New" or "Improved", no trademarks.
* **Field `[0006]`:** State the field only, with no inventive concept (WM
  p. 113).
* **Problem `[0007]`:**
  * Put a new insight into existing technology in the detailed description.
    In the background it can be read as already known (WM p. 113-114).
  * If the problem itself is new, write that conventional approaches do not
    recognize it; do not present it as a known problem (WM p. 114).
  * Describe the technical bottleneck, not a need that names the mechanism,
    so that the solution does not look obvious from the problem. The problem
    statement affects how inventive the solution appears (WM p. 115).
* **Summary `[0008]` to `[0011]`:** Write it after the detailed description
  and the closing pass on the claims (WM p. 112).
  * Keep it no broader than the claims and no narrower than Claim 1. A
    broader "big picture" summary invites more prior art, can name a concept
    that nothing else explains, and implies that the claims miss part of the
    invention (WM p. 115).
  * `[0010]`: say that each dependent-claim feature is optional and state
    its advantage (section 3, item 7).
  * `[0011]`: state advantages in relative terms ("can reduce latency", not
    "eliminates latency"), with the broadest independent claim that has
    them. Do not over-explain: an accused infringer can argue that its
    product lacks the stated effects (WM p. 114-115).

## 3. Detailed Description Requirements (`35 U.S.C. § 112(a)`)

To satisfy both **Written Description** (proving the inventor possessed the full
claimed scope on the filing date) and **Enablement** (teaching a PHOSITA how to
make and use the full scope without undue experimentation under the *Wands*
factors):

1. **Walk every figure systematically by series reference numerals:**
   * Assign distinct 100-blocks per figure (`FIG. 1` -> `100, 102, 104, 106...`;
     `FIG. 2` -> `200, 202, 204, 206...`; `FIG. 3` -> `300, 302...`; `FIG. 5` ->
     `500, 502...`).
   * Never reuse numeral `104` for two different nouns! Keep a consistent noun +
     numeral pairing (`state checkpoint engine 104`) throughout.
2. **Walk `FIG. 2` in 1:1 alignment with Independent Claim 1:**
   * Dedicate at least one detailed paragraph (`[00XX]`) to each operation
     (`202`, `204`, `206`, `208`) of `FIG. 2`, using the **exact terminology
     of Claim 1** first, followed immediately by 2 to 3 concrete species,
     algorithmic equations, bit layouts, register transitions, or worked
     numerical examples.
3. **Satisfy AI/ML, Crypto, and Firmware Enablement Traps:**
   * For **AI/ML claims**: Disclose the exact input tensor representation, model
     family/architecture examples, training signal/loss function, offline vs.
     online update flow, and inference latency/fallback path — never treat a
     model as an unexplained black box where the claim relies on its behavior.
   * For **Hardware / Firmware / Security claims**: Disclose bus interfaces
     (SPI, I2C, PCIe, AXI/TileLink), memory regions (ROM, SRAM, OTP/flash),
     cryptographic primitives (plus drop-in post-quantum or symmetric
     equivalents), and reset/fault/power-loss behavior.
4. **Include a Dedicated Terminology & Construction Paragraph:**
   * Explicitly state that `"comprise"`, `"comprising"`, `"include"`, and
     variations are open-ended and do not exclude additional elements or steps
     (prevents narrow reading in jurisdictions outside the US; WM endnote 17,
     p. 163).
   * Explicitly define `"at least one of A or B"` (or `"one or more of A, B, or
     C"`) disjunctively (`A alone, B alone, or any combination of A and B`) so
     courts do not require both under *SuperGuide*.
   * Explicitly state that operations shown in sequence in a flowchart
     (`FIG. 2`) can be executed in parallel, reordered, combined, or split
     across local or distributed components unless an explicit data
     dependency requires order.
   * Define any quantitative range or term of degree with concrete bounds and
     measurement conditions, and state the test that measures each claimed
     parameter or result, or name a standard test known in the art (EPO
     named; WM p. 80-81).
5. **Include `FIG. 5` Computing / Hardware Implementation Support:**
   * Anchor processors (`CPU, GPU, TPU, NPU, ASIC, FPGA, RISC-V/ARM MCU,
     hardware security module`), volatile/non-volatile memories, network/bus
     interfaces, and **non-transitory computer-readable media** (explicitly
     excluding transitory propagating signals!).
6. **Write the fallback ladder into the description (`35 U.S.C. § 132(a)`):**
   No new matter can be added after the filing date, so every later claim
   amendment must find its words in the text as filed. For each element of
   each independent claim, describe three levels: the broad term, a narrower
   class, and at least one specific implementation. Give numeric parameters as
   nested ranges, for example "1 ms to 100 ms, such as 5 ms to 20 ms, for
   example 10 ms". State which features can be combined with which. The
   European Patent Office refuses an amendment that lifts one feature out of
   an embodiment unless the text shows the feature is separable (Article
   123(2) EPC). Conventions that follow from this:
   * Separate statements that A can be A1 and that B can be B3 do not
     disclose A1 together with B3. Write each fallback combination as its
     own sentence or dependent claim (EPO; WM p. 63-64).
   * Describe how the claimed elements interrelate: which element receives
     the output of which, order, timing, connection. A relationship absent
     from the text as filed cannot be added (WM p. 105-106).
   * Err toward including detail; missing detail cannot be added after
     filing (WM p. 118).
7. **State the technical improvement and tie it to claim elements:** Name the
   improvement (for example fewer bus round trips, or less memory copied) and
   say which claimed element produces it and why. Examiners read the
   specification for the improvement and check that the claim recites what
   produces it (MPEP § 2106.05(a)). Do not describe a part that carries the
   improvement as "conventional", "routine", "well-understood", "generic",
   "standard", "well-known", or "commercially available": under the USPTO
   *Berkheimer* memorandum an examiner can cite that statement as evidence
   that the element is routine. For each dependent-claim feature,
   say that it is optional and state the advantage it gives, without the
   word "preferred" (US convention). The advantage supports a later
   amendment, and a feature not described as optional can be read as
   essential (WM p. 119). For a later EPO filing, the description discloses
   the technical problem, the solution, and the advantageous effect (WM
   p. 95).
8. **Enable the full scope of claims defined by function (*Amgen v. Sanofi*):**
   When a claim covers a class by what it does, give several working examples
   that span the class and a procedure for reaching the rest. For a machine
   learning claim, describe more than one model architecture or training
   procedure. The same applies to any generic claim term; a bare assertion of
   general applicability does not cure a gap (convention; WM p. 99-100).
9. **Set forth the best mode:** The USPTO filing guide requires the
   description to set forth the best mode the inventor contemplates. Describe
   the implementation the inventor considers best as one of the examples, in
   full detail. It does not need a "best" or "preferred" label.
10. **Define special terms:** Where a claim term has a specific meaning, define
    it once: "As used herein, X means Y." The definition controls how the claim
    is read. By convention, also define any claim term that is new,
    ambiguous, or has several meanings, without departing from its
    established meaning in the art (WM p. 91-92). Where an element has
    several common names, list them at its first mention and say which one
    the application uses. Spell out each abbreviation at first use (WM
    p. 92).
11. **Use incorporation by reference sparingly (convention; WM p. 119):**
    The US and some other offices permit it. Never rely on it for matter
    needed to support or enable a claim: write that matter into the
    description. The priority statement in `[0001]` is the routine use.

### Closing pass (after the description and drawings are written)

This is the only copy of the closing pass. Experienced drafters prefer this
order; it is a convention (WM p. 112, 121). Record each result in the cover
note under "Manual-check results".

1. **Reopen the claims.** Remove elements that the description shows the
   mechanism does not need, replace inaccurate words, and add claims for
   ideas that surfaced in drafting (Stage 2A fee envelope). Re-run the Stage
   2A self-audit on every changed claim, then update the description where
   claim text changed.
2. **Re-check support.** Every final claim term, range, and parameter test is
   in the section 1 matrix: used with one meaning, enabled in the
   description, and shown in a figure with a matching numeral. Each claimed
   combination has an embodiment that shows it explicitly (WM p. 40; stated
   for the EPO). The best mode is described (item 9).
3. **Map every embodiment to a claim** and list the unclaimed (section 1).
4. **Write the summary, then the abstract** (section 6).
5. **Search for the absolute words** listed in section 4. No feature that is
   missing from an independent claim is called essential or required.
6. **Lint** with `--mode uspto` (validation commands in `SKILL.md`) and
   resolve the findings as described next.

### Linter findings that need judgment (specification)

`patent_lint.py --list-rules` prints every rule code with its severity and
topic. Fix a finding, or record it in the cover note under "Accepted linter
findings" with a one-line reason. These five need judgment (the claim codes
are in `stage2_claims_and_eligibility.md`):

* **`USPTO-112A-SUPPORT`:** A claim uses a term that the summary and detailed
  description never use. Fix: put the claim's exact term in the paragraph
  that enables it (item 2), or change the claim to the description's term.
  Accept only when the reported word is an inflected form of a described
  term, never for a technical noun that the description lacks.
* **`USPTO-DRAWING-NUMERALS`:** A reference numeral is in a figure block (or
  rendered PDF sheet via `build_drawings_pdf.py`) but not in the detailed
  description, or the reverse (`37 CFR 1.84(p)(5)`), including view-level
  numerals (`100`, `200`) and flowchart block/step numerals (`202`, `204`).
  Fix: describe the element with its numeral, add it to the figure (for
  example a subgraph title for `100`), or delete it from both. Accept only
  when the reported number is a quantity, not a reference numeral.
* **`USPTO-BERKHEIMER`:** The text calls an element conventional, generic,
  routine, well-known, or off-the-shelf (item 7; check `standard` manually
  during the closing pass). Fix: delete the label. Accept only when
  no claim relies on that element for its improvement, for example the
  generic hardware of `FIG. 5`.
* **`USPTO-AAPA`:** "Prior art" wording is in a heading or in the text. Fix:
  write "background" or "conventional approaches". Accept only when the
  phrase is part of the title of a cited document.
* **`USPTO-LIMITING-MODALS`:** An absolute or limiting word (`essential`,
  `indispensable`, `critical`, `necessary`, `required`, `must`, `always`,
  `never`, `preferred`, `preferably`; check `only` and `key` manually during
  the closing pass) is in the specification. Fix: apply the section 4
  replacements. Accept only under the section 4 exception, or when the word
  describes a baseline or a data dependency, not an embodiment feature.

## 4. Adapting Technical-Writing Rules to USPTO Law & Zero "Patent Profanity"

Borrow the clarity rules of the technical-writing guidance (plain English, doc
lint rules) for international/PCT translation safety while enforcing
**patent-law rules for Stage 2 prose (retentions and inversions)**:

* **Keep `R7, R13, R14, R16, R25-R27, R29-R32`:** Use `15-25`-word active-voice
  sentences in Specification prose (`"checkpoint engine 102 computes..."`),
  **one canonical noun phrase per element** (`R25` lexicographer rule — zero
  synonym drift across Claims, Spec, and Figures!), bounded quantities with
  space-separated units (`4 KiB`, `40 ms`), explicit `"that"` and articles for
  PCT/CN/JP/EP translation accuracy, and zero LLM stagecraft (`"serves as"`,
  `"underscoring"`).
* **Invert `R28` (`must` -> `can`/`may`):** Engineering specs use "must"; a
  patent specification by default does not. Replace "must", "always",
  "required", and "essential" with "in some implementations", "can", or "is
  configured to". The exception is stated after the replacement list below.
* **Enforce `R8` Tense Law (`37 CFR 1.56`):** **Working examples** (actually
  run/measured) may report verified measurements;
  **prophetic / paper examples** (MPEP § 608.01(p))
  **must NEVER use past tense** (*"testing showed..."* without real tests is
  inequitable conduct — use present/conditional tense!).
* **Relax `R4` (DRY) & `R13` (Claims):** `BRIEF SUMMARY` intentionally mirrors
  Independent Claims in declarative prose (`37 CFR 1.73`), and each Claim in
  `CLAIMS` is one semicolon-delimited sentence (MPEP § 608.01(m)).
* **Lift `R15` & Invert `D10` Color:** Replace internal code identifiers
  (`boot_param_v2`) with structural nouns + enumerated equivalents, and keep
  all drawings monochrome line art (`37 CFR 1.84(a)`; section 5).

### Wording replacements ("patent profanity")

Litigation defense teams search specifications for absolute words to argue
**specification disclaimer** (a broad claim limited to a narrow disclosed
detail). Replace each phrase below while drafting; one exception follows:

* **`"The present invention..."` / `"This invention..."`:**
  `"This specification describes..."` / `"Some implementations..."`
* **`"An object of the invention is..."`:**
  `"Particular implementations can realize one or more advantages, such as..."`
* **`"must"` / `"always"` / `"never"` / `"required"`:**
  `"in some implementations, {actor} performs..."` / `"can be configured to..."`
* **`"essential"` / `"critical"` / `"necessary"` / `"key"`:** `"advantageous"` /
  `"used in particular examples to..."`
* **`"only"` (narrowing an embodiment):**
  `"in one example, ...; in other examples, ..."`
* **`"preferred embodiment"` (implies others are inferior/unclaimed):**
  `"example implementation"` / `"illustrative implementation"`
* **`"Prior Art"` (on internal/unverified baselines):** `"Background"` /
  `"Conventional approaches"`
* **`"eliminates"` / `"fully prevents"` (absolute effect):**
  `"can reduce..."` / `"lower ... can be achieved"` (WM p. 114-115)
* **`"preferred"` / `"preferably"` (for a feature):**
  `"optionally, ...; this can {advantage}"` (US convention; WM p. 119)

Exception for absolute words (WM p. 119): keep one only for a feature that is
recited in every independent claim and without which the invention does not
work. In every other case, never call a feature "essential" or
"indispensable". At the EPO and in China, a feature that the text as filed
presents as essential cannot later be removed from a claim (WM p. 139), and
an EPO examiner can require it in the independent claim (WM p. 94). The
closing pass searches for: must, always, never, required, essential,
indispensable, critical, necessary, key, only, preferred.

These replacements are a practitioner convention, not a USPTO rule. The USPTO
format sample itself uses "the present invention", and the USPTO filing guide
allows an object statement and asks the background to describe known
documents and problems. A USPTO drafting presentation gives the reason for
the convention: such phrases, with few alternative embodiments, can be used
to limit claim scope, and the examiner can use background statements as prior
art. The linter therefore reports them as `CHECK`. Omit an object statement
by default: it can limit the claims to that one object (WM p. 114).

## 5. USPTO Drawings Guide (`37 CFR 1.81, 1.83, 1.84`)

Under `37 CFR 1.81` and `1.83(a)`, utility patent drawings must illustrate every
claimed feature clearly:

* **Minimum recommended figure set (4 to 6 sheets):**
  1. `FIG. 1` (`100`-series): system, hardware, or component block diagram.
  2. `FIG. 2` (`200`-series): flowchart matching Claim 1 step for step.
  3. `FIG. 3` (`300`-series): data structure, packet, memory map, or sequence.
  4. `FIG. 4` (`400`-series): design-around embodiment or training pipeline.
  5. `FIG. 5` (`500`-series): computing or controller execution environment.
* **Formal `37 CFR 1.84` rules:** `build_drawings_pdf.py` sets the sheet
  margins (`1.84(g)`), the `1/5` sheet numbers (`1.84(t)`) and the `FIG. N`
  view labels (`1.84(u)`), removes color and fill styling with a `WARNING`
  (`1.84(a)(1)`), and fails on label text printed below `0.32 cm`
  (`1.84(p)`). With one figure it prints no label (`1.84(u)(1)`): write "the
  figure" in the description, or the linter reports
  `USPTO-FIG-SINGLE-LABEL` (CHECK). A Letter sheet holds about 11 one-line boxes
  down a column, and about 3 boxes of 20-character labels side by side (5
  when each label line has at most 10 characters). Before failing, the
  builder tightens spacing, turns the rank direction, and wraps labels,
  each reported as `FIG-LAYOUT-CHANGED`. Break a long label yourself with
  `<br/>`. Boxes with no link between them are drawn in source order, so a
  memory or record layout needs no ordering edges. Split a figure that
  still fails. The linter reports `USPTO-FIG-ORDINAL` (CHECK) when the
  claims recite an ordinal element such as "a third header" while the
  figures label only other ordinals of that element. `uspto_drafting_requirements.md` lists the
  drawing rules. In each figure block:
  * **Black-and-white line art only:** Zero color fills, gradients, or gray
    shading (color drawings need a costly petition under `37 CFR
    1.84(a)(2)`). Use hatching or dashed boundaries for logical groupings.
  * **Labels and numerals:** Pair a concise label with its numeral
    (`Differential Checkpoint Engine 104`, `Receive Request 202`), and never
    put a numeral inside a circle or brackets. Keep words to the minimum
    needed: a long label prints small, and drawing text also has to be
    translated for a filing abroad.
* **Content conventions (WM p. 118-121):**
  * Show the subcomponents of every claimed block. A box that carries only a
    name does not disclose the block.
  * Show extra detail, context, or operating environment only in a figure
    that the description ties to "one embodiment". Otherwise the detail can
    be argued to be essential, most of all against a US means-plus-function
    claim.
  * Check the direction of every arrow. Use a double-ended arrow (Mermaid
    `<-->`) where flow goes both ways; a one-way arrow is hard to argue
    around later.
  * Redraw drawings supplied by the inventor to drop features the disclosure
    does not need. Avoid screenshots; they are rarely legible at print size.

## 6. Abstract of the Disclosure (`37 CFR 1.72(b)` & MPEP § 608.01(b))

* **Limit (skill convention on a soft rule):** **At most 150 words**
  (`90-135` words ideal; `1.72(b)` says "preferably not exceeding 150
  words", and Patent Center only warns above it; the linter reports a
  longer abstract as `USPTO-ABS-LEN`, CHECK, and not at all in provisional
  mode), **single
  paragraph**, on a **separate page** at the end of the document, **no `[00NN]`
  paragraph number**.
* **Content:** Concisely state what technical disclosure is provided (methods,
  systems, and apparatus/media for `{mechanism}`), the core operational flow,
  and how it works so a patent searcher quickly grasps the technical gist.
* **Avoid in the Abstract (MPEP § 608.01(b)):** Legalistic claim phrasing
  (`"means"`, `"said"`, `"comprising"`, `"wherein"`), `"this invention"`,
  cross-references to claims, or speculative marketing superlatives. The
  MPEP text names `"means"` and `"said"`, phrases that can be implied,
  purported merits, and speculative applications; the other items are skill
  convention.
* **Technical framing:** Write the title, the abstract, and Claim 1 in terms of
  the system mechanism (controller, memory, bus, checkpoint), not the business
  purpose. The Office routes an application by the classification of its
  claims, and analytics vendors report lower allowance rates in the
  business-method work groups. That figure is not verified against USPTO data.
* **What is new:** The abstract points out what is new in the technology. It
  is not a copy of Claim 1 or of the summary.
* **Conventions (WM p. 121):**
  * Write the abstract last. Every element in it appears in the
    description; if one does not, add it there or drop it from the abstract.
  * Draft it broadly: no narrower than Claim 1, so that it cannot be used to
    limit the claim. In the US the abstract can be used to interpret the
    claims.
  * No reference numerals in a US abstract. Elsewhere, numerals in
    parentheses such as "clock (102)" can be advisable.
  * A version of the first summary paragraph can serve as its basis. It
    still points out what is new and avoids claim phrasing.

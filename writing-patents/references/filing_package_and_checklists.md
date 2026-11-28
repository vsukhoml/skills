# Stage 2C: USPTO Filing Readiness Package & Patent Center Export

Packaging an invention for self-filing at the USPTO requires more than a
specification and claims: missing an ADS benefit deadline, omitting the
mandatory IDS size-fee assertion, exporting a US-originated invention abroad
without a Foreign Filing License, or uploading a DOCX with hidden template
content controls or non-allowlisted fonts can cause loss of rights,
unconsidered prior art, or avoidable surcharges.

## Contents

- [1. Stage 2 Deliverables](#1-stage-2-deliverables)
- [2. Selecting the Filing Vehicle](#2-selecting-the-filing-vehicle)
- [3. Provisional Application Procedure](#3-provisional-application-procedure)
- [4. USPTO Filing Readiness Worksheet (`37 CFR 1.77(a)`)](#4-uspto-filing-readiness-worksheet-37-cfr-177a)
- [5. Cover Note Template (`{slug}_cover_note.md`)](#5-cover-note-template-slug_cover_notemd)
- [6. Local Patent Center DOCX & `37 CFR 1.84` PDF Generation](#6-local-patent-center-docx--37-cfr-184-pdf-generation)

## 1. Stage 2 Deliverables

Write every file to the session's private scratch or output directory or to a local path
the user names (confidentiality gate in `SKILL.md`). A Stage 2 package is:

* `{slug}_application.md`: the linted Markdown source of the application
  (specification, claims, abstract, and the `# DRAWINGS` figure blocks).
* `{slug}_cover_note.md`: review notes for the applicant or a practitioner
  (template in section 5). It is never filed.
* `{slug}_filing_worksheet.md`: filing data and docket (skeleton in
  section 4).
* `{out_dir}/application.docx` and `{out_dir}/sections/*.docx`: the Patent
  Center upload files built by `export_uspto_docx.py`.
* `{out_dir}/drawings.pdf`: the formal drawing sheets built by
  `build_drawings_pdf.py`.

## 2. Selecting the Filing Vehicle

Before selecting a self-filing route, verify **applicant domicile** (`37 CFR
1.9, 1.31, 1.32, 1.33`; `91 FR 13510`, effective `2026-07-20`): confirm EVERY
applicant's legal domicile is within the United States or its territories. If
any applicant (even one co-inventor or co-applicant in a mixed-domicile filing)
is domiciled outside the United States or its territories (regardless of
citizenship), a registered US patent practitioner must sign every
paper (the ADS, a micro-entity certification, replies, and IDSs). An ADS
without that signature is treated as a transmittal letter, and replies or
IDSs are not entered or considered. The filing date is still accorded
without the signature (`91 FR 13510`, Response 1): when a bar is days away,
file to secure the date and engage a practitioner at once; the unsigned ADS
sets neither inventorship nor benefit claims.

Check the **applicant type** as well (`37 CFR 1.31(a)(1)`, `1.33(b)(3)`): a
company or other juristic entity named as the applicant can act only through
a registered practitioner, wherever it is domiciled. To self-file, the
inventors are the applicant; an assignment to a company can be recorded
afterwards, and from then on the company needs a practitioner to take over
prosecution. When several inventors are the applicant and no practitioner
is appointed, each of them signs every paper unless they have given one of
them a power of attorney (`37 CFR 1.33(b)(3)`, `1.42(a)`, `1.31(a)`,
`1.32(c)(1)`; form PTO/AIA/81).

Recommend the filing vehicle that fits the applicant's bar clock, budget, and
architectural stability:

* **Provisional Utility (`35 U.S.C. § 111(b)`, `37 CFR 1.53(c)`):**
  * Best when: A public launch, talk, or paper is weeks away, or the design
    will evolve over the next 6 to 9 months. Section 3 is the procedure,
    including the same-day variant for a bar that is days away.
  * Pendency & restoration: Never examined; expires at 12 months (`35 U.S.C.
    § 119(e)(3)` extends for weekends/DC holidays). If the 12-month date is
    missed unintentionally, benefit may be restored only by petition filed
    within a **non-extendable 2-month window** (`37 CFR 1.78(b)`).
  * Contents: Cover sheet (`PTO/SB/16`), filing fee, `35 U.S.C. § 112(a)`
    enabling description naming all inventors, and drawings where needed.
    Claims, oath, and IDS are not required by statute, though including a
    draft claim set is recommended to anchor `§ 112(a)` scope.
  * Trap (*New Railhead v. Vermeer*): A later non-provisional gets the
    provisional date **only** for claims fully enabled under `§ 112(a)` in the
    provisional as filed.
* **Non-Provisional Utility (`35 U.S.C. § 111(a)`, `37 CFR 1.53(b)`):**
  * Best when: The mechanism is stable, examination should start now, or a
    provisional is reaching 12 months.
  * Term & fees: Examined; 20-year term from earliest effective US/PCT
    non-provisional filing date. Keep `<= 3` independent claims (`37 CFR
    1.16(h)`), `<= 20` total claims (`1.16(i)`), `0` multiple dependent claims
    (`1.16(j)`), and `<= 133` total DOCX+drawing pages unless surcharges are
    approved. File fees and the signed oath with the application to avoid the
    late surcharge.
  * ADS benefit deadline (`37 CFR 1.76`, `1.78`): Domestic (`§§ 119(e), 120`)
    and foreign (`§ 119(a)`) priority claims **must** appear in the ADS within
    **4 months of filing or 16 months of the earlier filing**, whichever is
    later, or they are waived unless restored by petition (`37 CFR 1.78(c)`
    for a provisional, `1.78(e)` for a parent application, `1.55(e)` for
    foreign priority).
* **Continuation-in-Part (CIP):**
  * Best when: New matter was developed after the parent filing. Claims fully
    supported by the parent keep the parent's priority date; claims reciting
    added matter get only the CIP filing date (WIPO Manual p. 142).
  * Risks: The patent term still runs from the parent's filing date, and once
    the parent has been public for more than a year it is prior art against
    the claims to added matter. When the parent has published, compare a new
    stand-alone application before choosing a CIP.
* **PCT International (`35 U.S.C. § 361`):**
  * Best when: Keeping international protection options open across `150+`
    contracting states until national-phase entry (normally 30 months from
    priority, with 20-month or 31-month rules in certain offices). Claims are
    required (`PCT Article 11`). Full PCT rules and timelines are in
    `foreign_filing_pct.md`.
  * Foreign Filing License (`35 U.S.C. §§ 184-185`, `37 CFR 5.11-5.15`): For
    any invention made in the US, never file first outside the US (or in a
    non-USPTO PCT Receiving Office) without a USPTO Foreign Filing License or
    waiting 6 months after a US filing with no secrecy order. Under `37 CFR
    5.12(a)`, a US filing automatically petitions for an FFL covering its
    disclosed text -- check the USPTO **Filing Receipt** to confirm the
    license is granted, and get a new license before adding new matter abroad.

## 3. Provisional Application Procedure

This is the only procedure for a provisional; other files name it and do not
repeat it. Its rules come from section 2 above and from the provisional
section of `uspto_drafting_requirements.md`.

### When to choose a provisional

* **Emergency variant:** A 12-month bar date or a first public disclosure
  (talk, paper, launch, public commit) is days away and no application exists.
  File the same day. Confirm first that the filer has a verified USPTO.gov
  account with Patent Center access: identity verification can take longer
  than the time left.
* **Planned variant:** A public disclosure is weeks away, or the design will
  keep changing over the next 6 to 9 months, and the applicant wants a filing
  date now and a non-provisional within 12 months.
* **Not a provisional:** The mechanism is stable and examination should start
  now, or an earlier provisional is reaching 12 months. File a
  non-provisional.

### Emergency variant (same day, from an existing write-up)

This variant skips the grill, the claim set, the Stage 2A audit, the user stop
between 2A and 2B, and the closing pass. An informal provisional is permitted,
and it protects only what it describes, so completeness of the existing text
matters more than form.

1. **Confirm in one message:** the bar or disclosure date, the inventors,
   who files, whether the filer has a verified USPTO.gov account, and whether
   any applicant is a company or is domiciled outside the US. Either case
   needs a registered practitioner to sign, but the filing date is still
   accorded without that signature: file to secure the date and engage the
   practitioner at once. In corporate mode, tell the user to alert patent counsel that
   same day and prepare the package for counsel; treat it as a self-filing
   only when the user confirms self-filing authority.
2. **Collect the input:** every existing document that describes the
   mechanism or that is about to be disclosed: a Stage 1 disclosure, design
   doc, manuscript, slide text, and existing figures. Do not interview for
   new content.
3. **Assemble `{slug}_application.md`:** a level-1 title heading, then
   `# DETAILED DESCRIPTION` holding the full text of the write-up. Add
   another section only when its content already exists.
4. **Make only these edits:**
   * Replace "essential", "required", "indispensable", and "must" with "in
     some implementations" or "can" (reason in `stage1_templates.md`).
   * Append any passage of the planned public disclosure that the write-up
     omits, word for word.
   * Keep inventors, dates, and the core-versus-optional ranking out of the
     application body; they go in the worksheet and the cover note.
   * Never put an unrun example in the past tense (`37 CFR 1.56`).
   * Resolve every `{INVENTOR_CONFIRM: ...}` and `[Open: ...]` marker that
     the write-up carries: the linter blocks them and the exporter withholds
     the DOCX. Ask the inventor in the step 1 message. When no answer comes
     in time, keep each statement that is the inventor's own text, word it
     as "in some implementations", drop an unconfirmed number or replace it
     with the range the inventor is sure of, remove the marker, and list the
     point under "Reworded unconfirmed points" in the cover note. Do not
     delete the inventor's passage, and do not add alternatives of your own.
     This shortcut is for the emergency variant only; every other path uses
     the unconfirmed-point review.
5. **Leave as-is:** the structure and sub-headings of the write-up, informal
   wording, every technical detail, number, and alternative, the absence of a
   summary, claims, and abstract, and unnumbered paragraphs (a `CHECK`
   finding; record it as accepted). Delete nothing for style: missing detail
   cannot be added after filing.
6. **Figures:** Put Mermaid or DOT figures under `# DRAWINGS`. For figures
   that exist only as images, do not redraw them: the applicant files them
   as a PDF, which you check with `build_drawings_pdf.py --validate-only
   --drawings`, and you report the findings.
7. **Finish** with the common steps below.
8. **After filing:** resume the start sequence in `SKILL.md` and grill the
   idea for a follow-on filing (a complete provisional or a non-provisional).
   Content added in the follow-on does not get the date of this provisional.

### Planned variant

1. Run Stage 2A and Stage 2B in full, with the user stop between them and the
   closing pass. Before 2A, run the unconfirmed-point review of the Stage 1
   grill reference. Draft with the same depth as a non-provisional
   (`allowance_and_prosecution.md`): write the complete fallback ladder into
   the description.
2. Include the draft claim set. It is not required, but it anchors `§ 112(a)`
   scope. An abstract is optional.
3. Finish with the common steps below.
4. **When a non-provisional follows:** keep the provisional's files under
   `{slug}_prov_*` and `{out_dir}_prov/` so the later package does not
   overwrite them. The non-provisional starts from the same text and
   changes: the cross-reference paragraph (it now claims the provisional's
   benefit), the prior-disclosure statement if anything was disclosed in
   between, worksheet parts A, C, and E, and any matter added since (which
   gets only the later date). Build `provisional_support_chart.md` as
   section I of `post_filing_responses.md` describes, so each claim is tied
   to the provisional text that supports it.

### Steps common to both variants

1. **Sections:** The linter requires a title and a non-empty
   `# DETAILED DESCRIPTION`. The planned variant adds every section of the
   `37 CFR 1.77(b)` template in `stage2_uspto_specification_and_drawings.md`.
   Sections that are present are checked as in `uspto` mode.
2. **Lint:** Run the validation commands in `SKILL.md` with
   `patent_lint.py --mode provisional`.
3. **Export:** Run `export_uspto_docx.py` with `--provisional`, which omits
   `CLAIMS` and `ABSTRACT` when the draft has none.
4. **Drawings:** Run `build_drawings_pdf.py` when the draft has `# DRAWINGS`
   blocks. A provisional needs drawings where they are necessary to
   understand the invention.
5. **Filing items** (worksheet parts A, D, and E; nothing is invented):
   * Cover sheet `PTO/SB/16`, which identifies the application as
     provisional: inventor names and residences, title, correspondence
     address, attorney if any, and any government interest.
   * Filing fee at the applicant's entity tier. Check the law currency log
     and the current USPTO Fee Schedule.
   * Not required: claims, an oath or declaration, and an IDS.
   * Docket (`patent_docket.py`): the 12-month expiry, the 2-month
     restoration window, the Foreign Filing License check on the Filing
     Receipt, and the Month 9 foreign-filing review.
6. **Remind the user** in the reply and in the cover note: a provisional is
   never examined; the non-provisional has to be filed within 12 months, with
   a common inventor and a reference to the provisional; and each later claim
   gets the provisional date only for what the provisional text as filed
   supports under `§ 112(a)`.
7. **Deliver:** `{slug}_application.md`, `{out_dir}/application.docx` with
   `{out_dir}/sections/`, `{out_dir}/drawings.pdf` when there are figures,
   `{slug}_filing_worksheet.md`, and `{slug}_cover_note.md`. In the emergency
   variant, the cover note also lists the source documents used, the edits
   made, and what the follow-on filing should add.

## 4. USPTO Filing Readiness Worksheet (`37 CFR 1.77(a)`)

Deliver `{slug}_filing_worksheet.md` from the skeleton below, filled by the
rules in parts A to E. Never fabricate personal, corporate, or citation data;
mark each unknown entry `{APPLICANT_FILL: ...}`. For a provisional, fill
parts A (as cover sheet data), D, and E, list the inventors in part B, and
write "Not required for a provisional" under part C.

```markdown
# Filing worksheet: {application_title}

## A. Application data
* Title: {application_title}
* Type: {filing_vehicle}; subject matter: Utility
* Drawing sheets: {sheet_count}; publication figure: FIG. {figure_number}
* Inventor: {APPLICANT_FILL: legal name, mailing address, residence}
* Correspondence: {APPLICANT_FILL: customer number or address}
* Domestic benefit or foreign priority: {benefit_claims}
* Applicant: {APPLICANT_FILL: the inventors for a self-filing; a company applicant needs a registered practitioner}
* Assignee, if any: {APPLICANT_FILL: legal entity name and address, recorded after filing}
* Non-publication request: {non_publication_choice}
* Filer's USPTO.gov account with Patent Center access: {verified | verification started on YYYY-MM-DD | not started}

## B. Inventorship and declaration
* Claim {claim_number}, {claim_element}: conceived by {inventor_name}
* Declaration form for {inventor_name}: {declaration_form}

## C. Information disclosure statement
* U.S. patents: {us_patents}
* U.S. publications: {us_publications}
* Foreign patent documents: {foreign_documents}
* Non-patent literature: {npl_items}
* Size-fee assertion: {size_fee_assertion}

## D. Entity status, fees, and Track One
* Entity tier: {entity_tier}
* Claims: {independent_count} independent, {total_count} total
* Pages (DOCX plus drawings): {page_count}
* Track One: {track_one_choice}

## E. Post-filing docket
* {deadline_date}: {deadline_name} ({rule_citation})
```

### A. Application Data Sheet (ADS) Intake List (`37 CFR 1.76`, PTO/AIA/14)
* **Application info:** Title (`<= 500` chars), type (`Nonprovisional` /
  `Provisional`), subject matter (`Utility`), total drawing sheets, suggested
  publication figure (`FIG. 1` or `FIG. 2`).
* **Inventor info (`35 U.S.C. § 115`):** Full legal name, mailing address, and
  city + state/country of residence for each natural-person inventor
  (citizenship is not required).
* **Correspondence:** Customer number, practitioner registration number, or
  *pro se* correspondence address.
* **Domestic benefit & foreign priority:** Prior provisional or parent number
  and `YYYY-MM-DD` filing date; foreign application number, office, date, and
  WIPO DAS access code.
* **Applicant / assignee & domicile check (`37 CFR 1.9, 1.31, 1.33(b)`):**
  Legal entity name, domicile, and address (plus reminder to record the
  executed assignment in Assignment Center under `37 CFR Part 3`). Apply
  the domicile, applicant-type, and joint-signature rules of section 2
  ("Selecting the Filing Vehicle") and record the result for each
  applicant.
* **Non-publication request (`35 U.S.C. § 122(b)(2)(B)`, `37 CFR 1.213`):**
  A non-provisional publishes about 18 months from its earliest benefit
  date (a provisional is never published by itself) unless a signed request is submitted
  **upon filing** certifying the invention has not been and will not be filed
  abroad or under the PCT requiring 18-month publication. If the applicant
  later files abroad or under the PCT, they **must notify the USPTO within 45
  days** or the US application becomes **abandoned** (`37 CFR 1.213(c)`).

### B. Inventorship Audit & Declaration (`35 U.S.C. §§ 115-116`, `37 CFR 1.63`)
* **Claim-by-claim conception check:** Every named inventor contributed to the
  conception of at least one claim (or disclosed subject matter in a
  claimless provisional). Supervisors, reviewers, data collectors/testers
  acting under direction, and funders are not inventors by that role alone;
  do not accept whole-team lists (WIPO Manual p. 35, 153; `37 CFR 1.48`
  governs correction).
* **AI-assisted conception record (`90 FR 54636`, Nov. 28, 2025, rescinding
  the Feb. 2024 guidance):** Only natural persons can be inventors; AI systems
  are tools. Ordinary *Burroughs Wellcome* conception governs, and *Pannu*
  applies only among multiple human contributors. Note also Section VI of `90
  FR 54636`: a US application cannot claim priority to a foreign filing naming
  an AI tool as sole inventor, and if a foreign filing lists human and AI
  joint inventors, the US ADS names only the natural person(s). Record briefly
  which human conceived each claimed element.
* **Inventor review & form:** Each inventor must read, understand, and approve
  the application before signing **PTO/AIA/01** (`37 CFR 1.63`), a
  **PTO/AIA/02** substitute statement (`37 CFR 1.64`), or an assignment
  carrying the `§ 115` statements.

### C. Information Disclosure Statement (IDS) List (`37 CFR 1.56, 1.97, 1.98`)
* **Duty of candor (`37 CFR 1.56`):** Disclose all known material prior art
  (co-pending related filings, baselines and standards from Stage 1, search
  hits, and foreign search reports). Group verified references into four lists
  (**U.S. Patents**, **U.S. Publications**, **Foreign Patent Documents**,
  **Non-Patent Literature**) with zero invented citations.
* **Required copies (`37 CFR 1.98(a)(2)-(3)`):** Upload PDF copies of every
  **foreign patent document** (`1.98(a)(2)(i)`), every **NPL item**
  (`1.98(a)(2)(ii)`), and any cited unpublished US application, plus a concise
  explanation of relevance (and any existing English translation) for
  non-English references.
* **Timing windows (`37 CFR 1.97(b)-(d)`):**
  * *Fee-free (`1.97(b)`):* Within **3 months** of US filing (or `§ 371` entry)
    or before mailing of a first Office action on the merits (or first action
    after an RCE). Not extendable under `1.136`.
  * *Middle window (`1.97(c)`):* Before final action or Notice of Allowance,
    with either a `1.97(e)` 3-month statement or the `1.17(p)` fee.
  * *Late window (`1.97(d)`):* On or before issue-fee payment, requiring
    **both** a `1.97(e)` statement and the `1.17(p)` fee.
* **Mandatory IDS size-fee assertion (`37 CFR 1.98(a)(4)`, `1.97(i)`,
  `1.17(v)`):** Cumulative applicant-cited items trigger flat undiscounted
  size fees above `50` (`> 50-100`, `> 100-200`, `> 200`; zero small/micro
  discount; check current USPTO Fee Schedule for exact dollar amounts).
  **Every IDS** -- even one citing `<= 50` items -- **must** include a clear
  written assertion either that no `§ 1.17(v)` size fee is required or that the
  fee accompanies the IDS; omitting that written assertion causes the IDS to
  be placed in the file **and NOT considered** (`37 CFR 1.97(i)`).

### D. Entity Status, Surcharges & Track One (`37 CFR 1.16-1.29, 1.102(e)`)
* **Entity tier (verify current USPTO Fee Schedule before payment):**
  * *Undiscounted:* Large enterprise assignees/licensees.
  * *Small entity (`37 CFR 1.27`, `35 U.S.C. § 41(h)`):* Individual, nonprofit
    (including universities worldwide), or `<= 500`-employee business
    (`13 CFR 121.801-805`) with no obligation/license to a non-small entity
    (`60%` general reduction; `80%` reduction on the electronic basic utility
    filing fee under `35 U.S.C. § 41(h)(3)`).
  * *Micro entity (`37 CFR 1.29` -- Form `PTO/SB/15A` gross-income basis, or
    `PTO/SB/15B` US higher-education basis):* `80%` reduction on qualifying
    fees. The gross-income basis has four conditions (`1.29(a)`), and the
    last three apply to **each** applicant, inventor, and joint inventor:
    (1) the applicant qualifies as a small entity; (2) `<= 4` prior US
    non-provisionals, excluding `§ 123(b)` prior-employer filings; (3) gross
    income `<= 3x` median household income in the preceding calendar year
    (the USPTO publishes the current limit); (4) no assignment, license, or
    obligation to assign or license to an entity above that income limit.
    An employer release with a retained license, or any license already
    granted, can fail condition 4. Requires a signed certification and
    re-verifying eligibility **on each fee payment date** (`1.29(g),(i)`).
    Notify the USPTO of a loss of micro entity status before or with the
    next fee of any kind (`1.29(i)`), and of a loss of small entity status
    before or with the next issue fee or maintenance fee (`1.27(g)(2)`). A
    false
    certification is a fraud on the Office: when unsure, pay the
    small-entity fee.
* **Track One Prioritized Examination (`37 CFR 1.102(e)`, `PTO/AIA/424`):**
  Target `~12` months to final disposition; `20,000`/fiscal-year cap; strict
  limits of **`<= 4` independent claims**, **`<= 30` total claims**, and **`0`
  multiple dependent claims**; available upon original utility e-filing
  (`1.102(e)(1)`) and once **with or after an RCE** before the next Office
  action (`1.102(e)(2)`). At original filing the request must come with the
  application, which must be complete on that day: the inventor's oath or
  declaration (or an ADS that permits postponing it), the basic filing,
  search, and examination fees, and the prioritized-examination and
  processing fees (`1.102(e)(1)`).

### E. Post-Filing Docket List
* Run `patent_docket.py` to print the dated deadlines, and copy them here.
* Save the Patent Center electronic filing receipt and verify any FFL grant.
* Calendar ADS benefit deadline (`4` mos / `16` mos), IDS `3`-month window,
  Month `9` foreign-filing review, and Month `12` Paris/provisional deadline.
* List disclosed-but-unclaimed mechanisms for a continuation or divisional
  before parent grant (a continuing application filed more than 6 or 9
  years after the earliest non-provisional benefit date pays a surcharge,
  `37 CFR 1.17(w)`; provisional and foreign priority dates do not count).
* Calendar `3.5`, `7.5`, and `11.5`-year US maintenance fees after grant.

## 5. Cover Note Template (`{slug}_cover_note.md`)

The cover note carries everything a reviewer needs that cannot go in the filed
documents. Keep every heading; write "None." under a heading with no entries.

```markdown
> Draft cover note for the applicant or a registered patent practitioner.
> Technical draft, not a legal opinion.

# Cover note: {application_title}

## Package
* Filing vehicle: {filing_vehicle}
* Files: {file_list}
* Source: {source_documents}
* Law currency log checked: {check_date}

## Claim support traceability list
* Claim {claim_number}, "{limitation_text}": {paragraph_range};
  FIG. {figure_number}, numerals {numeral_list}

## Unclaimed inventions
* {mechanism_name} ({paragraph_range}): {reason_not_claimed}

## Accepted linter findings
* {rule_code} ({severity}), line {line_number}: {reason_accepted}

## Manual-check results
* {check_name}: {result_and_change_made}

## Open applicant fills
* {marker_text} ({location}): {who_supplies_it}

## Reworded unconfirmed points
* {point} ({location}): {what the inventor said; how it is now worded}

## Law entries relied on but not re-verified
* {log_entry_topic}: {where the package relies on it}
```

Rules for the entries:

* **Claim support traceability list:** One entry per limitation of every
  claim, from the matrix in `stage2_uspto_specification_and_drawings.md`.
* **Unclaimed inventions:** Each disclosed mechanism that no claim covers.
* **Accepted linter findings:** Every `CHECK` or `WARNING` left after the
  last run, each with a one-line reason. `BLOCKING` and `ERROR` findings are
  never accepted; they are fixed.
* **Manual-check results:** One entry per test of the Stage 2A self-audit,
  per step of the Stage 2B closing pass, and for worksheet parts B and C.
* **Open applicant fills:** Every `{APPLICANT_FILL: ...}` slot that remains,
  and where it appears. `{INVENTOR_CONFIRM: ...}` and `[Open: ...]` markers
  cannot remain in an exported application; list here each point that was
  reworded to remove one, so the inventor confirms it before filing.

## 6. Local Patent Center DOCX & `37 CFR 1.84` PDF Generation

Do **not** upload `assets/uspto_initial_filing_template_2025_08.docx` directly:
the raw template contains `customXml/`, `<w:sdt>` drop-down content controls,
and hidden non-allowlisted theme fonts (`Aptos`, `Helvetica`, etc.) that Patent
Center rejects. Instead, build clean filing files from the linted
`{slug}_application.md`: run the validation commands in `SKILL.md` in their
order (lint, export, drawings), with `--mode provisional` and `--provisional`
for a provisional. Before delivery, also run the law currency checker
(command block of `SKILL.md`) and follow the "Law currency log" router
entry there.

What the two build scripts enforce and verify offline (which conditions are
an `ERROR` that withholds the output and which are a `WARNING` is listed
once, under the command block of `SKILL.md`):
* `export_uspto_docx.py` strips `customXml/*`, `word/glossary/*`, `<w:sdt>`
  controls, comments, and figure fences; maps every font across `document.xml`,
  `styles.xml`, `fontTable.xml`, and `theme1.xml` onto the 28-font USPTO
  allowlist (`Times New Roman` 12 pt body, `Courier New` 12 pt inline code);
  sets portrait Letter or A4 with `1 in` margins and `1.5` line spacing;
  inserts page breaks before `CLAIMS` and `ABSTRACT OF THE DISCLOSURE`;
  converts Markdown tables to Word tables and each list item to one paragraph;
  and runs `validate_docx` (`--validate-only` also checks any external
  `.docx`). Without `--provisional` it also fails when a claim or the
  abstract is missing. Before
  export, lint must show no `GEN-UNRESOLVED-MARKER`, `GEN-TEMPLATE-SLOT`, or
  `GEN-LEGAL-NOTICE` (BLOCKING). `GEN-APPLICANT-FILL` (CHECK) and the
  exporter's `MD-APPLICANT-FILL` (WARNING) list slots still open; record
  each one that stays under "Accepted linter findings".
* `build_drawings_pdf.py` converts Stage 2 `mermaid` flowcharts/sequences or
  `dot` blocks to monochrome black-and-white vector sheets (`>= 2.5 cm`
  top/left, `>= 1.5 cm` right, `>= 1.0 cm` bottom margins, `1/N` top-center
  sheet numbering, `FIG. N` labels (none for a single figure), PDF 1.4, 100% embedded fonts) and runs
  `pdfinfo`, `pdffonts`, and `pdfimages -list` (`--validate-only --drawings`
  checks any external PDF; add `--spec` to cross-check an external PDF or
  `.dot` inputs against `DETAILED DESCRIPTION`). It reports color in an
  external PDF as an `ERROR`, fails on a figure that is drawn but not
  described, and emits `WARNING` (`FIG-NUMERAL-UNSHOWN` /
  `FIG-NUMERAL-UNDESCRIBED`) when rendered PDF sheet numerals disagree with
  `DETAILED DESCRIPTION` (`37 CFR 1.84(p)(5)`). Note: `gs -sDEVICE=inkcov`
  detects color ink (`C/M/Y > 0`) but cannot distinguish `DeviceGray` gray
  shading from `DeviceGray` pure black, so still visually inspect rendered PNGs
  (`pdftoppm -r 80 -png`).

Offline checks mirror Patent Center's documented rules, not a live upload test:
always inspect the USPTO-generated PDF preview line by line (especially
equations and symbols) in **Patent Center Training Mode** before filing.

# Law currency log

This log records which legal rules and office procedures this skill relies
on, when each was checked against a primary text, and how. Every entry has
the same six fields so that `scripts/law_currency_check.py` can check the log
mechanically. Field order is free, and a value may wrap onto indented
continuation lines:

```markdown
* **{Topic}:**
  * State: {the rule as recorded in the skill, one or two sentences}
  * Source: {citation and, where known, the domain or URL}
  * Checked: {YYYY-MM-DD}
  * Check kind: {Read in full | Read by reader agent | Web search |
    Not verified}
  * Volatile: {Yes | No}
  * Re-check when: {the event that makes a re-check due}
```

Rules for the fields:

* **`Checked:`** takes exactly one date. When the sources were read on
  several days, write the latest day.
* **`Check kind:`** takes one of four values:
  * `Read in full`: the primary statute, regulation (`ecfr.gov` /
    `wipo.int`), Federal Register notice, MPEP section, or official
    USPTO/WIPO PDF was downloaded and read.
  * `Read by reader agent`: a document was split across subagents that read
    every page and reported structured findings; citations were verified
    against the source text.
  * `Web search`: a search summary cited the listed domain without opening
    the primary document.
  * `Not verified`: no check is recorded. The point comes from model recall,
    or the skill uses it without a logged check.
* **`Volatile:`** takes `Yes` or `No` with no qualifier. Put a qualifier into
  `State:` or `Re-check when:`. Fee triggers are `Yes`.
* **`Unknown`** is the value of a field whose fact this log does not record,
  for example the date of a web search. The checker reports each `Unknown`.
  Replace it when the fact is established; do not guess.
* **Citations** are written in full in every entry (`37 CFR 1.116(e)`, not a
  bare `1.116(e)`), because the checker compares the citations in the other
  files with the citations in the entries.
* **Sections:** an entry with `Check kind: Not verified` belongs under "Not
  verified"; every other entry belongs under "Checked points".

## Contents

1. [How to use this log](#how-to-use-this-log)
2. [Checked points](#checked-points)
3. [Not verified](#not-verified)

## How to use this log

The log is split into two files: this file (drafting, filing, and eligibility
rules) and `law_currency_post_filing.md` (post-filing replies, deadline
computation, and PCT filing steps).

1. Before delivering Stage 2 or post-filing output, run the checker on both
   files with the command in `SKILL.md` ("Validation and build commands").

   Exit code `0` means that no entry is malformed. Exit code `1` means an
   `ERROR`: fix this file before going on. `--strict` also fails on each
   `WARNING`, so it fails while any entry is unverified or stale.
2. Re-check each entry listed under "Stale volatile entries" (`Volatile: Yes`
   and checked more than 183 days, about 6 months, ago) and each entry whose
   `Re-check when:` event has happened. Start on `uspto.gov` or `ecfr.gov`.
   Two sites refuse plain automated page fetches; these endpoints work:
   * Federal Register: `federalregister.gov/api/v1/documents/{doc}.json`
     for the record and
     `federalregister.gov/documents/full_text/text/{yyyy}/{mm}/{dd}/{doc}.txt`
     for the text, where `{doc}` is the document number.
   * eCFR: `ecfr.gov/api/versioner/v1/full/{yyyy-mm-dd}/title-37.xml?part=1&section={n}`,
     requested with `Accept-Encoding: gzip`.
3. After a re-check, update `State:`, `Source:`, `Checked:`, and
   `Check kind:` of the entry, and move the entry to the section that matches
   its check kind.
4. Tell the user each point relied on that the checker lists under "Relied on
   but not verified".
5. Read the "Cited but not logged" lines. Each names a provision that another
   file of this skill cites and that no entry names. When the delivered
   advice depends on such a provision, tell the user that it is not verified,
   and add an entry for it under "Not verified" until it is checked.
6. For fee dollar amounts, always direct the user to the current USPTO Fee
   Schedule rather than quoting cached numbers.

## Checked points

### Read against the primary text

* **Application parts, section headings, page format, abstract, claim form,
  drawing rules, ADS benefit window:**
  * State: As listed in `uspto_drafting_requirements.md`. The fee triggers in
    that file have their own entry below. Pages 1 to 5 of the USPTO format
    sample (a granted patent) were not read.
  * Source: USPTO Utility Filing Guide (updated `2026-10-15`), Path to a
    Patent Part IV, Cooper Union slides, format sample. The source list of
    `uspto_drafting_requirements.md` gives their addresses.
  * Checked: 2026-11-26
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: The USPTO updates the Utility Filing Guide page after
    `2026-10-15`.
* **Fee triggers from the content of the draft (late surcharge, excess
  claims, application size):**
  * State: As listed in `uspto_drafting_requirements.md`: a late surcharge
    for fees or the oath filed after the filing date, excess claim fees above
    3 independent or 20 total claims, and an application size fee above 133
    pages filed electronically. Split out of the entry above, where it was
    logged as not volatile.
  * Source: USPTO Utility Filing Guide (updated `2026-10-15`), source G in
    `uspto_drafting_requirements.md`.
  * Checked: 2026-11-26
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: USPTO fee schedule changes (usually each October).
* **DOCX filing, Patent Center validator & 28-font allowlist:**
  * State: DOCX required since `2024-01-17` to avoid surcharge; validator
    error/warning split and 28-font allowlist enforced offline by
    `scripts/export_uspto_docx.py`; bundled August 2025 template contains
    `<w:sdt>`, `customXml/`, and non-allowlisted theme fonts that must be
    stripped before upload.
  * Source: `uspto.gov/patents/docx`, errors/warnings PDF, tips PDF
    (`2024-10-08`), USPTO supported font list, XML inspection of bundled
    template.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The USPTO updates the DOCX page, the errors and warnings
    list, the supported font list, or the DOCX template, or the USPTO fee
    schedule changes (usually each October).
* **PDF rules for drawings and forms:**
  * State: PDF `1.1` to `1.6`, portrait Letter or A4, 100% embedded fonts,
    `>= 300` DPI images, flattened layers, no encryption; enforced offline by
    `scripts/build_drawings_pdf.py`.
  * Source: Patent Center PDF Guidelines (`2024-10-02`).
  * Checked: 2026-11-26
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The USPTO issues Patent Center PDF Guidelines dated after
    `2024-10-02`.
* **Drawing reference characters (`37 CFR 1.84(p)(1)-(5)`):**
  * State: Plain legible characters at least `0.32 cm` high, unenclosed and
    unbracketed (`37 CFR 1.84(p)(1)`, `37 CFR 1.84(p)(3)`); the same part in
    multiple views keeps the same character and one character never names two
    parts (`37 CFR 1.84(p)(4)`); reference characters not mentioned in the
    description shall not appear in the drawings, and reference characters
    mentioned in the description must appear in the drawings
    (`37 CFR 1.84(p)(5)`).
  * Source: eCFR `37 CFR 1.84`, `ecfr.gov`.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: eCFR shows an amendment to `37 CFR 1.84(p)`.
* **AIA first-inventor-to-file, grace period, statutory bar, best mode:**
  * State: `35 U.S.C. § 102` worldwide prior art and applicant-origin grace
    period; best mode still required under `35 U.S.C. § 112(a)` and examined,
    but not an invalidity/unenforceability ground or priority-claim bar.
    Memoranda linked from the AIA examination page other than the Best Mode
    memorandum were not read.
  * Source: USPTO AIA examination page and Best Mode memorandum
    (`2011-09-20`).
  * Checked: 2026-11-26
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: Congress amends a section named in `State:`, or the USPTO
    revises its AIA examination page.
* **On-sale bar and confidential sales (`MPEP § 2152.02(d)`):**
  * State: A sale or offer for sale can bar a patent under
    `35 U.S.C. § 102(a)(1)` when it is commercial, not primarily
    experimental, and the invention is ready for patenting (*Pfaff*). There
    is no geographic limit. A sale by the inventor less than one year before
    the effective filing date falls under the `35 U.S.C. § 102(b)(1)`
    exceptions. A sale that keeps the invention confidential still counts
    (*Helsinn v. Teva*, 2019). Used by the `discovering-inventions` skill for
    its date gate.
  * Source: `MPEP § 2152.02(d)` [R-07.2022],
    `uspto.gov/web/offices/pac/mpep/s2152.html`.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: The USPTO revises `MPEP § 2152.02(d)`, or a later decision
    changes how *Helsinn* is applied.
* **Non-obviousness and direct infringement (`35 U.S.C. § 103`,
  `35 U.S.C. § 271(a)`):**
  * State: `35 U.S.C. § 103` (AIA text): no patent when the differences from
    the prior art are such that the claimed invention as a whole would have
    been obvious, before its effective filing date, to a person having
    ordinary skill in the art; patentability is not negated by the manner in
    which the invention was made. `35 U.S.C. § 271(a)`: whoever without
    authority makes, uses, offers to sell, or sells a patented invention
    within the United States, or imports it, infringes. Subsections `(b)` to
    `(i)` of `§ 271` were not read. The single-actor rule that the skills
    attach to `§ 271(a)` comes from case law (*Akamai*), which has its own
    entry below.
  * Source: Title 35 in MPEP Appendix L,
    `uspto.gov/web/offices/pac/mpep/mpep-9015-appx-l.html` (page last
    modified `2026-03-09`).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: Congress amends `35 U.S.C. § 103` or `§ 271(a)`.
* **Duty of disclosure (`37 CFR 1.56`):**
  * State: Each individual associated with the filing and prosecution (each
    named inventor, each attorney or agent, and every other person
    substantively involved) owes the Office candor and good faith, which
    includes disclosing all information known to that individual to be
    material to patentability. Information is material when it is not
    cumulative and it either establishes a prima facie case of
    unpatentability or is inconsistent with a position the applicant takes.
    The duty lasts for each pending claim until the claim is cancelled or
    withdrawn or the application is abandoned. The duty covers information
    known to the individual; the text states no duty to search.
  * Source: eCFR `37 CFR 1.56` (`57 FR 2034`; last amended by `77 FR 48818`,
    `2012-08-14`), `ecfr.gov`.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: eCFR shows an amendment to `37 CFR 1.56`.
* **Revised AI-assisted inventorship guidance:**
  * State: `90 FR 54636` (`2025-11-28`) rescinds the Feb. 2024 guidance
    (`89 FR 10043`). AI systems are tools; traditional *Burroughs Wellcome*
    human conception governs; *Pannu* applies only among multiple humans; US
    filings cannot claim foreign priority to an application naming an AI tool
    as sole inventor (`Section VI`).
  * Source: `90 FR 54636`, Federal Register document `2025-21457`,
    `federalregister.gov`.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: A Federal Register notice revises or rescinds
    `90 FR 54636`.
* **`35 U.S.C. § 101` eligibility for AI and software (2024-2025):**
  * State: `89 FR 58128` (`2024-07-17`) and Examples `47-49`; Deputy Comm'r
    Kim `2025-08-04` memo (`> 50%` preponderance rule for `§ 101` rejections;
    AI steps not practically performable mentally are not mental processes;
    no magic `"thereby"` clause required); *Ex parte Desjardins*
    (`Appeal No. 2024-000567`, precedential `2025-11-04`); `2025-12-05` MPEP
    Advance Notice updating `MPEP § 2106.04(d)` and `MPEP § 2106.04(d)(1)`
    (conclusory improvement assertion insufficient), `MPEP § 2106.05(a)`, and
    `MPEP § 2106.05(f)`; `2025-12-04` standalone `37 CFR 1.132` SMED memo
    (superseded by the `2026-04-30` and `2026-09-29` SMED memoranda listed
    under Web search only below).
  * Source: Federal Register HTML and all five USPTO PDFs.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The USPTO issues a new eligibility memorandum, example
    set, precedential decision, or revision of the MPEP sections named in
    `State:`.
* **US after-final practice & variable reply clock:**
  * State: After-final reply under `37 CFR 1.116` does not stop the
    `35 U.S.C. § 133` period (`37 CFR 1.113(a)`, `37 CFR 1.135(b)`); filing a
    complete reply within `2` months of final shifts extension-of-time fee
    calculation to the Advisory Action mailing date if mailed after `3`
    months (`MPEP § 706.07(f)`, `6`-month hard cap); merits
    amendments/evidence after final require "good and sufficient reasons"
    (`37 CFR 1.116(b)(3)`, `37 CFR 1.116(e)`, `MPEP § 714.12`,
    `MPEP § 714.13`); AFCP 2.0 ended `2024-12-14`.
  * Source: eCFR Title 37 Part 1 (`2026-11-24`), `ecfr.gov`;
    `MPEP § 706.07(f)`, `MPEP § 714.12`, `MPEP § 714.13`.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: eCFR shows an amendment to a section named in `State:`,
    the MPEP sections are revised, or the USPTO starts or ends an after-final
    program.
* **Track One Prioritized Examination:**
  * State: `37 CFR 1.102(e)` (`90 FR 29990, 29993`, `2025-07-08`): `20,000` annual
    cap; `<= 4` independent claims, `<= 30` total claims, `0` multiple
    dependent claims; available upon original utility e-filing
    (`37 CFR 1.102(e)(1)`) and once with or after an RCE
    (`37 CFR 1.102(e)(2)`).
  * Source: eCFR `37 CFR 1.102(e)`, `ecfr.gov`; USPTO Track One page.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: A Federal Register notice changes the annual cap or the
    claim limits, or eCFR shows an amendment to `37 CFR 1.102(e)`.
* **Foreign Filing License (`35 U.S.C. §§ 184-185`, `37 CFR 5.11-5.15`):**
  * State: Required before filing a US-made invention abroad or with RO/IB
    within `6` months of US filing (`37 CFR 5.11(a)`, `37 CFR 5.11(e)(2)`);
    no license is needed to file a PCT application with RO/US, which construes
    it as a license request before forwarding the record copy (`MPEP § 1832`);
    a US filing automatically petitions for an FFL on its disclosed text
    (`37 CFR 5.12(a)`); a license also covers exporting technical data to
    prepare the filing (`37 CFR 5.11(b)`); obtain a new license before adding
    new matter (`37 CFR 5.12(b)`, `37 CFR 5.14(c)`, `37 CFR 5.15`).
  * Source: eCFR Title 37 Part 5 (`37 CFR 5.11` through `5.15`), `ecfr.gov`;
    `35 U.S.C. § 184` (MPEP Appendix L); `MPEP § 1832`
    (https://www.uspto.gov/web/offices/pac/mpep/s1832.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: eCFR shows an amendment to Title 37 Part 5, or Congress
    amends a section named in the topic.
* **Non-publication request (`35 U.S.C. § 122(b)(2)(B)`, `37 CFR 1.213`):**
  * State: Must be submitted upon filing (`37 CFR 1.213(a)`); subsequent
    foreign/PCT filing requires notice within `45` days or the US application
    is abandoned (`37 CFR 1.213(c)`).
  * Source: eCFR `37 CFR 1.213`, `ecfr.gov`; MPEP Appendix L.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: eCFR shows an amendment to `37 CFR 1.213`.
* **IDS windows, foreign copies & 2025 size-fee assertion (`37 CFR 1.97,
  1.98, 1.17(v)`):**
  * State: `37 CFR 1.97(b)` through `(d)` timing tiers; copies required for
    foreign patent documents as well as NPL (`37 CFR 1.98(a)(2)`);
    undiscounted size fees above `50/100/200` cumulative items
    (`37 CFR 1.17(v)`); mandatory written size-fee assertion in every IDS or
    the IDS is not considered (`37 CFR 1.98(a)(4)`, `37 CFR 1.97(i)`).
  * Source: eCFR `37 CFR 1.97, 1.98, 1.17`, `ecfr.gov`; USPTO Fee Schedule
    (`2026-11-01`).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: USPTO fee schedule changes (usually each October), or
    eCFR shows an amendment to `37 CFR 1.97` or `37 CFR 1.98`.
* **Provisional 2-month benefit restoration (`37 CFR 1.78(b)`):**
  * State: Non-extendable `2`-month unintentional-delay petition window after
    the `12`-month provisional period expires (`35 U.S.C. § 119(e)`).
  * Source: eCFR `37 CFR 1.78`, `ecfr.gov`.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: eCFR shows an amendment to `37 CFR 1.78`.
* **Entity status & discounts (`35 U.S.C. §§ 41(h), 123`; `37 CFR 1.27,
  1.29`):**
  * State: Small entity `<= 500` employees (`60%` general reduction; `80%` on
    electronic basic utility filing fee under `35 U.S.C. § 41(h)(3)`); micro
    entity (`80%` reduction under `37 CFR 1.29(a)` gross-income or
    `37 CFR 1.29(d)` US higher-ed basis, verified on each fee payment date).
    The gross-income basis has four conditions: small-entity qualification,
    `<= 4` prior non-provisionals, the gross-income limit, and no
    assignment, license, or obligation to an entity above that limit; the
    last three apply to each applicant, inventor, and joint inventor.
    Note: WIPO Manual p. 127/129 states an outdated `50%` US small-entity
    figure; follow `35 U.S.C. § 41(h)` and the current USPTO Fee Schedule.
  * Source: eCFR `37 CFR 1.27, 1.29`, `ecfr.gov`; MPEP Appendix L; USPTO Fee
    Schedule (`2026-11-01`).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: USPTO fee schedule changes (usually each October), or
    Congress changes a discount percentage.
* **PCT Treaty, PCT Regulations, IP5 CAF & National-Phase Guide:**
  * State: PCT Articles `3-12, 18-29, 33`; PCT Rules `5, 6, 8, 11, 13,
    20.5-20.8` (`2026-01-01`), AI `§§ 204, 207`, and WIPO `Rule 20.8`
    reservations (`2026-09-03`); IP5 CAF v2.0 & Annex I (`2012-01-27`); WIPO
    National-Phase Guide `NP 1.001-6.034` (`2025-09-04`); WIPO Patent
    Drafting Manual 2nd ed. including endnotes `1-48` and Figs. `9-10`. The
    volatile parts are the national-phase reservations and the office limits.
  * Source: The documents named in `State:`. The WIPO Manual body was read
    via 5 slice agents plus direct page, endnote, and figure verification.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: PCT Regulations amended (1 January or 1 July), or WIPO
    updates the `Rule 20.8` reservations or the National-Phase Guide.
* **Foreign-applicant mandatory practitioner rule (`91 FR 13510`, `37 CFR 1.9,
  1.31, 1.32, 1.33`):**
  * State: Published `2026-03-20` and effective `2026-07-20`: any applicant
    (including even one co-inventor or co-applicant in a mixed-domicile
    filing) domiciled outside the United States or its territories, regardless
    of citizenship, must be represented by a registered US patent practitioner
    who signs every paper under `37 CFR 1.31` and `37 CFR 1.33(b)`; an
    ADS without a practitioner signature is treated as a transmittal letter,
    and replies or IDSs are not entered or considered. A filing date is
    still accorded under `37 CFR 1.53` without the signature (Response 1 of
    the notice), and a practitioner must sign a micro-entity certification.
    A juristic entity named as applicant needs a practitioner for every
    paper wherever it is domiciled (`37 CFR 1.31(a)(1)`, `1.33(b)(3)`).
  * Source: `91 FR 13510` (`2026-03-20`, eff. `2026-07-20`), document
    `2026-05564`, `federalregister.gov`; eCFR `37 CFR 1.9, 1.31, 1.32, 1.33`,
    `ecfr.gov`.
  * Checked: 2026-11-27
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: Before relying on domicile or representation rules, or when
    eCFR amends `37 CFR 1.31` or `1.33`.
* **Unintentional-delay petitions filed more than 1 year after missed deadline
  (`91 FR 37826`, `37 CFR 1.55, 1.78, 1.137, 1.378, 1.1051`):**
  * State: Published `2026-06-24`, effective `2026-08-13`: unintentional-delay petitions (revival,
    late maintenance fee, or delayed priority or benefit claim) filed more
    than `1` year after the missed deadline (shortened from `2` years) require
    a detailed explanation of the entire delay and carry the higher petition
    fee tier.
  * Source: `91 FR 37826` (`2026-06-24`, eff. `2026-08-13`), document
    `2026-12717`, `federalregister.gov`; `37 CFR 1.55, 1.78, 1.137, 1.378,
    1.1051`.
  * Checked: 2026-11-27
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: Before filing a delayed petition or when the USPTO fee
    schedule or `37 CFR 1.137` / `1.378` changes.
* **Continuing-application surcharges (`37 CFR 1.17(w)`):**
  * State: Continuing applications filed more than `6` or `9` years after the
    earliest filing date for which benefit is claimed under `35 U.S.C. §§
    120, 121, 365(c), or 386(c)` pay a surcharge; provisional and foreign
    priority dates do not count. Used in `allowance_and_prosecution.md` and
    `filing_package_and_checklists.md`.
  * Source: eCFR `37 CFR 1.17(w)`, `ecfr.gov`.
  * Checked: 2026-11-27
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: USPTO fee schedule changes (usually each October).
* **USPTO *Berkheimer* memorandum (`2018-04-19`):**
  * State: At Step 2B an examiner may support a finding that an additional
    element is well-understood, routine, or conventional with a citation to
    an express statement in the specification, or to a statement made by the
    applicant during prosecution (memorandum section III.A.1). A
    specification makes that showing when it describes the element as
    "well-understood or routine or conventional (or an equivalent term)", as
    a commercially available product, or as so well known that its
    particulars need not be described to satisfy `35 U.S.C. § 112(a)`. The
    words "generic" and "standard" in the skill's avoid-list are the skill's
    reading of "an equivalent term". Used in
    `stage2_uspto_specification_and_drawings.md` and
    `allowance_and_prosecution.md`.
  * Source: USPTO memorandum *Changes in Examination Procedure Pertaining to
    Subject Matter Eligibility, Recent Subject Matter Eligibility Decision
    (Berkheimer v. HP, Inc.)*, `2018-04-19`,
    https://www.uspto.gov/sites/default/files/documents/memo-berkheimer-20180419.PDF.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: The USPTO issues a new eligibility memorandum or revises
    the Step 2B evidence requirements in MPEP chapter 2100.
* **Restriction criteria (`35 U.S.C. § 121`, `MPEP § 803`, `MPEP § 806.05`):**
  * State: When two or more independent and distinct inventions are claimed
    in one application, the Director may require restriction to one of them,
    and a divisional application keeps the original filing date
    (`35 U.S.C. § 121`). The two criteria for a proper requirement are in
    `MPEP § 803`: the inventions are independent or distinct as claimed, and
    examining them together would be a serious search or examination burden.
    `MPEP § 806.05` and its subsections define distinctness for related
    inventions; a process and an apparatus are distinct when the process can
    be practiced by a materially different apparatus or by hand, or the
    apparatus can practice a materially different process
    (`MPEP § 806.05(e)`). Only `MPEP § 806.05` (lead text) and
    `MPEP § 806.05(e)` were read out of the 806.05 subsections. Used in
    `allowance_and_prosecution.md` and `stage2_claims_and_eligibility.md`.
  * Source: `35 U.S.C. § 121` (MPEP Appendix L,
    https://www.uspto.gov/web/offices/pac/mpep/mpep-9015-appx-l.html);
    `MPEP § 803` [R-07.2022 text as served],
    https://www.uspto.gov/web/offices/pac/mpep/s803.html; `MPEP § 806.05`
    [R-08.2012], https://www.uspto.gov/web/offices/pac/mpep/s806.html (page
    last modified `2026-03-09`).
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: MPEP chapter 800 is revised, or Congress amends
    `35 U.S.C. § 121`.
* **Enablement across the claimed class (*Amgen v. Sanofi*, `2023`):**
  * State: If a patent claims an entire class, the specification must enable
    a person skilled in the art to make and use the entire class; "the more
    one claims, the more one must enable". An example or a few examples can
    suffice when the specification also discloses a general quality running
    through the class, and a reasonable amount of experimentation is
    allowed. The skill's advice to give several working examples that span a
    functional claim is a drafting convention drawn from this, not a rule
    stated in the opinion. Used in `allowance_and_prosecution.md` and
    `stage2_uspto_specification_and_drawings.md`.
  * Source: *Amgen Inc. v. Sanofi*, No. 21-757, 598 U.S. ___ (decided
    `2023-05-18`), slip opinion pages 13 to 15,
    https://www.supremecourt.gov/opinions/22pdf/21-757_k5g1.pdf.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: The Supreme Court or the Federal Circuit sitting en banc
    restates the enablement standard of `35 U.S.C. § 112(a)`.
* **EPO added matter (Article `123(2)` EPC):**
  * State: Article `123(2)` EPC itself says only that an application or
    patent may not be amended to contain subject-matter extending beyond the
    content of the application as filed. The "directly and unambiguously
    derivable" test is the EPO's standard for applying it (Guidelines H-IV,
    2.1, citing G 2/10). A feature taken in isolation from a disclosed
    combination is allowed only if it is not inextricably linked to the other
    features of that embodiment and the overall disclosure justifies
    isolating it (Guidelines H-V, 3.2.1). Used in
    `allowance_and_prosecution.md` and
    `stage2_uspto_specification_and_drawings.md`.
  * Source: Article 123 EPC, https://www.epo.org/en/legal/epc/2020/a123.html;
    EPO Guidelines for Examination (2026 edition as served), Part H,
    Chapter IV, 2.1,
    https://www.epo.org/en/legal/guidelines-epc/2026/h_iv_2_1.html, and
    Chapter V, 3.2.1,
    https://www.epo.org/en/legal/guidelines-epc/2026/h_v_3_2_1.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: The EPO publishes a new edition of the Guidelines for
    Examination (normally each spring), or the Enlarged Board decides a
    referral on Article `123(2)` EPC.
* **EPO claim fee threshold (`16th` claim):**
  * State: A European application with more than fifteen claims incurs a
    claims fee for the sixteenth and each subsequent claim (Rule 45(1) EPC);
    the same threshold applies on entry into the European phase (Rule 162(1)
    EPC). An unpaid claims fee means the claim is deemed abandoned (Rule
    45(3), Rule 162(4) EPC). The amounts are in the Rules relating to Fees
    and are not recorded here. Used in `allowance_and_prosecution.md` and
    `foreign_filing_pct.md`.
  * Source: Rule 45 EPC, https://www.epo.org/en/legal/epc/2020/r45.html;
    Rule 162 EPC, https://www.epo.org/en/legal/epc/2020/r162.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: The Administrative Council amends Rule 45 or Rule 162 EPC
    or the Rules relating to Fees.
* **Divided infringement (*Akamai v. Limelight*, Fed. Cir. `2015`, en banc):**
  * State: Direct infringement under `35 U.S.C. § 271(a)` occurs where all
    steps of a claimed method are performed by or attributable to a single
    entity. Another's steps are attributed to an entity that directs or
    controls the performance (including by conditioning participation or a
    benefit on performing a step and setting the manner or timing), or where
    the actors form a joint enterprise. The opinion concerns method claims;
    the skill's extension to system claims rests on the WIPO Manual. Used in
    `stage1_grill_and_disclosure.md` and `stage2_claims_and_eligibility.md`.
  * Source: *Akamai Technologies, Inc. v. Limelight Networks, Inc.*, Nos.
    2009-1372 and others (Fed. Cir., decided `2015-08-13`, en banc, per
    curiam), court's own PDF,
    https://www.cafc.uscourts.gov/opinions-orders/9-1372.opinion.8-11-2015.1.pdf.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: The Federal Circuit en banc or the Supreme Court restates
    the attribution test for `35 U.S.C. § 271(a)`.
* **Nonce words and `35 U.S.C. § 112(f)` (*Williamson v. Citrix*, Fed. Cir.
  `2015`; `MPEP § 2181`):**
  * State: A claim term without "means" is presumed not to invoke
    `35 U.S.C. § 112(f)`, but the presumption is not strong and is overcome
    when the term fails to recite sufficiently definite structure. "Module"
    is a nonce word, and "mechanism", "element", and "device" can work the
    same way. For a computer-implemented function the specification must
    disclose an algorithm, or the claim is indefinite under
    `35 U.S.C. § 112(b)`. `MPEP § 2181` lists further generic placeholders
    ("unit for", "component for", "member for", "apparatus for", "machine
    for", "system for"); "logic for" is the skill's addition and appears in
    neither text. Of `MPEP § 2181`, only the placeholder list in subsection I was read. Used in
    `stage2_claims_and_eligibility.md`.
  * Source: *Williamson v. Citrix Online, LLC*, No. 2013-1130 (Fed. Cir.,
    decided `2015-06-16`, en banc in part), court's own PDF,
    https://www.cafc.uscourts.gov/opinions-orders/13-1130.opinion.6-11-2015.1.pdf;
    `MPEP § 2181`, https://www.uspto.gov/web/offices/pac/mpep/s2181.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: The Federal Circuit en banc revisits *Williamson*, or the
    USPTO revises `MPEP § 2181`.
* **Signals per se (*In re Nuijten*, Fed. Cir. `2007`; `MPEP § 2106.03`):**
  * State: A transitory, propagating signal is not a process, machine,
    manufacture, or composition of matter, so a claim that covers one is not
    directed to statutory subject matter under `35 U.S.C. § 101`.
    `MPEP § 2106.03` repeats the holding. The "non-transitory" wording for a
    medium claim is the skill's convention for keeping such signals out of
    the claim scope. Used in `stage2_claims_and_eligibility.md`.
  * Source: *In re Nuijten*, No. 2006-1371, 500 F.3d 1346 (Fed. Cir.
    `2007-09-20`), court's own PDF,
    https://www.cafc.uscourts.gov/opinions-orders/06-1371.pdf;
    `MPEP § 2106.03` [R-07.2022],
    https://www.uspto.gov/web/offices/pac/mpep/s2106.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: The USPTO revises `MPEP § 2106.03`.
* **"At least one of A and B" (*SuperGuide v. DirecTV*, Fed. Cir. `2004`):**
  * State: The phrase "at least one of" before a list of categories joined
    by "and" was construed conjunctively: at least one value of each
    category. The skill therefore writes "at least one of A or B" and defines
    the phrase disjunctively in the description. Used in
    `stage2_claims_and_eligibility.md` and
    `stage2_uspto_specification_and_drawings.md`.
  * Source: *SuperGuide Corp. v. DirecTV Enterprises, Inc.*, 358 F.3d 870
    (Fed. Cir. 2004), the part headed B. "At least one of". The court site
    does not serve this opinion, law.justia.com refused the fetch, and
    courtlistener.com did not answer; the reporter text was read on a public
    mirror,
    https://law.resource.org/pub/us/case/reporter/F3/358/358.F3d.870.02-1594.02-1562.02-1561.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: Before relying on a fine edge of the construction; read
    the opinion on the court's or an official reporter's site if one becomes
    reachable.
* **Patent term adjustment reduced by late replies and by an RCE (`37 CFR
  1.702-1.705`):**
  * State: Any time beyond three months taken to reply to an Office notice
    or action is deducted from the adjustment, whatever reply period the
    action sets (`37 CFR 1.704(b)`). The three-year pendency adjustment does
    not count time consumed by continued examination: the period from the
    filing of a request for continued examination to the mailing of the
    notice of allowance is excluded (`37 CFR 1.702(b)(1)`,
    `37 CFR 1.703(b)(1)`). Only the cited paragraphs of `37 CFR 1.702`
    through `37 CFR 1.705` were read closely. Used in
    `post_filing_responses.md`.
  * Source: eCFR `37 CFR 1.702`, `37 CFR 1.703`, `37 CFR 1.704`,
    `37 CFR 1.705` (version of `2026-11-24`), `ecfr.gov`.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: eCFR shows an amendment to `37 CFR 1.702` through
    `37 CFR 1.705`.
* **Who signs when several inventors are the applicant (`37 CFR 1.33(b)(3)`,
  `37 CFR 1.42(a)`, `37 CFR 1.31(a)`, `37 CFR 1.32(c)(1)`):**
  * State: Papers are signed by a practitioner or by "the applicant"
    (`37 CFR 1.33(b)(3)`), and the applicant is the inventor or all of the
    joint inventors (`37 CFR 1.42(a)`), so each joint inventor signs. The
    applicant may give a power of attorney to one or more joint inventors
    (`37 CFR 1.31(a)`, `37 CFR 1.32(c)(1)`); all joint inventor-applicants
    sign that power, including the one who receives it, and form PTO/AIA/81
    serves for it (`MPEP § 402.02(a)`). Used in `post_filing_responses.md`
    and `filing_package_and_checklists.md`.
  * Source: eCFR `37 CFR 1.31`, `37 CFR 1.32`, `37 CFR 1.33`, `37 CFR 1.42`,
    `37 CFR 1.45` (version of `2026-11-24`, as amended by `91 FR 13519`),
    `ecfr.gov`; `MPEP § 402.02(a)`,
    https://www.uspto.gov/web/offices/pac/mpep/s402.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: eCFR shows an amendment to `37 CFR 1.31`, `37 CFR 1.32`,
    `37 CFR 1.33`, or `37 CFR 1.42`.
* **Notification of loss of entity status (`37 CFR 1.27(g)(2)`,
  `37 CFR 1.29(i)`):**
  * State: The two rules have different triggers. Loss of micro entity
    status must be notified before or with the payment of any fee after the
    status is lost (`37 CFR 1.29(i)`). Loss of small entity status must be
    notified before or with the earliest issue fee or maintenance fee due
    after the status is lost; until then small-entity fees may still be paid
    (`37 CFR 1.27(g)(1)-(2)`). Paying the larger fee is not a notification
    under either rule. The skill stated one trigger for both until
    2026-11-28. Used in `filing_package_and_checklists.md`.
  * Source: eCFR `37 CFR 1.27`, `37 CFR 1.29` (version of `2026-11-24`),
    `ecfr.gov`.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: eCFR shows an amendment to `37 CFR 1.27` or
    `37 CFR 1.29`.
* **Continuation-in-part risks (`35 U.S.C. § 154(a)(2)`, `MPEP § 201.08`):**
  * State: A continuation-in-part repeats a substantial portion of a
    copending earlier application and adds matter (`MPEP § 201.08`). The
    patent term ends 20 years from the filing date of the earliest
    application referenced under `35 U.S.C. § 120` (`35 U.S.C. § 154(a)(2)`).
    A claim that relies on the added matter has the later filing date as its
    effective filing date (`35 U.S.C. § 100(i)`), so the parent's publication
    is prior art against it once it is more than one year older, when the
    `35 U.S.C. § 102(b)(1)` exception no longer applies. Used in
    `filing_package_and_checklists.md`.
  * Source: `35 U.S.C. § 100(i)`, `35 U.S.C. § 102(b)(1)`,
    `35 U.S.C. § 154(a)(2)` (MPEP Appendix L,
    https://www.uspto.gov/web/offices/pac/mpep/mpep-9015-appx-l.html);
    `MPEP § 201.08` [R-07.2022],
    https://www.uspto.gov/web/offices/pac/mpep/s201.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: Congress amends `35 U.S.C. § 154(a)` or `35 U.S.C. § 120`.
* **Patent Center identity verification:**
  * State: Since `2025-09-11` identity verification is required to access
    Patent Center, and guest and unregistered users no longer have access. A
    filer creates a USPTO.gov account, verifies identity (online through
    ID.me, or by a mailed paper form that the USPTO says may take up to 10
    business days), and self-enrolls in Patent Center. Used in `SKILL.md` and
    `filing_package_and_checklists.md`.
  * Source: USPTO, "Getting started: Patent Center new users",
    https://www.uspto.gov/patents/apply/applying-online/getting-started-new-users;
    USPTO notice "Effective tomorrow: Identity verification will be required
    for all Patent Center users" (`2025-09-10`),
    https://www.uspto.gov/subscription-center/2025/effective-tomorrow-identity-verification-will-be-required-all-patent.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: Before an urgent filing, or when the USPTO changes the
    Patent Center access or verification procedure.
* **Application arrangement, summary, abstract, and drawing content
  (`37 CFR 1.72`, `37 CFR 1.73`, `37 CFR 1.77`, `37 CFR 1.81`,
  `37 CFR 1.83`, `MPEP § 608.01(a)`, `MPEP § 608.01(b)`, `MPEP § 608.01(m)`,
  `MPEP § 608.01(p)`):**
  * State: `37 CFR 1.77(a)` orders the application elements and
    `37 CFR 1.77(b)` the specification sections; the uppercase, unbolded,
    non-underlined heading style is a "should" in `37 CFR 1.77(c)`
    (`MPEP § 608.01(a)` reproduces the rule). The brief summary should be
    commensurate with the invention as claimed (`37 CFR 1.73`). The abstract starts on a
    separate sheet and preferably does not exceed 150 words
    (`37 CFR 1.72(b)`); `MPEP § 608.01(b)` says to avoid "means" and "said",
    phrases that can be implied, purported merits, and speculative
    applications. Drawings are required where necessary to understand the
    subject matter (`37 CFR 1.81(a)`) and must show every feature specified
    in the claims (`37 CFR 1.83(a)`). Each claim begins with a capital
    letter and ends with a period, and parenthesized reference characters
    are allowed without effect on scope (`MPEP § 608.01(m)`); claim elements
    are separated by line indentation (`37 CFR 1.75(i)`). Paper examples
    must not be presented as work done or written in the past tense
    (`MPEP § 608.01(p)`, subsection II). Other subsections of these MPEP
    sections were not read.
  * Source: eCFR `37 CFR 1.72`, `37 CFR 1.73`, `37 CFR 1.75`, `37 CFR 1.77`,
    `37 CFR 1.81`, `37 CFR 1.83` (version of `2026-11-24`), `ecfr.gov`; `MPEP § 608.01(a)`,
    `MPEP § 608.01(b)`, `MPEP § 608.01(m)`, `MPEP § 608.01(p)`,
    https://www.uspto.gov/web/offices/pac/mpep/s608.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: eCFR shows an amendment to a section named in the topic,
    or the USPTO revises `MPEP § 608.01`.
* **Filing statutes, data sheet, and inventor papers (`35 U.S.C. § 111`,
  `35 U.S.C. § 112`, `35 U.S.C. § 115`, `35 U.S.C. § 116`,
  `35 U.S.C. § 118`, `37 CFR 1.48`, `37 CFR 1.63`, `37 CFR 1.64`,
  `37 CFR 1.76`):**
  * State: A non-provisional needs a specification, drawing, and oath or
    declaration (`35 U.S.C. § 111(a)`); a provisional needs a
    `35 U.S.C. § 112(a)` specification and drawing, needs no claim, and is
    abandoned 12 months after filing (`35 U.S.C. § 111(b)`). The
    specification concludes with claims particularly pointing out the
    invention (`35 U.S.C. § 112(b)`). Each inventor executes an oath or
    declaration, an assignment may carry the required statements, and a
    substitute statement is allowed in set circumstances
    (`35 U.S.C. § 115(a)`, `(d)`, `(e)`; `37 CFR 1.63`, `37 CFR 1.64`); a
    signer must have reviewed and understood the application
    (`37 CFR 1.63(c)`). Joint inventors apply jointly (`35 U.S.C. § 116`),
    an assignee or obligated assignee may apply (`35 U.S.C. § 118`), and
    inventorship is corrected under `37 CFR 1.48`. The data sheet carries
    each inventor's legal name, residence, and mailing address, and the
    benefit and priority claims (`37 CFR 1.76(a)`, `(b)(1)`, `(b)(5)-(6)`).
    The form numbers PTO/AIA/01 and PTO/AIA/02 match the USPTO forms page.
  * Source: Title 35 in MPEP Appendix L,
    https://www.uspto.gov/web/offices/pac/mpep/mpep-9015-appx-l.html; eCFR
    `37 CFR 1.48`, `37 CFR 1.63`, `37 CFR 1.64`, `37 CFR 1.76` (version of
    `2026-11-24`), `ecfr.gov`; https://www.uspto.gov/patents/apply/forms.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: Congress amends a section named in the topic, or eCFR
    shows an amendment to `37 CFR 1.63`, `37 CFR 1.64`, or `37 CFR 1.76`.
* **Paragraphs of `37 CFR 1.16` that set fee triggers:**
  * State: The paragraph letters match the topics the skill cites them for:
    late-filing surcharge for a non-provisional (`37 CFR 1.16(f)`) and for a
    provisional (`37 CFR 1.16(g)`), each independent claim in excess of
    three (`37 CFR 1.16(h)`), each claim in excess of 20 (`37 CFR 1.16(i)`),
    and an application that contains a multiple dependent claim
    (`37 CFR 1.16(j)`). Amounts are not recorded; read the USPTO fee
    schedule.
  * Source: eCFR `37 CFR 1.16` (version of `2026-11-24`), `ecfr.gov`.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: USPTO fee schedule changes (usually each October).
* **Term, provisional rights, third-party submissions, design patents, and
  the government-support statement (`35 U.S.C. § 122(e)`,
  `35 U.S.C. § 154(d)`, `35 U.S.C. § 171`, `35 U.S.C. § 202(c)(6)`,
  `37 CFR 1.290`):**
  * State: Provisional rights to a reasonable royalty run from publication
    to grant (`35 U.S.C. § 154(d)`). A third party may submit patents,
    published applications, and printed publications with a concise
    description of relevance before the earlier of the notice of allowance
    and the later of 6 months after publication and the first rejection
    (`35 U.S.C. § 122(e)`, `37 CFR 1.290`). A design patent covers a new,
    original, and ornamental design for an article of manufacture
    (`35 U.S.C. § 171`). A contractor's application must state that the
    invention was made with Government support and that the Government has
    certain rights (`35 U.S.C. § 202(c)(6)`).
  * Source: Title 35 in MPEP Appendix L,
    https://www.uspto.gov/web/offices/pac/mpep/mpep-9015-appx-l.html; eCFR
    `37 CFR 1.290` (version of `2026-11-24`), `ecfr.gov`.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: No
  * Re-check when: Congress amends a section named in the topic.
* **MPEP sections cited for eligibility, definiteness, and secondary
  evidence (`MPEP § 2106`, `MPEP § 2173.05(b)`, `MPEP § 2173.05(u)`,
  `MPEP § 716.01(a)`, `MPEP § 716.02`, `MPEP § 716.04`):**
  * State: `MPEP § 2106` summarizes the eligibility steps, including the
    Step 2A question of whether a claim that recites a judicial exception is
    integrated into a practical application; the Prong Two analysis itself is
    in `MPEP § 2106.04(d)`, which has its own entry above. A term of degree
    is definite when the specification gives a standard for measuring it
    (`MPEP § 2173.05(b)`). A trademark or trade name used in a claim to
    identify a product makes the claim indefinite (`MPEP § 2173.05(u)`).
    Objective evidence of non-obviousness must be considered
    (`MPEP § 716.01(a)`); `MPEP § 716.02` covers unexpected results only, and
    `MPEP § 716.04` covers long-felt need and failure of others. Only the
    lead text of each section was read.
  * Source: https://www.uspto.gov/web/offices/pac/mpep/s2106.html,
    https://www.uspto.gov/web/offices/pac/mpep/s2173.html,
    https://www.uspto.gov/web/offices/pac/mpep/s716.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: The USPTO revises MPEP chapter 2100 or `MPEP § 716`.

### Web search only

A search summary reported this point; the primary document was not opened.
Confirm on `uspto.gov` before relying on it.

* **2026 Subject Matter Eligibility Declaration (SMED) memoranda (`2026-04-30`,
  `2026-09-29`):**
  * State: The `2026-04-30` USPTO memorandum (*Best Practices for Submission
    of Rule 132 Subject Matter Eligibility Declarations (SMEDs)*) supersedes
    the `2025-12-04` practitioner SMED memo, and the `2026-09-29` flowchart
    addendum reinforces the `> 50%` preponderance standard (tie goes to the
    applicant) for `35 U.S.C. § 101` rejections and `37 CFR 1.132` SMEDs.
  * Source: `uspto.gov` web search (`2026-04-30` SMED best-practices
    memorandum; `2026-09-29` flowchart addendum).
  * Checked: 2026-11-27
  * Check kind: Web search
  * Volatile: Yes
  * Re-check when: The USPTO issues a further `35 U.S.C. § 101` or `37 CFR
    1.132` SMED memorandum or incorporates the `2026` memos into the MPEP;
    read the full USPTO PDFs.

## Not verified

No entry is listed here on 2026-11-28: every point that this section held was
read against its primary text on that day and moved to "Checked points". Add
an entry here for any point taken from model recall, and for any provision
that the checker lists under "Cited but not logged" until it is checked.

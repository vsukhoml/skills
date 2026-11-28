# Law currency log: post-filing, deadlines, and PCT procedures

This file is the second part of the law currency log. It covers post-filing
Office responses, USPTO and PCT deadline computation, and PCT filing steps
used in `post_filing_responses.md`, `foreign_filing_pct.md`,
`uspto_drafting_requirements.md`, and `scripts/patent_docket.py`. The field
definitions, check kinds, and update steps live in `law_currency.md`.

## Contents

1. [Checked points](#checked-points)

## Checked points

### Read against the primary text

* **Reply to a non-final Office action and manner of amendment:**
  * State: A reply must answer every ground of objection and rejection and
    state specific distinctions over the applied references (`37 CFR 1.111(b)`,
    `37 CFR 1.111(c)`). Claim amendments require a complete listing of all
    claims ever presented with a status identifier on each, underline and
    strike-through (or double brackets for five or fewer characters) on
    `(Currently amended)` claims, no renumbering, each amendment section on a
    separate sheet, and no new matter (`37 CFR 1.121(b)-(h)`, `37 CFR 1.126`);
    a substitute specification needs a no-new-matter statement plus marked-up
    and clean copies (`37 CFR 1.125(b)-(c)`). Recorded in
    `post_filing_responses.md`, section D.
  * Source: `37 CFR 1.111`, `37 CFR 1.121`, `37 CFR 1.125`, `37 CFR 1.126`
    (https://www.ecfr.gov/current/title-37/section-1.121); `MPEP § 714`
    (subsections I, II.A-II.H), `MPEP § 714.02`, `MPEP § 714.03`,
    `MPEP § 714.10`, `MPEP § 2163.06`
    (https://www.uspto.gov/web/offices/pac/mpep/s714.html, s2163.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: `37 CFR 1.121` is amended, or Patent Center changes the
    accepted format of follow-on amendments.
* **Reply periods, time computation, extensions, abandonment, and revival:**
  * State: Shortened statutory periods are usually 2 months for a
    restriction-only or Quayle action and 3 months for an
    action on the merits, never less than 30 days, with a 6-month statutory
    maximum (`35 U.S.C. § 133`). Month periods end on the same day of the
    month or the last day of a shorter month (`MPEP § 710.01(a)`); a last day
    on a weekend or DC federal holiday rolls to the next business day
    (`35 U.S.C. § 21(b)`, `37 CFR 1.7`). Extensions under `37 CFR 1.136(a)`
    reach at most 5 months: statutory periods can never extend past the
    6-month statutory maximum (`35 U.S.C. § 133`), whereas non-statutory time
    limits such as a 2-month Notice to File Missing Parts can be extended by
    up to 5 months (7 months total; `MPEP § 710.02(d)`). Silence causes
    abandonment (`37 CFR 1.135`); revival needs an unintentional-delay petition
    (`37 CFR 1.137(a)-(c)`); an Office error reported within 1 month restarts
    the period (`MPEP § 710.06`). Used in `post_filing_responses.md` and
    `scripts/patent_docket.py`.
  * Source: `35 U.S.C. § 21(b)`, `35 U.S.C. § 133` (MPEP Appendix L);
    `37 CFR 1.6(a)(4)`, `37 CFR 1.7`, `37 CFR 1.53(f)`, `37 CFR 1.116`,
    `37 CFR 1.134`, `37 CFR 1.135`, `37 CFR 1.136`, `37 CFR 1.137`
    (https://www.ecfr.gov/current/title-37/section-1.136); `MPEP § 601.01(a)`,
    `MPEP § 710.01(a)`, `MPEP § 710.02(b)`, `MPEP § 710.02(d)`,
    `MPEP § 710.05`, `MPEP § 710.06`
    (https://www.uspto.gov/web/offices/pac/mpep/s710.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: `37 CFR 1.7` or `37 CFR 1.136` is amended, or the USPTO
    changes default shortened statutory periods in `MPEP § 710.02(b)`.
* **Who signs a reply and signature form:**
  * State: Papers are signed by the applicant or a patent practitioner;
    papers for a juristic entity, or for an applicant with a party domiciled
    outside the United States or its territories, must be signed by a
    practitioner (`37 CFR 1.33(b)(3)`). An S-signature places the signer's
    name between forward slashes with the printed name adjacent
    (`37 CFR 1.4(d)(2)`). Recorded in `post_filing_responses.md`.
  * Source: `37 CFR 1.4(d)(2)`, `37 CFR 1.33(b)`
    (https://www.ecfr.gov/current/title-37/section-1.33).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: `37 CFR 1.33` or `37 CFR 1.4` is amended.
* **Pre-examination notices (Missing Parts, Corrected Application Papers):**
  * State: Missing fees, claims, or the inventor's oath draw a notice (usually
    2 months, extendable under `37 CFR 1.136(a)`) and the `37 CFR 1.16(f)`
    surcharge; the oath can wait until issue fee payment only with a signed
    ADS naming each inventor, legal name, mailing address, and residence
    (`37 CFR 1.53(f)(3)`); papers failing `37 CFR 1.52` or drawings failing
    `37 CFR 1.84` draw a Notice to File Corrected Application Papers without
    changing the filing date. Cited MPEP subsections read; rest of chapters
    601 and 608 not read. Recorded in `post_filing_responses.md`, section B.
  * Source: `37 CFR 1.16(f)`, `37 CFR 1.16(g)`, `37 CFR 1.52`,
    `37 CFR 1.53(b)`, `37 CFR 1.53(c)`, `37 CFR 1.53(f)`, `37 CFR 1.53(g)`,
    `37 CFR 1.84`; `MPEP § 506`, `MPEP § 601.01(a)`, `MPEP § 608.01`,
    `MPEP § 608.02(a)`, `MPEP § 710.02(d)`, `MPEP § 714.01(e)`
    (https://www.uspto.gov/web/offices/pac/mpep/s601.html, s506.html,
    s608.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The USPTO changes missing-parts practice, DOCX surcharge
    rules, or the fee schedule.
* **No new matter after filing:**
  * State: No amendment may introduce new matter into the disclosure
    (`35 U.S.C. § 132(a)`, `37 CFR 1.121(f)`, `37 CFR 1.53(b)`); new matter
    in claims is rejected under `35 U.S.C. § 112(a)` and must be canceled
    from the description.
  * Source: `35 U.S.C. § 132(a)` as reproduced in `MPEP § 608.04`;
    `MPEP § 608.04`, `MPEP § 608.04(a)`, `MPEP § 2163.06`
    (https://www.uspto.gov/web/offices/pac/mpep/s608.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: Congress amends `35 U.S.C. § 132`.
* **Restriction and election of species:**
  * State: The applicant must elect one invention even when traversing
    (`37 CFR 1.143`); a traverse needs specific reasons to keep the right to
    petition under `37 CFR 1.144` no later than the notice of appeal;
    non-elected claims are withdrawn (`37 CFR 1.142(b)`) and can be rejoined
    only if they depend from or include all limitations of an allowable claim
    (`MPEP § 821.04`); election of species follows `37 CFR 1.146`. The criteria
    of `MPEP § 803` and `MPEP § 806.05` have their own entry in
    `law_currency.md`. Recorded in `post_filing_responses.md`, section C.
  * Source: `37 CFR 1.141`, `37 CFR 1.142`, `37 CFR 1.143`, `37 CFR 1.144`,
    `37 CFR 1.145`, `37 CFR 1.146`
    (https://www.ecfr.gov/current/title-37/section-1.143); `MPEP § 201.06`,
    `MPEP § 809.02(a)`, `MPEP § 818`, `MPEP § 818.01`, `MPEP § 818.01(a)`,
    `MPEP § 818.01(c)`, `MPEP § 821.01`, `MPEP § 821.02`, `MPEP § 821.04`
    (https://www.uspto.gov/web/offices/pac/mpep/s818.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: MPEP chapter 800 is revised.
* **Rules used in the remarks blocks:**
  * State: Anticipation requires every claim element in one reference
    (`MPEP § 2131`); claim terms need clear support or antecedent basis in the
    description (`37 CFR 1.75(d)(1)`); nonstatutory double patenting can be
    answered by a terminal disclaimer (`37 CFR 1.321(c)`); declarations under
    `37 CFR 1.130` (own disclosure within one year) and `37 CFR 1.132` (other
    evidence); an allowable dependent claim is rewritten in independent form
    (`MPEP § 707.07(j)`, form paragraph 7.43); drawing objections are not held
    in abeyance (`37 CFR 1.85(a)`). Cited MPEP paragraphs read; `MPEP § 2141`
    through `2145` were not opened.
  * Source: `37 CFR 1.75`, `37 CFR 1.85`, `37 CFR 1.130`, `37 CFR 1.132`,
    `37 CFR 1.321`; `MPEP § 707.07(j)`, `MPEP § 804.02`, `MPEP § 1490`,
    `MPEP § 2131` (https://www.ecfr.gov/current/title-37/part-1).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: The argument patterns for `35 U.S.C. § 101` or `§ 103`
    are expanded, or `37 CFR 1.321` is amended.
* **Options after a final rejection:**
  * State: Reply under `37 CFR 1.116`, RCE under `37 CFR 1.114` (form
    PTO/SB/30, `37 CFR 1.111` submission, fee; cannot switch inventions),
    notice of appeal under `37 CFR 41.31` once twice rejected (brief due 2
    months later under `37 CFR 41.37`), or a continuing application filed
    while the parent is copending (`MPEP § 211.01(b)`). Recorded in
    `post_filing_responses.md`, section E.
  * Source: `37 CFR 1.113`, `37 CFR 1.114`, `37 CFR 1.116`, `37 CFR 41.31`,
    `37 CFR 41.37(a)-(e)`; `MPEP § 211.01(b)`, `MPEP § 706.07(f)`,
    `MPEP § 706.07(h)`, `MPEP § 713.09`
    (https://www.uspto.gov/web/offices/pac/mpep/s706.html, s211.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The USPTO starts or ends an after-final pilot, or changes
    RCE or appeal fees or forms.
* **Examiner interviews:**
  * State: Interviews normally follow the first Office action
    (`37 CFR 1.133(a)(2)`); requested via AIR, form PTOL-413A, or contacting
    the examiner; Internet communication needs applicant authorization; the
    applicant must file a complete written statement of reasons presented, and
    the interview does not postpone the reply (`37 CFR 1.133(b)`); normally
    one interview after final. Recorded in `post_filing_responses.md`,
    section F.
  * Source: `37 CFR 1.133`; `MPEP § 713`, `MPEP § 713.01`, `MPEP § 713.02`,
    `MPEP § 713.03`, `MPEP § 713.04`, `MPEP § 713.09`, `MPEP § 713.10`
    (https://www.uspto.gov/web/offices/pac/mpep/s713.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The AIR form, PTOL-413A, or the USPTO interview practice
    page changes.
* **IDS after filing: statement content and route after issue fee:**
  * State: The `37 CFR 1.97(e)` statement certifies either first citation by
    a foreign office within 3 months or no knowledge by anyone under the duty
    of disclosure more than 3 months earlier; no `37 CFR 1.136` extensions
    (`37 CFR 1.97(f)`); after issue fee payment an IDS requires an RCE
    (`37 CFR 1.114(c)`) with a petition to withdraw from issue
    (`37 CFR 1.313(c)(2)`). Recorded in `post_filing_responses.md`, section G.
  * Source: `37 CFR 1.97`, `37 CFR 1.114(c)`, `37 CFR 1.313(c)`
    (https://www.ecfr.gov/current/title-37/section-1.97).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: `37 CFR 1.97` or `37 CFR 1.98` is amended.
* **Notice of Allowance, issue fee, maintenance fees, and corrections:**
  * State: Issue fee and any publication fee are due 3 months from the Notice
    of Allowance, not extendable (`35 U.S.C. § 151`, `37 CFR 1.311(a)`,
    `37 CFR 1.316`); post-allowance amendments under `37 CFR 1.312` are not of
    right; applicant may comment on reasons for allowance (`37 CFR 1.104(e)`);
    corrected drawings are due in 3 months, not extendable (`37 CFR 1.85(c)`);
    withdrawal from issue is limited to `37 CFR 1.313(c)`. Maintenance fees
    are payable without surcharge at 3 to 3.5, 7 to 7.5, and 11 to 11.5 years
    after grant and with surcharge until years 4, 8, and 12 (`35 U.S.C.
    § 41(b)`, `37 CFR 1.362(d)-(g)`, delayed petition `37 CFR 1.378`).
    Post-grant corrections (`37 CFR 1.322`, `37 CFR 1.323`, `37 CFR 1.324`,
    `37 CFR 1.175(a)`) at pointer level. Recorded in
    `post_filing_responses.md` section H and `scripts/patent_docket.py`.
  * Source: `35 U.S.C. § 41(b)`, `35 U.S.C. § 151`, `35 U.S.C. § 255` (MPEP
    Appendix L); `37 CFR 1.85(c)`, `37 CFR 1.104(e)`, `37 CFR 1.171`,
    `37 CFR 1.175`, `37 CFR 1.311`, `37 CFR 1.312`, `37 CFR 1.313`,
    `37 CFR 1.314`, `37 CFR 1.316`, `37 CFR 1.322`, `37 CFR 1.323`,
    `37 CFR 1.324`, `37 CFR 1.362`, `37 CFR 1.378`
    (https://www.ecfr.gov/current/title-37/section-1.311); `MPEP § 1302.04`,
    `MPEP § 1302.14`, `MPEP § 1303`, `MPEP § 1306`, `MPEP § 1306.01`
    (https://www.uspto.gov/web/offices/pac/mpep/s1303.html, s1306.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: Form PTOL-85, the USPTO fee schedule, or `37 CFR 1.311`
    through `1.362` changes.
* **Provisional 12-month period, benefit claims, conversion, and
  continuations:**
  * State: A non-provisional or PCT designating the US must be filed within 12
    months of the provisional (`35 U.S.C. § 119(e)(1)`, `35 U.S.C.
    § 119(e)(3)`, `37 CFR 1.78(a)(1)`), with weekend/holiday roll-over
    (`37 CFR 1.7(b)`) and a 2-month unintentional-delay restoration window
    (`37 CFR 1.78(b)`). Benefit or foreign priority claims go in the ADS
    within the later of 4 months from filing or 16 months from the earlier
    filing (`37 CFR 1.78(a)(3)-(4)`, `37 CFR 1.55(b)-(d)`); provisional must
    share an inventor and have its fee paid (`37 CFR 1.78(a)(2)`); conversion
    under `37 CFR 1.53(c)(3)` starts term at the provisional date; each claim
    gets the provisional date only if enabled there (`MPEP § 211.05`);
    continuations/divisionals must be copending (`37 CFR 1.78(d)`,
    `MPEP § 211.01(b)`). Recorded in `post_filing_responses.md` section I and
    `scripts/patent_docket.py`.
  * Source: `35 U.S.C. § 119(a)`, `35 U.S.C. § 119(e)(1)`,
    `35 U.S.C. § 119(e)(3)` (MPEP Appendix L); `37 CFR 1.7(b)`,
    `37 CFR 1.53(c)`, `37 CFR 1.55(b)-(d)`, `37 CFR 1.78(a)-(d)`
    (https://www.ecfr.gov/current/title-37/section-1.78); `MPEP § 201.06`,
    `MPEP § 201.07`, `MPEP § 211.01(b)`, `MPEP § 211.05`
    (https://www.uspto.gov/web/offices/pac/mpep/s211.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: `37 CFR 1.55` or `37 CFR 1.78` is amended, or the
    continuing-application surcharge rule (`37 CFR 1.17(w)`) changes.
* **US grace period end date:**
  * State: A disclosure made 1 year or less before the effective filing date
    by the inventor (or one who obtained it from the inventor) is excepted
    from prior art (`35 U.S.C. § 102(b)(1)`); a 1-year period ending on a
    weekend or DC federal holiday rolls to the next business day
    (`35 U.S.C. § 21(b)`, *Ex parte Olah*). Used in `scripts/patent_docket.py`.
  * Source: `35 U.S.C. § 102(b)(1)` (MPEP Appendix L); `MPEP § 2153.01(a)`,
    `MPEP § 2153.01(b)`
    (https://www.uspto.gov/web/offices/pac/mpep/s2153.html).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: `MPEP § 2153` is revised.
* **18-month publication (US and PCT):**
  * State: A US application publishes promptly after 18 months from the
    earliest benefit date unless a non-publication request was filed
    (`35 U.S.C. § 122(b)(1)(A)`, `37 CFR 1.211(a)`, `37 CFR 1.213`); a PCT
    application publishes promptly after 18 months from priority (`PCT Article
    21(2)(a)`). Used in `scripts/patent_docket.py`.
  * Source: `35 U.S.C. § 122(b)(1)(A)` (MPEP Appendix L); `37 CFR 1.211(a)`,
    `37 CFR 1.213` (https://www.ecfr.gov/current/title-37/section-1.211); PCT
    Article 21(2)(a)
    (https://www.wipo.int/documents/d/pct-system/docs-en-texts-pct.pdf).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: `37 CFR 1.211` or `37 CFR 1.213` is amended.
* **Paris Convention priority period:**
  * State: The priority period is 12 months for patents and utility models
    from the first filing (filing day excluded), rolling over weekends and
    office holidays (Article 4C); priority covers elements specifically
    disclosed by the first filing as a whole even if unclaimed (Article 4H).
  * Source: Paris Convention for the Protection of Industrial Property,
    Article 4 (https://www.wipo.int/wipolex/en/text/288514).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: WIPO Lex replaces the Paris Convention text.
* **PCT computation of time and international-phase time limits:**
  * State: Month and year periods end on the same-numbered day or last day of
    a shorter month (`PCT Rule 80.1`, `PCT Rule 80.2`) and roll over closed
    office days (`PCT Rule 80.5`, `PCT Rule 2.4(b)`). Docket limits in
    `foreign_filing_pct.md` section 4 and `scripts/patent_docket.py`: fees 1
    month (`PCT Rule 14.1(c)`, `PCT Rule 15.3`), priority document 16 months
    (`PCT Rule 17.1`), priority correction later of 16 or 4 months
    (`PCT Rule 26bis.1(a)`), restoration 2 months (`PCT Rule 26bis.3(a)`),
    ISR (`PCT Rule 42.1`), Article 19 amendments (`PCT Rule 46.1`),
    supplementary search before 22 months (`PCT Rule 45bis.1(a)`), demand
    (`PCT Rule 54bis.1(a)`), Chapter II report (`PCT Rule 69.2`), publication
    18 months, and national phase 30 months.
  * Source: PCT Regulations in force `2026-01-01`, `PCT Rule 2.4`,
    `PCT Rule 3.1`, `PCT Rule 4.1`, `PCT Rule 4.5`, `PCT Rule 10.1`,
    `PCT Rule 12.1`, `PCT Rule 14.1`, `PCT Rule 15.3`, `PCT Rule 16.1`,
    `PCT Rule 17.1`, `PCT Rule 18.1`, `PCT Rule 19.1` through `19.4`,
    `PCT Rule 26bis.1`, `PCT Rule 26bis.3`, `PCT Rule 35.1` through `35.3`,
    `PCT Rule 42.1`, `PCT Rule 43bis.1`, `PCT Rule 44bis.1`,
    `PCT Rule 45bis.1`, `PCT Rule 46.1`, `PCT Rule 54bis.1`, `PCT Rule 69.2`,
    `PCT Rule 80.1` through `80.5`, `PCT Rule 90.1`
    (https://www.wipo.int/documents/d/pct-system/docs-en-texts-pct-regs.pdf);
    PCT Articles 9, 10, 11, 19, 21, 22, 39.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: A new edition of the PCT Regulations enters into force
    (normally each 1 January or 1 July).
* **USPTO as PCT Receiving Office and US national stage:**
  * State: RO/US is competent when at least one applicant is a US resident or
    national (`35 U.S.C. § 361`, `37 CFR 1.421`); English on A4 with request,
    description (including best mode), claims, abstract, and drawings; fees
    within 1 month (`37 CFR 1.431(c)`); certified priority copy requested
    within 16 months (`37 CFR 1.451`); 2-month unintentional-delay
    restoration (`37 CFR 1.452`); US national stage requires copy and basic
    national fee by 30 months, not extendable (`37 CFR 1.495`).
  * Source: `35 U.S.C. § 361` (MPEP Appendix L); `37 CFR 1.412`,
    `37 CFR 1.413`, `37 CFR 1.421`, `37 CFR 1.431` through `1.438`,
    `37 CFR 1.451`, `37 CFR 1.452`, `37 CFR 1.455`, `37 CFR 1.495(a)-(h)`
    (https://www.ecfr.gov/current/title-37/part-1/subpart-C).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: `37 CFR` Part 1 Subpart C is amended.
* **WIPO PCT Applicant's Guide, International Phase:**
  * State: Source of the PCT filing steps in `foreign_filing_pct.md` section
    3: PCT effect, competence, request form PCT/RO/101, ISA choice, drafting,
    fees, ISR and written opinion, informal comments (best before 28 months,
    not forwarded after 30), IPRP Chapter I, Article 19 amendments, and
    demand timing. Only the cited paragraphs were read, not the whole guide.
  * Source: WIPO PCT Applicant's Guide, International Phase (valid from
    `2026-04-23`), paragraphs IP 4.001-4.012, 5.001, 5.008-5.016, 5.020,
    5.023, 5.035, 5.041, 5.072, 5.088, 5.094-5.098, 5.112-5.113, 5.169A,
    5.171A, 5.184-5.193, 6.001-6.005, 7.002, 7.023-7.031, 9.004-9.013,
    10.004, 10.010
    (https://pctlegal.wipo.int/eGuide/view-doc.xhtml?doc-code=pctip&doc-lang=en&doc-type=guide).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: The guide shows a later "valid as from" date.
* **WIPO PCT Applicant's Guide office chapters (US and IB):**
  * State: RO/US accepts English only, requires no agent, accepts an ePCT
    `.zip` request through Patent Center, and applies the unintentional
    criterion for priority restoration; RO/IB accepts any language without
    national-security screening. Competent ISAs for RO/US on the check date:
    EP, KR, SG, US uncapped; AU, IL, JP, PH capped. Office chapters are the
    lookup location for per-office facts (`doc-code` = two-letter ST.3 code).
  * Source: WIPO PCT Applicant's Guide, chapter US (valid from `2026-08-20`),
    https://pctlegal.wipo.int/eGuide/view-doc.xhtml?doc-code=US&doc-lang=en;
    chapter IB (valid from `2026-11-01`),
    https://pctlegal.wipo.int/eGuide/view-doc.xhtml?doc-code=IB&doc-lang=en.
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: Yes
  * Re-check when: Before every PCT filing and before national-phase entry.
* **Third-party submissions and supplemental examination:**
  * State: A third-party submission must be filed before the earlier of the
    notice of allowance and the later of 6 months after publication and the
    first rejection of any claim (`37 CFR 1.290(b)`). On a supplemental
    examination request the Office decides within 3 months whether a
    substantial new question of patentability is raised and, if so, orders
    reexamination (`35 U.S.C. § 257(a)-(b)`). Complete copy is in
    `uspto_drafting_requirements.md` section 12.
  * Source: `37 CFR 1.290(a)-(d)`
    (https://www.ecfr.gov/current/title-37/section-1.290); `35 U.S.C. § 257`
    (MPEP Appendix L).
  * Checked: 2026-11-27
  * Check kind: Read in full
  * Volatile: No
  * Re-check when: `37 CFR 1.290` or `37 CFR 1.601` through `1.625` is
    amended.
* **Final rejection, continued examination, appeal, and issue fee: second
  read of the rule text (`37 CFR 1.113`, `37 CFR 1.114`, `37 CFR 1.116`,
  `37 CFR 41.31`, `37 CFR 41.37`, `37 CFR 1.311`, `37 CFR 1.316`):**
  * State: Each statement that `post_filing_responses.md` attaches to these
    sections matches the rule text. After a final action the reply is
    limited to appeal or to amendment under `37 CFR 1.114` or `37 CFR 1.116`,
    and must cancel or appeal each rejected claim (`37 CFR 1.113(a)`, `(c)`).
    Admitting or refusing an after-final amendment does not save the
    application from abandonment (`37 CFR 1.116(c)`); the three kinds of
    amendment are in `37 CFR 1.116(b)(1)-(3)`. An RCE needs a submission and
    the fee, the submission must meet `37 CFR 1.111` when a reply is
    outstanding, and the Office then withdraws finality
    (`37 CFR 1.114(a)`, `(c)`, `(d)`). An applicant any of whose claims has
    been twice rejected may appeal by a notice with the fee within the reply
    period (`37 CFR 41.31(a)(1)`); the brief is due two months from the
    notice or the appeal stands dismissed (`37 CFR 41.37(a)-(b)`); an
    appellant without a registered practitioner need only substantially
    comply with paragraphs `(c)(1)(i)`, `(ii)`, `(iv)`, and `(v)`
    (`37 CFR 41.37(c)(1)`). The issue fee and any publication fee are due
    three months from the notice of allowance, not extendable
    (`37 CFR 1.311(a)`); otherwise the application is abandoned
    (`37 CFR 1.316`).
  * Source: eCFR Title 37, Part 1 and Part 41, version of `2026-11-24`
    (`ecfr.gov/api/versioner/v1/full/2026-11-24/title-37.xml`, `part=1` and
    `part=41`).
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: eCFR shows an amendment to a section named in the topic.
* **PCT Rules on claims, abstract, translations, and international-phase
  limits: second read (`PCT Rule 6.4`, `PCT Rule 8.1`, `PCT Rule 12.3`,
  `PCT Rule 12.4`, `PCT Rule 26bis.1`, `PCT Rule 26bis.3`,
  `PCT Rule 45bis.1`, `PCT Rule 46.1`, `PCT Rule 54bis.1`):**
  * State: Each statement that `foreign_filing_pct.md` attaches to these
    rules matches the text. A multiple dependent claim refers to other
    claims in the alternative only and does not serve as a basis for another
    multiple dependent claim; failure can draw an Article 17(2)(b)
    indication where the Searching Authority's national law is as strict,
    and has no effect in a designated State whose law allows the manner
    used (`PCT Rule 6.4(a)`). The abstract is preferably 50 to 150 words in
    English, states no merits or speculative uses, and puts a parenthesized
    reference sign after each main feature shown in a drawing
    (`PCT Rule 8.1(b)-(d)`). A translation for search is due 1 month from
    receipt and a translation for publication 14 months from priority
    (`PCT Rule 12.3(a)`, `PCT Rule 12.4(a)`). A priority claim is corrected
    or added within 16 months from priority (the earlier-expiring period
    when the date changes) and in any case until 4 months from filing
    (`PCT Rule 26bis.1(a)`); restoration covers a filing within 2 months
    after the priority period (`PCT Rule 26bis.3(a)`). Article 19
    amendments: later of 2 months from ISR transmittal and 16 months from
    priority (`PCT Rule 46.1`). Demand: later of 3 months from ISR
    transmittal and 22 months from priority (`PCT Rule 54bis.1(a)`).
    Supplementary search request: before 22 months from priority
    (`PCT Rule 45bis.1(a)`).
  * Source: Regulations under the PCT as in force from `2026-01-01`,
    https://www.wipo.int/documents/d/pct-system/docs-en-texts-pct-regs.pdf.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: A new edition of the PCT Regulations enters into force
    (normally each 1 January or 1 July).
* **Multiple dependent claims in Korea and China:**
  * State: Both offices bar a multiple dependent claim that depends on
    another multiple dependent claim. Korea: a claim that refers to two or
    more claims refers to them in the alternative, and the claims it refers
    to may not themselves refer to two or more claims, directly or through
    one intermediate claim (Enforcement Decree of the Patent Act, Article
    5(5)-(6)). China: a multiple dependent claim refers to preceding claims
    in the alternative only and shall not serve as the basis for another
    multiple dependent claim (Implementing Regulations of the Patent Law,
    Rule 25, as revised `2023-12-11`, in force `2024-01-20`; the 2001 text
    on WIPO Lex has the same sentence in Rule 23). The Korean and Chinese texts were read in the original
    language; the English wording here is this log's paraphrase, checked
    against the KIPO English translation of the 2017 decree text. Used in
    `foreign_filing_pct.md` section 6.
  * Source: Korea: Enforcement Decree of the Patent Act as in force
    `2025-10-01` (Presidential Decree No. 35809), National Law Information
    Center, https://www.law.go.kr/법령/특허법시행령/제5조; KIPO English
    translation (2017 text),
    https://kipo.go.kr/upload/en/download/ENFORCEMENT_DECREE_OF_THE_PATENT_ACT_2017.pdf.
    China: CNIPA, Implementing Regulations of the Patent Law (2023
    revision),
    https://www.cnipa.gov.cn/art/2023/12/21/art_98_189197.html.
  * Checked: 2026-11-28
  * Check kind: Read by reader agent
  * Volatile: Yes
  * Re-check when: Before national-phase entry in Korea or China, or when
    either regulation is amended.

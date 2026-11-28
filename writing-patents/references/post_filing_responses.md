# Post-filing responses: procedures and templates

Use this file once a US application is on file and a USPTO paper arrives or a
post-filing deadline approaches. It holds procedures and fill-in templates.
Strategy (which argument to try first, how to choose a narrowing amendment,
wording that limits estoppel) is in `allowance_and_prosecution.md`.

Each rule cites its primary text: eCFR Title 37, the Federal Register, or
the MPEP on `uspto.gov`. The law currency log records when and how each one
was last checked. "Convention" marks a practice of this skill, not a rule. Every
output is a technical draft for the applicant to review and sign, not legal
advice. Fee amounts are never quoted: read the current USPTO fee schedule.

Rules common to every procedure:
* **The paper controls:** use the period, start date, and requirements printed
  on the USPTO paper. The periods below are the usual ones, for orientation.
* **Who signs (`37 CFR 1.33(b)`):** the applicant or a patent practitioner. A
  practitioner must sign for a juristic entity (a company as applicant) and
  whenever any party identified as the applicant (including even one
  co-inventor or co-applicant in a mixed-domicile filing) is domiciled outside
  the United States or its territories, regardless of citizenship
  (`37 CFR 1.31`, `37 CFR 1.33(b)`; `91 FR 13510`, effective `2026-07-20`).
  A reply or IDS without that signature is not entered or considered.
  When several inventors are the applicant and no practitioner is appointed,
  each of them signs every paper unless one holds a power of attorney from
  the others (`37 CFR 1.42(a)`, `37 CFR 1.32(c)(1)`); give each signer a
  separate signature line.
* **Signature (`37 CFR 1.4(d)(2)`):** the signer personally inserts their name
  between forward slashes (an S-signature), with the name printed next to it.
* **No new matter:** no amendment may add matter to the disclosure after the
  filing date (`35 U.S.C. § 132(a)`; `37 CFR 1.121(f)`, `1.53(b)`).
* **Caption and signature block** (Convention; reuse in every reply). In
  the Markdown source, write the caption as consecutive lines before the
  first `#` heading and the signature as consecutive lines starting with
  `Respectfully submitted,`; `--amendment` keeps one line per source line
  for both. Fill every `{slot}`: the linter (`GEN-TEMPLATE-SLOT`, BLOCKING)
  and the exporter (`MD-MARKER`, ERROR) reject an unfilled one:
```text
IN THE UNITED STATES PATENT AND TRADEMARK OFFICE
Applicant: {applicant_name}          Application No.: {application_number}
Filing date: {filing_date}           Confirmation No.: {confirmation_number}
Art Unit: {art_unit}                 Examiner: {examiner_name}
Title: {title}

{paper_title}
{body}

Respectfully submitted,
/{signer_name}/
{signer_name}, {signer_capacity}; {date}; {phone}; {email}
```

## Contents

- [A. Triage of a USPTO paper](#a-triage-of-a-uspto-paper)
- [B. Pre-examination notices](#b-pre-examination-notices)
- [C. Restriction or election requirement](#c-restriction-or-election-requirement)
- [D. Reply to a non-final rejection](#d-reply-to-a-non-final-rejection)
- [E. After a final rejection](#e-after-a-final-rejection)
- [F. Examiner interview](#f-examiner-interview)
- [G. Information Disclosure Statement after filing](#g-information-disclosure-statement-after-filing)
- [H. Notice of Allowance](#h-notice-of-allowance)
- [I. From provisional to non-provisional within 12 months](#i-from-provisional-to-non-provisional-within-12-months)

## A. Triage of a USPTO paper

Inputs: the paper as downloaded from Patent Center; the application number.
1. Classify the paper by the title and form number on its first page:
   * **Notice of Incomplete Application:** no filing date is granted until
     the defect is corrected (`MPEP § 506`). Section B.
   * **Notice to File Missing Parts:** usually 2 months; not a statutory
     period, so extendable under `37 CFR 1.136(a)` (`MPEP § 710.02(d)`). No
     reply: abandonment (`37 CFR 1.53(f)(1)`). Section B.
   * **Notice to File Corrected Application Papers:** the period in the
     notice; 2 months, extendable under `1.136(a)`, when drawings are the
     defect (`MPEP § 608.02(a)`). No reply: abandonment (`MPEP § 506`).
     Section B.
   * **Restriction or election requirement with no action on the merits:**
     2-month shortened statutory period (`MPEP § 710.02(b)`). Section C.
   * **Non-final Office action on the merits:** 3-month shortened statutory
     period (`MPEP § 710.02(b)`). Section D.
   * **Final rejection:** 3 months, with a variable end when the first reply
     is filed within 2 months (`MPEP § 706.07(f)`). An Advisory Action
     (PTOL-303) sets no new period (`37 CFR 1.116(c)`). Section E.
   * **Ex parte Quayle action:** 2 months; prosecution on the merits is
     closed and only formal matters remain (`MPEP § 710.02(b)`). Reply with
     the section D skeleton, formal corrections only.
   * **Notice of Non-Compliant Amendment (PTOL-324):** for a non-final
     amendment, 2 months, extendable; the reply is the corrected section
     only (`MPEP § 714`, subsection II.F). A notice that a bona fide reply
     omitted something also sets 2 months (`1.135(c)`; `MPEP § 714.03`).
   * **Notice of Allowance and Fee(s) Due (PTOL-85):** 3 months, not
     extendable (`37 CFR 1.311(a)`). No payment: abandoned (`37 CFR 1.316`).
     Section H.
2. Record the mail or notification date printed on the paper. The period
   runs from that date (`MPEP § 710.01(a)`).
3. Compute the due date: the same day of the month, N months later. An action
   dated November 30 with 3 months is due February 28 or 29 (`MPEP §
   710.01(a)`). When the last day is a Saturday, Sunday, or federal holiday
   in the District of Columbia, the next business day is timely (`37 CFR
   1.7(a)`). A Patent Center filing gets the Eastern Time date of receipt
   (`37 CFR 1.6(a)(4)`).
4. Decide whether the period is extendable. Under `37 CFR 1.136(a)` a
   petition and fee extend a period by up to 5 months, unless the paper says
   extensions are unavailable: **statutory** periods can never extend past the
   6-month statutory maximum (`35 U.S.C. § 133`), whereas non-statutory time
   limits such as a 2-month Notice to File Missing Parts can be extended by up
   to 5 months (7 months total; `MPEP § 710.02(d)`). Paying the extension
   fee with the reply counts as the petition (`1.136(a)(3)`). The extension
   is added to the original calendar due date, not to a weekend-adjusted one
   (`MPEP § 710.01(a)`). `patent_docket.py --office-action-date
   {YYYY-MM-DD} --office-action-kind
   {non-final|final|restriction|missing-parts|allowance}` prints these dates
   with the weekend and holiday roll, and `--grant-date` prints the
   maintenance-fee windows. A reply
   filed more than 3 months after the action, and a request for continued
   examination, can also reduce patent term adjustment (`37 CFR
   1.702-1.705`); weigh that cost before buying an extension.
5. Record the consequence of silence: abandonment (`37 CFR 1.135(a)`).
   Revival needs a petition stating that the entire delay was unintentional,
   the reply itself, and a fee (`37 CFR 1.137(a)-(b)`). Effective `2026-08-13`
   (`91 FR 37826`), unintentional-delay petitions filed more than **1 year**
   (shortened from 2 years) after the missed deadline require a detailed
   explanation of the entire delay and carry the higher petition fee tier.
6. If an error in the paper blocks a reply (a cited reference that does not
   exist, garbled text), tell the Office within 1 month of the mail date and
   ask it to restart the period (`MPEP § 710.06`).

Output: `docket_entry.md`, then the routed procedure.
```markdown
# Docket entry: {application_number}
* Paper: {paper_type} ({form_number}), mail date {mail_date}
* Period set: {period}; statutory: {yes_or_no}
* Due without extension: {due_date}
* Last date with extensions: {last_date_or_not_extendable}
* If no reply: {consequence}
* Procedure: section {section_letter}; internal target date {target_date}
```
Self-check: the dates come from the paper, not from the defaults above; the
user was told both the due date and the last possible date.

## B. Pre-examination notices

Inputs: the notice; the filing receipt; the files as filed. What a self-filer
is usually missing:
* **Fees:** the basic filing, search, or examination fee. Paying one after
  the filing date adds the surcharge of `37 CFR 1.16(f)` (`MPEP § 506`). An
  application whose basic filing fee is never paid is disposed of (`37 CFR
  1.53(f)(6)`).
* **Inventor's oath or declaration:** it can be postponed until allowance
  only when a signed application data sheet gives each inventor's legal name,
  mailing address, and residence (`37 CFR 1.53(f)(3)(i)`). The surcharge is
  still due within the notice period (`MPEP § 601.01(a)`), and the oath must
  be filed no later than the issue fee payment, a date that cannot be
  extended (`37 CFR 1.53(f)(3)(ii)`, `1.136(c)`).
* **Claims:** an application filed without a claim keeps its filing date; the
  notice sets a period to file one (`37 CFR 1.53(f)(1)`). Excess claims fees
  are paid, or the excess claims canceled, within the period (`1.53(f)(4)`).
* **Papers that fail `37 CFR 1.52` or drawings that fail `37 CFR 1.84`:** a
  Notice to File Corrected Application Papers issues. The filing date is not
  affected, the original papers stay in the file as the original disclosure
  (`MPEP § 608.01`), and the application is not released for examination
  until acceptable drawings are filed (`MPEP § 608.02(a)`).
* **Provisional application:** a missing cover sheet or basic filing fee
  draws a notice and the surcharge of `37 CFR 1.16(g)` (`1.53(g)(1)`).

Steps:
1. List each item the notice names; reply to all of them, with fees, at once.
2. For corrected text, regenerate the files with the skill's export scripts
   and change format only. A substitute specification needs a statement that
   it contains no new matter, a marked-up copy showing every change, and a
   clean copy (`37 CFR 1.125(b)-(c)`).
3. For drawings, file complete replacement sheets labeled "Replacement
   Sheet" in the top margin (`37 CFR 1.121(d)`).
4. Compare the corrected files with the files as filed, sentence by
   sentence. Any difference in technical content is new matter: remove it.

Output: `response_to_notice.md`, body for the common caption:
```text
RESPONSE TO NOTICE TO FILE {notice_kind} MAILED {mail_date}

In reply to the Notice, the applicant submits:
1. {submitted_item_1}
2. {submitted_item_2}
3. Payment of {fee_names}, including the surcharge under 37 CFR 1.16(f).
The substitute specification contains no new matter. (Delete this line
unless a substitute specification is filed.)
```
Self-check: every item in the notice has a numbered line; no technical content
changed; the declaration names the same inventors as the data sheet.

## C. Restriction or election requirement

Inputs: the requirement; the claims; the draft's fallback ladder. Rules:
* The applicant must elect one invention, even when disputing the
  requirement; the examiner does not elect for the applicant (`37 CFR
  1.143`; `MPEP § 818`).
* **Election with traverse:** an election plus written reasons that
  distinctly and specifically point out the error. No reasons, or a bare
  allegation of error, is treated as election without traverse (`MPEP §§
  818.01`, `818.01(a)`).
* **Why traverse:** only a timely traverse preserves the right to petition
  for review, and the petition must be filed no later than the notice of
  appeal (`37 CFR 1.144`; `MPEP § 818.01(c)`).
* **Provisional election:** the election made together with a traverse. It
  becomes the election if the requirement is made final (`37 CFR 1.143`).
* **Election of species:** elect one disclosed species and list every claim
  that reads on it, including claims added later. The restriction applies
  only if no generic claim is finally held allowable (`37 CFR 1.146`; `MPEP
  § 809.02(a)`).
* **Risk in arguing that species are obvious variants:** that admission can
  be used in an obviousness rejection of the other species if one is found
  unpatentable (`MPEP § 809.02(a)`, form paragraph 8.01).
* **Non-elected claims:** they are withdrawn, not lost (`37 CFR 1.142(b)`).
  Mark them `(Withdrawn)` in every later claim listing (`MPEP § 714`,
  subsection II.C). A withdrawn claim can be rejoined only if it depends
  from or includes all limitations of an allowable claim, so amend withdrawn
  claims in step with the elected ones (`MPEP § 821.04`).
* **Later divisional:** the non-elected invention can be claimed in a
  divisional application, which must be copending with the parent and add no
  new matter (`37 CFR 1.78(d)`; `MPEP § 201.06`). Timing: section H.

Steps: ask the user which group covers the product; decide on traverse
(Convention: only when the groups share the element that distinguishes the
art); if the requirement comes with a rejection, answer it too (section D).

Output: `response_to_restriction.md`, body for the common caption:
```text
RESPONSE TO RESTRICTION REQUIREMENT MAILED {mail_date}

Election. The applicant elects, {with_or_without} traverse, {group_label},
claims {elected_claims}.
Species (delete if not required). The applicant elects the species of
{species_label}; claims {claims_reading_on_species} read on the elected
species, and claims {generic_claims} are generic.

Traverse. {specific_reasons_or_delete_this_paragraph}

Claims {withdrawn_claims} are withdrawn as directed to a non-elected
{invention_or_species}. The applicant reserves the right to file a
divisional application for the non-elected subject matter.
```
Self-check: an express election is present; the traverse gives specific
reasons or is absent; every claim is listed as elected, generic, or withdrawn.

## D. Reply to a non-final rejection

Inputs: the Office action; every cited reference; the application as filed
with paragraph numbers; the current claims; the user's choice of amendment.
Rules for the whole reply:
* The reply must answer every ground of objection and rejection, point out
  the supposed errors distinctly and specifically, and state the specific
  distinctions that make the claims, including new claims, patentable over
  the applied references. A general allegation of patentability does not
  comply (`37 CFR 1.111(b)`).
* When amending, show how the amendment avoids the references or objections
  (`37 CFR 1.111(c)`) and point out the support in the application as filed
  for every amendment (`MPEP §§ 714.02`, `2163.06`).
* Each section of the amendment begins on a separate sheet (`37 CFR
  1.121(h)`). Recommended order: cover sheet, amendments to the specification,
  to the claims, to the drawings, remarks, drawing sheets (`MPEP § 714`, II.A).

Amendments to the claims (`37 CFR 1.121(c)`):
* Give a complete listing of all claims ever presented, in ascending
  numerical order. The listing replaces all earlier versions.
* After each claim number put one status identifier in parentheses:
  `(Original)`, `(Currently amended)`, `(Canceled)`, `(Withdrawn)`,
  `(Previously presented)`, `(New)`, or `(Not entered)`.
* `(Currently amended)` claims carry markings against the immediately prior
  version: added text underlined, deleted text struck through. Deletion of
  five or fewer consecutive characters may use double square brackets, and
  must use them where strike-through is hard to see, such as a single digit.
* All other pending claims appear as clean text. `(New)` claims are clean
  text with no underlining. `(Canceled)` and `(Not entered)` claims show the
  number and status only, never text.
* Never renumber. A new claim takes the number after the highest ever
  presented (`37 CFR 1.126`). A canceled claim returns only as a new claim
  with a new number (`1.121(c)(5)`).
* A claim added above the number already paid for needs the excess claims
  fee before it is considered (`MPEP § 714.10`).
* Convention for Markdown drafts: write `<u>added</u>`, `~~deleted~~`, and
  `[[x]]`. Double brackets mark a deletion of five or fewer characters;
  a longer deletion uses `~~strikethrough~~` (`RESP-BRACKET-LEN`, CHECK).
  Only the seven status identifiers of `37 CFR 1.121(c)` are accepted
  (`RESP-STATUS-INVALID`, CHECK). Do not use `<ins>`, `<del>`, or `<s>`:
  the exporter does not convert them (`RESP-MARK-TAG`, CHECK). The filed document must show real underline and strike-through;
  check them in the Patent Center preview.

Amendments to the specification (`37 CFR 1.121(b)`) and drawings (`(d)`):
* Identify the paragraph by number, then give the full replacement paragraph
  with the same markings. Added paragraphs are clean text. A deleted
  paragraph is identified, not reproduced. A replacement keeps its number;
  extra paragraphs take decimals such as [0071.1] (`MPEP § 714`, II.B).
* When the Office requires it, amend the description so that it corresponds
  with the amended claims (`37 CFR 1.121(e)`).
* For drawings, file a whole replacement sheet labeled "Replacement Sheet",
  or "New Sheet" for an added figure, and explain every change in the
  remarks. Drawing objections are not held in abeyance (`37 CFR 1.85(a)`).

Remarks, one block per ground, in the order of the Office action. Argument
order within a block follows `allowance_and_prosecution.md`:
* **Status paragraph:** which claims are pending, amended, canceled, new;
  the as-filed paragraph and figure supporting each amendment.
* **`35 U.S.C. § 101`:** name the claim elements that produce the technical
  improvement and the paragraphs that describe it; if amended, say which
  added element supplies it. Sources are listed in the strategy file.
* **`§ 102`:** anticipation needs every claim element in one reference
  (`MPEP § 2131`). Quote the element, cite the passage the examiner relied
  on, and state what that passage shows instead.
* **`§ 103`:** Convention: first the element missing from every cited
  reference, then why the proposed combination would not have been made,
  then evidence. Evidence enters by declaration (`37 CFR 1.132`).
* **`§ 112(a)`:** cite the paragraphs that describe and enable the claimed
  subject matter. If none exist, narrow the claim to what is described.
* **`§ 112(b)`:** amend so that each term has antecedent basis and clear
  support in the description (`37 CFR 1.75(d)(1)`), or cite its definition.
* **Double patenting (nonstatutory):** file a terminal disclaimer with its
  fee (`37 CFR 1.321(c)`; `MPEP § 804.02`, `MPEP § 1490`), or amend, or argue
  that the claims are patentably distinct.
* **Applicant's own disclosure cited as art:** a declaration can disqualify
  a disclosure made one year or less before the effective filing date that
  came from the inventor (`37 CFR 1.130(a)-(c)`).
* **Objections:** comply with each or traverse it. A request to hold
  objections as to form in abeyance until allowable subject matter is found
  is permitted, except for drawings (`37 CFR 1.111(b)`, `1.85(a)`).
* **Dependent claim objected to but allowable:** rewrite it in independent
  form with all limitations of the base and intervening claims (`MPEP §
  707.07(j)`, form paragraph 7.43).

Worked example (toy invention; output file `{slug}_reply.md`; each `#` section
begins on a separate sheet in the exported DOCX):
```markdown
IN THE UNITED STATES PATENT AND TRADEMARK OFFICE
Applicant: Maria K. Oyelaran          Application No.: 19/204,618
Filing date: 2026-02-11              Confirmation No.: 4821
Art Unit: 3781                       Examiner: J. Example
Title: MUG WITH EMBEDDED TEMPERATURE INDICATOR

AMENDMENT AND RESPONSE TO OFFICE ACTION MAILED 2026-09-14

<!-- PAGE BREAK -->
# Amendments to the Claims

This listing of claims replaces all prior versions and listings.
1. (Currently amended) A mug comprising:
   a vessel having a side wall; and
   a temperature indicator ~~attached to~~ <u>embedded in</u> the side
   wall<u>, wherein the temperature indicator changes color when the side wall
   exceeds a threshold temperature</u>.
2. (Canceled)
3. (Original) The mug of claim 1, wherein the vessel is ceramic.
4. (Currently amended) The mug of claim [[2]]<u>1</u>, wherein the
   threshold temperature is between 50 and 60 degrees Celsius.
5. (New) The mug of claim 1, wherein the temperature indicator is a band
   that encircles the vessel.

<!-- PAGE BREAK -->
# Remarks

Claims 1 and 3-5 are pending. Claims 1 and 4 are amended, claim 2 is
canceled, and claim 5 is new. No new matter is added. Support: claim 1,
paragraphs [0021] and [0024] and FIG. 2; claim 4, paragraph [0025];
claim 5, paragraph [0027].

Rejection of claims 1-4 under 35 U.S.C. 102 over Smith. Amended claim 1
recites a temperature indicator embedded in the side wall that changes
color at a threshold temperature. Smith shows a thermometer clipped to the
rim (Smith, paragraph [0010], FIG. 1). Smith does not disclose an indicator
embedded in a side wall. Smith therefore does not disclose every element
of claim 1. Claims 3-5 depend from claim 1 and are patentable for at least
the same reason. Reconsideration and allowance are requested.

Respectfully submitted,
/Maria K. Oyelaran/
Maria K. Oyelaran, inventor and applicant; 2026-11-20; 555-0100; inventor@example.com
```
Self-check:
* Every claim number ever presented appears once, in order, with a status.
* Markings appear only in `(Currently amended)` claims and are relative to
  the last entered version, not to the original.
* Each added word traces to a cited as-filed paragraph or figure.
* Each rejection and objection in the action has its own remarks block.
* No remark calls a feature "essential" or describes the invention more
  narrowly than the claim does.
* `patent_lint.py --mode claims` on the reply reports no
  `RESP-STATUS-MISSING` or `RESP-STATUS-MARKUP` finding.
* `export_uspto_docx.py --amendment` rendered the reply, and the rendered
  file shows the underline and strike-through; recheck in Patent Center.

## E. After a final rejection

Inputs: the final action; any Advisory Action; the docket entry. The clock
rules (2-month first reply, 6-month cap) are in `allowance_and_prosecution.md`
and are not repeated here. Options, each to be completed before the period
ends (`37 CFR 1.113(a)`, `(c)`):
* **Reply under `37 CFR 1.116`:** an amendment may cancel claims or meet a
  stated requirement of form (`1.116(b)(1)`) and may be admitted to put
  claims in better form for appeal (`(b)(2)`); a merits amendment needs good
  and sufficient reasons why it is necessary and was not presented earlier
  (`(b)(3)`). It does not stop the clock (`1.116(c)`).
* **Request for continued examination (`37 CFR 1.114`):** form PTO/SB/30, a
  submission that meets the reply requirements of `1.111`, and the fee. The
  Office withdraws finality and enters the submission (`1.114(d)`). It cannot
  switch to a different invention (`MPEP § 706.07(h)`).
* **Notice of appeal (`37 CFR 41.31`):** open once a claim has been twice
  rejected; filed with its fee within the reply period. The appeal brief is
  due 2 months after the notice, or the appeal is dismissed (`37 CFR
  41.37(a)-(b)`). An unrepresented appellant's brief need only substantially
  comply with the content rules (`41.37(c)(1)`).
* **Continuing application:** filed while the parent is still pending, that
  is, before patenting, abandonment, or termination of proceedings (`MPEP §
  211.01(b)`), with the benefit reference in its data sheet (`37 CFR
  1.78(d)(2)`).

Decision list (Convention); write the choice and dates to
`after_final_plan.md`:
1. Allowable claims are indicated and their scope is acceptable: reply under
   `1.116` within 2 months, canceling or rewriting the rest (`1.113(c)`).
2. A merits amendment or new evidence is needed: RCE.
3. The claims are in the wanted form and the examiner's reading is wrong:
   notice of appeal; consider a registered practitioner for the brief.
4. Allowed claims should issue now and the rest be pursued later: cancel the
   rest and file a continuation before the parent issues.
5. No decision by month 5: file an RCE or a notice of appeal before month 6.
   A refused after-final amendment saves nothing (`37 CFR 1.135(b)`).

## F. Examiner interview

* **When:** after the first Office action, or earlier if the examiner finds it
  useful (`37 CFR 1.133(a)(2)`); normally once after final (`MPEP § 713.09`).
* **Request:** the Automated Interview Request (AIR) form on `uspto.gov`,
  form PTOL-413A, or a call or letter to the examiner, naming participants,
  proposed date, mode (telephone, video, in person), and issues. Video or
  email needs the applicant's authorization for Internet communication,
  best given in writing on a separate paper (`MPEP § 713.01`).
* **Agenda:** send a proposed amendment or argument in writing beforehand;
  an interview usually lasts 30 minutes (`MPEP § 713.01`, subsection IV).
* **Limits:** the examiner may offer suggestions to a pro se applicant, but
  the Office does not act as legal counselor (`MPEP §§ 713.01`, `713.02`).
* **Afterward:** the applicant must file a complete written statement of the
  reasons presented, in the reply or within the set period when no reply is
  outstanding, whether or not agreement was reached. The interview does not
  replace or postpone the reply (`37 CFR 1.133(b)`; `MPEP § 713.04`).

Outputs: `interview_agenda.md`, then `interview_summary.md` for the remarks.
```text
INTERVIEW AGENDA, Application No. {application_number}
Participants: {participant_names}; mode: {mode}; dates: {proposed_dates}
1. Proposed amendment to claim {claim_number}, in order of preference:
   {exact_added_wording_of_each_alternative}
2. Element not shown in {reference}: {element}, against {cited_passage}
3. Support as filed: paragraphs {paragraph_numbers}
4. One question to resolve: {specific_question}

STATEMENT OF SUBSTANCE OF INTERVIEW (37 CFR 1.133(b)), held {date}
Claims discussed: {claims}. Prior art discussed: {references}.
Amendments discussed: {proposed_amendments}. Arguments: {principal_thrust}.
Result: {agreement_or_no_agreement_and_next_step}.
```
Self-check: the summary lists claims, art, amendments, arguments, and result
(`MPEP § 713.04`, I) and attributes to the examiner only what was said.

## G. Information Disclosure Statement after filing

Content, copies, and the size-fee assertion are in
`filing_package_and_checklists.md`. What each stage adds (`37 CFR 1.97`):
1. Within 3 months of filing, or before the first action on the merits, or
   before the first action after an RCE: the IDS alone (`1.97(b)`).
2. Later, but before a final action or notice of allowance: add the
   statement of `1.97(e)` or the fee of `1.17(p)` (`1.97(c)`).
3. After that, on or before issue fee payment: both (`1.97(d)`).
4. After issue fee payment: no route under `1.97`. An RCE can carry an IDS
   as its submission (`1.114(c)`) but then needs a granted petition to
   withdraw from issue (`37 CFR 1.313(c)(2)`).

The `1.97(e)` statement says either that each item was first cited by a
foreign office in a counterpart application not more than 3 months before
the IDS, or that no item was so cited and none was known to anyone under the
duty of disclosure more than 3 months before. So docket 3 months from each
foreign search report and from each newly found reference. No extensions
apply (`1.97(f)`); a non-compliant IDS is not considered (`1.97(i)`).

## H. Notice of Allowance

Work through this list before paying; record it in `allowance_checklist.md`:
1. **Deadline:** the issue fee and any publication fee are due 3 months from
   the mailing date, not extendable (`37 CFR 1.311(a)`). Return Part B of
   form PTOL-85 with the payment (`MPEP § 1303`). Convention: re-verify
   entity status first.
2. **Examiner's amendment:** compare every change with the claims as last
   filed. If a change is unacceptable, file an amendment under `37 CFR
   1.312` no later than the issue fee payment; entry is not a matter of
   right (`1.312`; `MPEP § 1302.04`).
3. **Reasons for allowance:** the applicant may file a statement commenting
   on them within the time the examiner sets (`37 CFR 1.104(e)`).
4. **Oath or declaration:** if a Notice Requiring Inventor's Oath or
   Declaration is attached, file it by the issue fee payment or the
   application is abandoned (`37 CFR 1.53(f)(3)(ii)`; `MPEP § 1303`).
5. **Drawings:** corrected drawings required in the Notice of Allowability
   are due in 3 months, not extendable (`37 CFR 1.85(c)`).
6. **Uncited art:** file it under stage 3 of section G before paying.
7. **Continuation or divisional:** it must be filed before the parent
   issues, and the MPEP advises filing before the issue fee is paid (`MPEP §
   211.01(b)`). Its data sheet names the parent and the relationship
   (`37 CFR 1.78(d)(2)`), within the later of 4 months from its own filing
   or 16 months from the parent's (`1.78(d)(3)(ii)`). What to weigh is under
   "At allowance" in `allowance_and_prosecution.md`.
8. **After payment:** the applicant can withdraw from issue only for an
   unpatentable claim, an RCE, or express abandonment in favor of a
   continuing application (`37 CFR 1.313(c)`).

After grant, at pointer level:
* **Maintenance fees:** payable from 3 to 3.5, 7 to 7.5, and 11 to 11.5 years
  after grant, then with a surcharge until the 4th, 8th, and 12th
  anniversaries, when an unpaid patent expires (`37 CFR 1.362(d)-(g)`). Later
  payment needs a petition for unintentional delay (`37 CFR 1.378`); effective
  `2026-08-13` (`91 FR 37826`), petitions filed more than **1 year** (shortened
  from 2 years) after expiration require a detailed explanation of the entire
  delay and carry the higher petition fee tier.
* **Corrections:** certificate of correction for an Office mistake (`37 CFR
  1.322`) or an applicant's mistake under `35 U.S.C. § 255` (`1.323`);
  inventorship (`1.324`); reissue for an error that leaves the patent wholly
  or partly inoperative or invalid (`37 CFR 1.175(a)`). Supplemental
  examination is in `uspto_drafting_requirements.md`.

## I. From provisional to non-provisional within 12 months

Rules:
* File the non-provisional not later than 12 months after the provisional
  filing date (`37 CFR 1.78(a)(1)(i)`); a weekend or holiday end moves to
  the next business day (`37 CFR 1.7(b)`).
* The benefit claim goes in the application data sheet, by provisional
  application number (`1.78(a)(3)`), within the later of 4 months from the
  non-provisional filing date or 16 months from the provisional's; later, it
  is waived unless a petition for unintentional delay is granted
  (`1.78(a)(4)`, `(c)`; same for delayed foreign priority under `37 CFR
  1.55(e)`). Effective `2026-08-13` (`91 FR 37826`), unintentional-delay
  petitions filed more than **1 year** (shortened from 2 years) after the
  missed deadline require a detailed explanation of the entire delay and carry
  the higher petition fee tier.
* The provisional must name at least one inventor named in the later
  application, and its basic filing fee must have been paid (`1.78(a)(2)`).
* Do not use conversion under `37 CFR 1.53(c)(3)`: patent term would run
  from the provisional date, and the rule itself advises a benefit claim.
* A claim gets the provisional date only if the provisional's description
  and drawings support and enable it (`MPEP § 211.05`).
* Missed date: benefit can be restored by petition if the filing is within 2
  months after the 12-month date and the delay was unintentional (`1.78(b)`).

Steps:
1. Docket the 12-month date; Convention: finish the draft by month 10.
2. For each claim element, find the provisional passage that supports it, or
   record that none exists, and write `provisional_support_chart.md`:
   `* Claim {claim_number}, "{element}": {provisional_passage_or_none}`
3. A claim with any unsupported element takes the non-provisional filing
   date. List every publication, sale, or public use since the provisional
   date and tell the user which claims are exposed to it.
4. Text added beyond the provisional is allowed in the new application but
   never gains the earlier date; do not describe it as present earlier.
5. The same 12-month date governs foreign priority: `foreign_filing_pct.md`.

Self-check: every independent claim element has a chart line; the data sheet
carries the provisional number; the filing date is on or before the docket.

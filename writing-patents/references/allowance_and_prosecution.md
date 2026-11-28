# Drafting for allowance and prosecution after filing

An application is allowed when its claims, after amendment, distinguish the
prior art the examiner finds and satisfy `35 U.S.C. §§ 101` and `112`. Two
things decide that outcome: what the application holds on its filing date, and
how the applicant responds to the first office action. Each practice below
names its basis and how it was checked; see the law currency log in the skill
for dates. This file holds strategy. Procedures, deadlines, and reply templates
for USPTO papers are in `post_filing_responses.md`.

Source key: WM = WIPO Patent Drafting Manual, 2nd edition; printed page
numbers. A practice whose only basis is WM is a drafting convention, not a
USPTO rule, and its US details were not checked against the MPEP.

## Contents

- [1. Practices at drafting time that affect allowance](#1-practices-at-drafting-time-that-affect-allowance)
- [2. Responding to an office action](#2-responding-to-an-office-action)
- [3. Drafting choices that keep foreign filing possible](#3-drafting-choices-that-keep-foreign-filing-possible)
- [4. After publication and after grant](#4-after-publication-and-after-grant)

## 1. Practices at drafting time that affect allowance

Apply each practice below during Stage 2A or 2B and confirm it in the examiner
self-audit. The basis and check status sub-item says how each practice was
checked: by web search summary, by a USPTO document read in full, or not
verified. Items that cite WM come from a full reading of the manual.

* **Write a fallback ladder into the description: broad term, narrower class,
  specific implementation, and nested numeric ranges for each claim element:**
  * Why it affects allowance: No new matter can be added after filing, so every
    amendment must come from the text as filed.
  * Basis and check status: `35 U.S.C. § 132(a)`. See the law currency log.
* **Write the technical effect of each fallback feature next to the feature:**
  * Why it affects allowance: After a claim is narrowed against an obviousness
    or inventive-step objection, the problem can be restated around an effect
    the cited art lacks, but only if a skilled person can deduce that effect
    from the application as filed.
  * Basis and check status: Convention drawn from WM pp. 138-139. General.
* **State the technical improvement with concrete detail and name the claim
  element that produces it:**
  * Why it affects allowance: Examiners check that the specification makes the
    technological improvement apparent to a skilled person and that the claim
    recites the steps or components achieving it. A conclusory bare assertion
    of improvement in the specification does not suffice (`MPEP §
    2106.04(d)(1)`).
  * Basis and check status: *Ex parte Desjardins* (`Appeal No. 2024-000567`,
    precedential `2025-11-04`); USPTO MPEP Advance Notice (`2025-12-05`,
    updating `MPEP §§ 2106.04(d), 2106.04(d)(1), 2106.05(a), 2106.05(f)`).
    Read in full.
* **Do not call a part that carries the improvement "conventional", "generic",
  "standard", or "well-known":**
  * Why it affects allowance: An examiner can cite the applicant's own
    statement as evidence that an element is routine at Step 2B.
  * Basis and check status: USPTO *Berkheimer* memorandum, 2018-04-19,
    section III.A.1. Read 2026-11-28. The memorandum's own terms are
    "well-understood", "routine", "conventional" (or an equivalent term),
    and "commercially available"; avoid those as well.
* **Do not call a feature "essential" or "indispensable", unless it is in
  every independent claim and the invention does not work without it:**
  * Why it affects allowance: At the EPO and in China, a feature that the text
    as filed consistently presents as essential cannot later be deleted from
    an independent claim; the deletion counts as added matter.
  * Basis and check status: Convention. WM p. 139. EPO and China only.
* **Name at filing the alternatives to each claim element:**
  * Why it affects allowance: A later negative limitation ("excluding X")
    needs basis in the text as filed in some jurisdictions. A genus described
    without any species does not support excluding one species.
  * Basis and check status: Convention drawn from WM pp. 97 and 139.
    Jurisdictions differ, and WM does not say which follow which rule.
* **Give several working examples across the range of any claim defined by
  function:**
  * Why it affects allowance: A claim to a whole class needs enablement across
    that class.
  * Basis and check status: *Amgen v. Sanofi* (2023); `§ 112(a)`. Opinion read
    2026-11-28. The opinion requires enablement of the full scope; "several
    examples" is this skill's convention.
* **Make each dependent claim add a limitation that could distinguish prior art
  by itself:**
  * Why it affects allowance: When only the base claim is rejected, the
    examiner states that the dependent claim would be allowable if rewritten in
    independent form.
  * Basis and check status: MPEP § 707.07(j). See the law currency log.
* **Keep all independent claims within one inventive concept:**
  * Why it affects allowance: Claims to independent or distinct inventions
    can draw a restriction requirement when examining them together would be
    a serious burden; the result is an election and a divisional with new
    fees.
  * Basis and check status: `35 U.S.C. § 121`; MPEP § 803 (the two criteria)
    and MPEP § 806.05 (distinctness of related inventions). Read 2026-11-28.
* **Write the title, abstract, and Claim 1 in terms of the system mechanism,
  not the business purpose:**
  * Why it affects allowance: Claims are routed by classification; analytics
    vendors report lower allowance rates in business-method work groups.
  * Basis and check status: Vendor analytics. Not verified against USPTO data.
* **Draft a provisional with the same depth as a non-provisional:**
  * Why it affects allowance: A later claim gets the provisional date only if
    the provisional text supports it.
  * Basis and check status: `35 U.S.C. § 119(e)`, `§ 112(a)`. USPTO
    presentation citing *New Railhead v. Vermeer* (Fed. Cir. 2002). Read in
    full.
* **Include some claims that are likely to be allowable without amendment:**
  * Why it affects allowance: A claim that issues in substantially the form it
    was published in supports provisional rights from the publication date.
  * Basis and check status: USPTO Path to a Patent, Part IV, citing
    `35 U.S.C. § 154(d)`. Read in full.
* **Claim each invention the description discloses:**
  * Why it affects allowance: Subject matter that is disclosed but not claimed
    may be treated as dedicated to the public, unless it is claimed in a
    continuing application filed while the family is pending.
  * Basis and check status: USPTO Cooper Union presentation. Read in full.
* **Claim the novel component apart from the product that uses it:**
  * Why it matters: A claim limited to one product does not reach the same
    component when it is used in a different or unrelated product.
  * Basis and check status: Convention. WM pp. 145-146 and 148. General.
* **Define special claim terms in the description:**
  * Why it affects allowance: The applicant's definition controls how the
    examiner reads the claim, which avoids indefiniteness rejections.
  * Basis and check status: USPTO Cooper Union presentation. Read in full.
* **Describe secondary inventions fully, even if they are not claimed first:**
  * Why it affects allowance: Divisional and continuation claims need support
    in the original text. Continuing applications filed more than 6 or 9 years
    after the earliest non-provisional benefit date (`35 U.S.C. §§ 120, 121,
    365(c), 386(c)`; provisional and foreign priority dates do not count) pay
    a surcharge.
  * Basis and check status: `37 CFR 1.17(w)`. See the law currency log.
* **In a US filing, incorporate related patent documents by reference, but
  sparingly and never as the only support for a claim:**
  * Why it affects allowance: In the US, material incorporated by reference
    can count as original disclosure and so as basis for an amendment. The
    European test is stricter, so put the support for every claim element
    into the description itself.
  * Basis and check status: WM pp. 119 and 139. US rule text not checked.

Claim formats used outside the US (multiple dependent claims, two-part form,
reference signs, EPO claim fees) are in `foreign_filing_pct.md`.

## 2. Responding to an office action

### Deadline

Reply periods, extensions, the consequence of silence, and the required form
of the reply are in `post_filing_responses.md`, sections A and D. Use the
dates printed in the action.

### Cover every point, then rebut before narrowing

When a rebuttal ground holds for the rejected claim, file remarks without
an amendment: the worked reply in `post_filing_responses.md` amends only
because its example assumes that no ground held.

An action can address anything from the title to the length of the abstract.
Answer every objection and rejection point by point. A response that leaves
a point unanswered is likely to be treated as nonresponsive (WM pp. 136-137).

Try the grounds below in order and amend only when none holds (WM p. 136):

* **Art rejection (`§ 102` or `§ 103`):**
  1. The examiner misread the reference: the passage does not show the element.
  2. The examiner misread the claims or the invention.
  3. The cited references cannot properly be combined to show obviousness.
  4. Amend.
* **Enablement rejection (`§ 112(a)`):**
  1. Show where the description discloses the matter.
  2. Show that the missing matter was well known in the art, so that its
     disclosure was not needed for enablement.
  3. Amend so that the claim no longer recites it.
* **Evidence:** additional documents can support any ground. Against
  obviousness, ask whether others tried and failed, whether the problem is
  long-standing, and whether a reference excludes an element the claim uses.
  Such evidence does not rescue a clearly obvious claim (WM p. 24).

### First move for each rejection type

* **`§ 102` or `§ 103` over cited art:** Map each cited passage to a claim
  element. Go through the rebuttal grounds above. If none holds, find the
  element the art does not show and amend Claim 1 with the next rung of the
  fallback ladder, or roll an allowable dependent claim into it.
* **`§ 101` abstract idea:** Point to the technological improvement in the
  specification and the claim elements that achieve it. Cite the `2025-08-04`
  USPTO `§ 101` memorandum (AI steps not practically performable mentally are
  not mental processes; `§ 101` rejections issue only when ineligibility is
  more likely than not, `> 50%`), *Ex parte Desjardins* (`Appeal No.
  2024-000567`, precedential `2025-11-04`), and `MPEP §§ 2106.04(d)` and
  `2106.05(a)` (`2025-12-05` update). Where evidentiary facts as of filing
  help (such as why a human cannot perform the step mentally or how a skilled
  person recognizes the improvement), consider a standalone `37 CFR 1.132`
  Subject Matter Eligibility Declaration under the `2026-04-30` USPTO
  memorandum (*Best Practices for Submission of Rule 132 Subject Matter
  Eligibility Declarations (SMEDs)*, superseding the `2025-12-04` practitioner
  memo) and the `2026-09-29` flowchart addendum (reinforcing the `> 50%`
  preponderance standard where a tie goes to the applicant). If the claim
  lacks the improving element, amend to add it.
* **`§ 112(b)` indefiniteness:** Fix the antecedent basis or define the term
  from the description.
* **`§ 112(a)` written description or enablement:** Cite the supporting
  paragraphs; for enablement, use the grounds above. If no support exists,
  narrow the claim to what the text describes; the text cannot be extended.
* **Restriction requirement:** Elect one group. Traverse only when the groups
  share the same distinguishing element. Plan a divisional for the rest.
  Election rules and the reply template: `post_filing_responses.md`,
  section C.
* **Dependent claim "objected to" but allowable:** Rewrite it in independent
  form with every limitation of its base and intervening claims.

Every amendment must be supported by the application as filed
(`35 U.S.C. § 132(a)`).

### Choosing a narrowing amendment

* A claim is narrowed by adding an element, by limiting a recited element, or
  by defining how recited elements interoperate. The last two often overcome
  the art without a new limitation. A relationship between parts that the
  text as filed does not disclose cannot be added (WM pp. 105-106).
* Test each candidate for easy design-arounds. A claim that competitors can
  easily design around is of little use even when allowed (WM p. 137).
* When several elements could be added, let the inventor choose among them.
  The inventor knows which element the product needs and may see further
  distinctions over the cited art (WM p. 137).
* Do not accept a narrower claim only to get a faster allowance without the
  applicant's explicit decision. The office does not object that a claim is
  too narrow or say that a broader one was possible (WM p. 156).
* Before adding a negative limitation, find its basis in the text as filed
  (WM p. 139).
* Rely on inherent disclosure only when the matter is necessarily present in
  the filing as a whole; a possibility or probability is not enough. WM p. 138
  example: "resilient supports" does not support adding "helical springs".
* After a substantial amendment, re-check unity of invention, support in the
  description as filed, and consistency with the description (WM p. 139). If
  the claims now contradict the description, amend the description to match.

### Wording of arguments

Arguments and amendments stay in the file history. Where prosecution history
estoppel applies, a narrow statement stops the patentee from arguing
equivalents later (WM pp. 109, 147-148; jurisdictions not named).

* Keep each argument concise: say what overcomes the rejection and stop.
* Do not characterize the invention narrowly, for example by saying that
  "only" one kind of part is used.
* Do not mischaracterize a cited reference. Arguing that it is ambiguous, or
  that the examiner read it with hindsight, is acceptable when the drafter
  believes it (WM pp. 155-156).
* Written interview summaries enter the file history too (WM p. 140).
* Corporate track: counsel writes the response. This skill does not
  characterize third-party patents there.

### Examiner interview

Ask for an interview after the first action and before filing the response.
Analytics vendors report higher allowance rates after interviews; that figure
is not verified against USPTO data. How to request one, the agenda template,
and the statement to file afterward are in `post_filing_responses.md`,
section F.

Conventions from WM p. 140:

* Prepare several alternative amendments, not one.
* Use the interview to learn how the examiner reads the cited art: whether
  to correct a misreading, and which amendments would work.
* Where the office allows it, the inventor can attend after preparation; WM
  says "some countries" do. The MPEP provides for interviews with an applicant
  who prosecutes the application without a practitioner (`MPEP § 713.01`).

### After a final rejection

The options after a final rejection (reply under `37 CFR 1.116`, request for
continued examination, notice of appeal, continuing application) and a
decision list are in `post_filing_responses.md`, section E. The clock rules
stay here.

The After Final Consideration Pilot 2.0 ended on 2024-12-14. Primary US rules
(`35 U.S.C. § 133`; `37 CFR 1.113, 1.114, 1.116, 1.135, 1.136`; `MPEP §§
706.07(f), 714.12, 714.13`, read in full on `2026-11-27`):

* **Filing an after-final reply does not stop the clock:** Neither filing,
  admitting, nor refusing an after-final amendment under `37 CFR 1.116` stays
  the statutory period (`37 CFR 1.113(a), 1.116(c), 1.135(b)`). Before the
  shortened statutory period (plus paid `1.136(a)` extensions, strictly capped
  at `6` months) expires, abandonment is avoided only by: (1) an entered reply
  placing the case in condition for allowance (including canceling all
  rejected claims when allowable claims remain, `1.113(c)`), (2) examiner
  withdrawal of finality, (3) a Notice of Appeal (`37 CFR 41.31`), or (4) an
  RCE with a `§ 1.111` submission and fee (`37 CFR 1.114`).
* **Target filing within 2 months of final (`MPEP § 706.07(f)`):** If a
  complete first reply is filed within **2 months** of the final rejection's
  mailing date, the shortened statutory period expires at `3` months or on the
  mailing date of the Advisory Action (`PTOL-303`), whichever is later (still
  capped at `6` months), and any `1.136(a)` extension fees run from the
  Advisory Action date rather than the `3`-month mark.
* **Narrow entry gate (`37 CFR 1.116(b),(e)`):** Entry after final is not a
  matter of right. Amendments canceling claims, meeting formal requirements, or
  adopting examiner suggestions are entered; amendments touching the merits or
  new affidavits/evidence require a showing of **good and sufficient reasons
  why they are necessary and were not earlier presented** (`1.116(b)(3),(e)`),
  and are refused if they raise new issues or require further search (`MPEP §
  714.13`). Timely `35 U.S.C. § 102(b)(2)(C)` common-ownership submissions are
  entitled to consideration (`MPEP § 714.12`), and ordinarily at most one
  after-final interview is granted. Put substantive claim amendments into the
  non-final response.

### At allowance

Conventions from WM pp. 141 and 143. The applicant makes each choice.

* When some claims are allowed and others rejected, cancel the rejected ones
  so that a patent issues on the rest. Pursue the rejected claims in a
  continuation (US) or a divisional (many jurisdictions).
* Decide whether to keep a continuation pending. It keeps the parent's filing
  date and can take new claims within the support of the text as filed. The
  filing window, the issue fee deadline, the allowance checklist, and the
  maintenance fee dates are in `post_filing_responses.md`, section H.
* During pendency, watch competing products. Continuation claims can be
  tailored to a product feature that appears later, but only within the text
  as filed. This skill does not assess infringement: take that question to a
  registered practitioner, or to counsel in the corporate track.

## 3. Drafting choices that keep foreign filing possible

These points apply when the applicant may later file abroad. The EPO
added-matter test was read on epo.org on 2026-11-28; the other EPO points
without a WM cite were checked by web search against secondary sources and
epo.org. Grace periods, the applicant's own earlier applications, claim
formats and claim fees, the foreign filing license, and procedure after
filing abroad are in `foreign_filing_pct.md` and are not repeated here.

* **Added matter:** an amendment must be directly and unambiguously derivable
  from the application as filed (the test the EPO applies under Article
  123(2) EPC; EPO Guidelines H-IV, 2.1). Lifting one feature out of an
  embodiment is refused unless the text shows that the feature is separable
  (Guidelines H-V, 3.2.1). Write the allowed feature combinations into the description.
* **Deleting a feature from an independent claim:** the EPO and China treat
  the deletion as added matter when the text as filed presents the feature
  as essential. Many other jurisdictions allow the deletion if no new matter
  results; Japan only if no new technical significance is added (WM p. 139).
* **Inventive step:** the EPO asks which technical problem the distinguishing
  features solve. Business rules and bare mathematics do not count toward
  inventive step, so tie each distinguishing feature to a technical effect.
  The problem can be restated later only around an effect deducible from the
  text as filed (WM pp. 138-139), so state each fallback feature's effect.
* **Amendment limits in Japan:** after a first action, an amendment may not
  change the special technical feature. After a final action, only deletion
  of a claim, narrowing of a feature already claimed, correction of errors,
  and clarification of a term the examiner found ambiguous are allowed
  (WM pp. 139-140). So claim the fallback features that matter at filing.

## 4. After publication and after grant

Third-party submissions against a published application (`35 U.S.C. §
122(e)`) and supplemental examination after grant (`35 U.S.C. § 257`) are
described in `uspto_drafting_requirements.md`, section 12. The consequence for
strategy: prior art known to competitors can reach the examiner during
examination, so keep fallback claims ready for it.

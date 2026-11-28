# USPTO drafting requirements from USPTO sources

This file records what the USPTO itself says a utility application must
contain and how it must be formatted. It is the authority on format for this
skill. The other references add practitioner conventions; where a convention
differs from a USPTO statement, section 9 says which one the skill follows.

## Contents

- [1. Sources](#1-sources)
- [2. Parts of a nonprovisional application](#2-parts-of-a-nonprovisional-application)
- [3. Page format of the specification, claims, and abstract](#3-page-format-of-the-specification-claims-and-abstract)
- [4. Sections of the description](#4-sections-of-the-description)
- [5. Claims](#5-claims)
- [6. Abstract](#6-abstract)
- [7. Drawings](#7-drawings)
- [8. Patent Center and DOCX](#8-patent-center-and-docx)
- [9. Where the sources or the skill's conventions differ](#9-where-the-sources-or-the-skills-conventions-differ)
- [10. Provisional applications](#10-provisional-applications)
- [11. PDF files: drawings and signed forms](#11-pdf-files-drawings-and-signed-forms)
- [12. America Invents Act points that affect timing and content](#12-america-invents-act-points-that-affect-timing-and-content)

## 1. Sources

Each requirement below carries the key of its source. The `Date` sub-item is
the document's own date. Whether and when each document was read is recorded
only in `law_currency.md` and `law_currency_post_filing.md`.

* **G:**
  * Document: Nonprovisional (Utility) Patent Application Filing Guide,
    uspto.gov/patents/basics/apply/utility-patent
  * Date: Guide of June 2023; page updated 2026-10-15
* **S:**
  * Document: Annotated format sample,
    uspto.gov/sites/default/files/documents/patent-format-sample.pdf
  * Date: Printed 2014-12-23
* **P4:**
  * Document: Path to a Patent, Part IV: Learn how to draft a patent
    application (slides)
  * Date: Not dated
* **CU:**
  * Document: Drafting a Provisional Application, Cooper Union presentation
    (slides)
  * Date: 2013-06-05
* **D:**
  * Document: File patent application documents in DOCX, uspto.gov/patents/docx
  * Date: Page updated 2026-08-10
* **V:**
  * Document: DOCX Conversion Services Errors and Warnings (PDF linked from D)
  * Date: Not dated
* **T:**
  * Document: DOCX Filing Tips and Best Practices (PDF linked from D)
  * Date: 2024-10-08
* **TPL:**
  * Document: DOCX Initial Filing Template (bundled in `assets/`)
  * Date: August 2025
* **F:**
  * Document: DOCX Supported Font List (linked from D)
  * Date: Checked 2026-11-26
* **PDFG:**
  * Document: Patent Center PDF Guidelines,
    uspto.gov/patents/apply/applying-online/efs-web-pdf-guidelines
  * Date: Page updated 2024-10-02
* **AIA:**
  * Document: America Invents Act, Patents Examination page (of its linked
    documents only BM is a source here)
  * Date: Checked 2026-11-26; the page describes rules of 2011 to 2013
* **BM:**
  * Document: Memorandum to the examining corps, Requirement for a Disclosure
    of the Best Mode (linked from AIA)
  * Date: 2011-09-20
* **T1:**
  * Document: USPTO's Prioritized Patent Examination Program (Track One) page
  * Date: Page updated 2025-07-08
* **WM (not a USPTO source):**
  * Document: WIPO Patent Drafting Manual, second edition. Used only in
    section 9, where it differs from a USPTO statement. Page numbers are
    printed pages.
  * Date: Second edition (WIPO publication 867)

The PCT, its Regulations, and the WIPO PCT Applicant's Guide are covered in
`foreign_filing_pct.md`, not here.

CU is from 2013; its fee amounts and search-tool links are out of date, so use
it only for drafting advice.

S is a format sample, not a model of claim quality: its claim 1 recites "the
front face" without introducing it. Pages 1 to 5 of S show a granted patent
and are not a source for this file.

## 2. Parts of a nonprovisional application

Arrange the parts in this order (G):

1. Utility Patent Application Transmittal Form (PTO/AIA/15) or letter.
2. Fees: filing, search, and examination.
3. Application Data Sheet (PTO/AIA/14, `37 CFR 1.76`).
4. Specification: description, at least one claim, and an abstract.
5. Drawings, when necessary.
6. Executed oath or declaration (PTO/AIA/01, or PTO/AIA/02 substitute
   statement).
7. Sequence listing, large tables, or computer program listing, when needed.

Three fee triggers follow from the content of the draft (G). Amounts change,
usually each October, so read the current fee schedule:

* Fees or the oath filed after the filing date incur a late surcharge. File
  them with the application.
* More than 3 independent claims or more than 20 total claims incur excess
  claim fees.
* More than 133 pages of specification and drawings, filed electronically,
  incur an application size fee.

A benefit or priority claim must be made in the ADS within 4 months of filing
or 16 months of the earlier filing date, whichever is later (G).

## 3. Page format of the specification, claims, and abstract

The page format requirements are (G, P4):

* **Paper size:** 8.5 by 11 inches, or A4 (21 by 29.7 cm). Portrait only.
* **Margins:** Top, right, and bottom at least 2 cm (3/4 inch). Left at least
  2.5 cm (1 inch).
* **Line spacing:** 1.5 or double, single column.
* **Font:** Nonscript, for example Arial, Times Roman, or Courier. Preferably
  size 12. For DOCX, only fonts on the supported list in section 8.
* **Page numbers:** Consecutive from 1 across description, claims, and
  abstract. Centered above or, preferably, below the text.
* **Paragraph numbers:** Desirable: `[0001]`, `[0002]`, and so on. Not
  required.
* **Line numbers:** Not required (S). Patent Center removes them (V).
* **Language:** English, or a translation with a statement of accuracy.

The claims and the abstract each start on a new page.

## 4. Sections of the description

Use upper case headings without underlining or bold. It is preferable to use
every heading; write "Not Applicable" under a heading with no content (G). S
underlines its headings; G is newer, so do not underline.

Each section must contain:

* **Title:** Heading on the first page. At most 500 characters, as short and
  specific as possible (G). Avoid generic openings such as "system and method
  for" and avoid trademarks (P4). The examiner can change it at allowance
  (P4).
* **Cross-reference to related applications:** Optional text. The benefit
  claim itself must be in the ADS (G).
* **Federally sponsored research:** When applicable: "This invention was made
  with government support under [contract] awarded by [agency]. The government
  has certain rights in the invention." (G)
* **Background:** The field of endeavor. Information known to the applicant,
  including specific documents, and the specific problems in the existing
  technology (G). It need not say how the idea was conceived (P4).
* **Brief summary:** The substance or general idea of the claimed invention,
  consistent with the claims (G, P4). It can state advantages, how the
  invention solves the problems, and the object of the invention (G).
* **Brief description of the drawings:** Every figure by number, each with a
  statement of what it depicts. List figures 1A, 1B, and 1C separately. No
  detailed discussion and no reference characters (G, P4).
* **Detailed description:** See the list below.

S uses the short headings FIELD, BACKGROUND, SUMMARY, BRIEF DESCRIPTION OF THE
DRAWINGS, and DETAILED DESCRIPTION.

The detailed description must (G, P4):

* explain the invention and the process of making and using it in full, clear,
  concise, and exact terms;
* be sufficient for a person of ordinary skill to make and use the invention
  without extensive experimentation;
* set forth the best mode the inventor contemplates;
* give at least one specific embodiment;
* distinguish the invention from what is old, and for an improvement, confine
  itself to the improvement and the parts that cooperate with it;
* mention each element shown in the drawings, with one reference numeral per
  part;
* give clear support or antecedent basis for every term used in the claims;
* stay on technical features, with no statement of future commercial success.

P4 advises drafting the claims first and using them as a checklist for the
description.

## 5. Claims

* At least one claim. The claims start on a new page, with the heading on the
  first line (G, T).
* Number claims consecutively with Arabic numerals in the form `1.` Do not
  bracket the number and do not put the word "claim" in it (V, T).
* Each claim is one sentence that begins with a capital letter and ends with a
  period (P4, V). Separate each element or step by a line indentation (G).
* A dependent claim refers back to an earlier claim and further limits it.
  Group dependent claims with the claim they refer to (G). CU cites
  `37 CFR 1.75(g)`: present the least restrictive claim as claim 1.
* A multiple dependent claim refers to other claims in the alternative only
  (G) and cannot depend on another multiple dependent claim (V).
* Every claim term needs clear support or antecedent basis in the description
  (P4).

Drafting advice from the USPTO slides:

* Aim for the broadest valid claim and a variety of claim scopes, and include
  some claims that are likely to be allowable without amendment (P4, citing
  provisional rights under `35 U.S.C. § 154(d)`).
* Claims are narrow enough to avoid the prior art and broad enough to hamper a
  design-around (CU).
* Subject matter that is disclosed but not claimed may be treated as
  dedicated to the public unless it is claimed in a continuing application
  filed while the family is pending, so claim each disclosed invention (CU).
* Define special terms in the description: "As used herein, X means Y" (CU).
* Phrases such as "this invention relates to" and "the present invention",
  combined with few alternative embodiments, can be used to limit claim scope.
  Describe as many alternatives as possible (CU).

## 6. Abstract

The abstract starts on a new page under its heading. It is in narrative form,
generally a single paragraph, and at most 150 words (G, P4, V). It points out
what is new in the technology and does not repeat the claims or the summary
(P4). The instruction text inside TPL says 250 words; follow the 150-word
limit, which G, P4, and the Patent Center warning all state.

## 7. Drawings

Drawings are required when they are necessary to understand the invention,
and a drawing cannot be added after the filing date (G).

* **Coverage:** The drawings show every feature recited in the claims (G).
* **Black and white:** Black solid lines are normally required. Color needs a
  granted petition (G), and Patent Center warns on color or grayscale images
  (V). P4 says color drawings are permitted; follow G.
* **Sheets:** Letter or A4. Margins at least 2.5 cm top, 2.5 cm left, 1.5 cm
  right, and 1 cm bottom. Number sheets as `1/2`, `2/2` in the middle of the
  top, inside the usable area, larger than the reference characters (G).
* **Views:** Label each view "FIG." and a number, larger than the reference
  characters. A single view carries no label. Keep views off the pages of the
  description, claims, and abstract (G). Patent Center warns when it detects
  figures inside the specification section (V).
* **Reference characters:** Numerals are preferred, at least 0.32 cm (1/8
  inch) high, not encircled, bracketed, or quoted. A character in the drawings
  must be mentioned in the description, and the reverse. The same part keeps
  the same character in every view, and a character never names two parts
  (G, S).
* **Lead lines:** One per reference character, as short as possible, never
  crossing (G).
* **Words:** Legends are allowed where needed and use as few words as possible
  (G). P4 says to avoid descriptive words in figures.
* **Other:** One view is suitable for the front page. Solid black shading is
  not allowed. The drawing stays legible at two-thirds size (G).

## 8. Patent Center and DOCX

The description, claims, and abstract of a nonprovisional utility application
filed on or after 2024-01-17 must be in DOCX to avoid a surcharge. Drawings
can be PDF (G, D). One DOCX can hold all sections, or each section can be a
separate file (D). Patent Center splits a combined file by its headings, so
each heading stands on its own line, and the claims, abstract, and drawings
headings are the first line of their sections. One recognized heading is
enough to detect the specification (T).

The Patent Center validator has these outcomes, each with its conditions
(V, T):

* **Error, must be fixed:** No recognized section heading. Content controls or
  custom XML. Page larger than Letter or A4. Landscape orientation.
  Unsupported font. Automation fields such as `AUTONUM`, `PAGEREF`, bookmark
  references, user information, mail merge, and local hyperlinks.
* **Warning, filing allowed:** Paragraph numbers missing, duplicated, not
  consecutive, or not 4 digits. Abstract over 150 words or over one paragraph.
  Claim numbers missing, duplicated, out of order, or not positive integers.
  Claim depends on itself, on a missing claim, or on a later claim. Claim does
  not start with a capital, does not end with one period, or has more than one
  sentence. Improper multiple dependency. Margins or line spacing invalid.
  Color or grayscale image. Figures in the specification.
* **Fixed automatically:** Tracked changes accepted. Comments, bookmarks,
  hidden text, and text decorations removed. Hyperlinks and dynamic dates made
  static. Line numbers removed. Missing page numbers added.

A warning does not block filing, but each one marks a defect worth fixing
first.

The bundled template TPL shows the layout the USPTO expects: A4 page, 1 inch
margins, Times New Roman 12 point, 1.5 line spacing, a centered footer with
page number and page count, and a page break before the claims, the abstract,
and the drawings. Its claims use Word list numbering. Its headings are
drop-down lists, which are content controls: choose a value in each one, then
remove the controls as T describes. This skill has not tested TPL in Patent
Center. Use Patent Center training mode to test a file before filing (D).

Headings that TPL offers and this skill uses: TITLE OF THE INVENTION,
CROSS-REFERENCE TO RELATED APPLICATIONS, BACKGROUND, BRIEF SUMMARY OF THE
INVENTION, BRIEF DESCRIPTION OF THE DRAWINGS, DETAILED DESCRIPTION, CLAIMS,
ABSTRACT OF THE DISCLOSURE, and DRAWINGS. TPL offers 87 specification
headings in total, including SUMMARY OF THE INVENTION, FIELD OF THE INVENTION,
and TECHNICAL FIELD. Bare SUMMARY and FIELD, which S uses, are not on that
list.

Patent Center rejects a DOCX that contains a font outside its supported list
(F). The list is subject to change without notice. As recorded on 2026-11-26
it is: Arial, Arial Black, Arial Narrow, Arial Rounded Mt, Arial Unicode Ms,
Batang, Batangche, Calibri, Cambria, Cambria Math, Castellar, Courier New,
Georgia, Liberation Sans, Lucida Sans, MingLiU ExtB, Monaco, MS mincho,
MS pmincho, PmingLiU ExtB, STIXGeneral, Symbol, Tahoma, Times, Times New
Roman, Trebuchet MS, Verdana, and Wide Latin.

Three consequences for drafting:

* Use Times New Roman or Arial for body text and Courier New for any
  monospaced text. G names "Courier" as an example font, but only Courier New
  is on the list.
* Check equations and symbols as well; T says a wrong font inside a formula is
  a common cause of the font error. Cambria Math, STIXGeneral, and Symbol are
  on the list.
* Fonts that word processors apply by default can be off the list. Google
  Sans, Roboto, Roboto Mono, Consolas, and Helvetica are not on it, so replace
  them before upload.

## 9. Where the sources or the skill's conventions differ

Only the sub-items labeled "USPTO statements" are requirements; the "Skill
follows" sub-items include conventions. An "Other source" sub-item is a
practice from a non-USPTO source.

* **Heading style:**
  * USPTO statements: S underlines headings. G says no underlining or bold.
  * Skill follows: G.
* **Abstract length:**
  * USPTO statements: TPL text says 250 words. G, P4, and V say 150.
  * Skill follows: 150 words.
* **Color drawings:**
  * USPTO statements: P4 says permitted. G requires a petition.
  * Skill follows: Black and white.
* **Known art in the background:**
  * USPTO statements: G and P4 ask for known documents and problems. CU warns
    that these statements can be used as prior art by the examiner.
  * Skill follows: State the technical problem factually and briefly. Cite
    documents in the IDS.
* **"The present invention":**
  * USPTO statements: S uses it. CU warns it can limit claim scope.
  * Skill follows: Avoid it. The linter reports it as CHECK.
* **"Object of the invention":**
  * USPTO statements: G allows a statement of the object.
  * Other source: WM (p. 114) says to avoid it: a stated object can limit the
    invention to that object and gives a competitor with another goal a
    non-infringement argument.
  * Skill follows: Omit it. If one is written, it says no more than the
    problem in the background.
* **Title:**
  * USPTO statements: G says as short and specific as possible. P4 says to
    avoid generic openings.
  * Other source: WM (p. 112 to 113) says the title describes the subject
    matter broadly and does not characterize the claimed invention.
  * Skill follows: G. The title names the subject matter specifically (what
    kind of device or method it is) and leaves the inventive feature out.
* **Word "invention" in headings:**
  * USPTO statements: G and TPL use TITLE OF THE INVENTION and BRIEF SUMMARY
    OF THE INVENTION. S uses bare SUMMARY.
  * Other sources: WM (p. 113, 115) reports that US drafters prefer "Title"
    and "Summary", and the IP5 Common Application Format v2.0 Annex I accepts
    both short and "of Invention" forms.
  * Skill follows: the G and TPL headings (`export_uspto_docx.py` normalizes
    bare headings to recognized Patent Center headings). The text under the
    headings avoids "the invention".
* **Abstract content:**
  * USPTO statements: P4 says the abstract points out what is new and does
    not repeat the claims or the summary.
  * Other source: WM (p. 121) says a US abstract can be used to interpret the
    claims, so it is drafted broadly, without reference numerals, and a
    version of the first summary paragraph often serves.
  * Skill follows: P4 for content and length. As conventions: write it last,
    use only elements that the description discloses, keep it no narrower
    than Claim 1, and use no reference numerals.
* **Best mode:**
  * USPTO statements: G requires the best mode to be set forth. BM says the
    requirement remains and examiners still check it, but since 2011-09-16 a
    failure to disclose the best mode is not a basis to cancel a claim or to
    hold it invalid or unenforceable.
  * Skill follows: Describe it as one of the examples. No "preferred" label is
    needed.
* **Claim numbering:**
  * USPTO statements: TPL uses Word list numbering. V rejects `AUTONUM` fields.
  * Skill follows: List numbering or typed numbers. No fields.
* **Paragraph numbers:**
  * USPTO statements: G calls them desirable. V warns when they are missing.
  * Skill follows: Number every paragraph.
* **Means-plus-function wording:**
  * USPTO statements: CU's example claim uses "means for".
  * Skill follows: Allowed by the USPTO. The skill avoids it by default to keep
    claim scope from being tied to the described structure.

## 10. Provisional applications

A provisional application needs (CU, P4):

* a cover sheet that identifies it as provisional (PTO/SB/16) with inventor
  names and residences, title, correspondence address, attorney if any, and
  any government interest;
* the filing fee;
* a description that meets `35 U.S.C. § 112(a)`, in the name of all inventors;
* drawings where necessary to understand the invention.

Claims, an oath or declaration, and an IDS are not required. The application
is not examined and is abandoned after 12 months. When a statutory bar is
days away, file the inventor's existing write-up as a provisional that day
and improve it in a second filing; it protects only what it describes. A
nonprovisional filed within those 12 months, with a common inventor and a
reference to the provisional, gets the provisional date only for claims that
the provisional text supports under `§ 112(a)`.

CU gives the cautionary case *New Railhead Mfg. v. Vermeer Mfg.* (Fed. Cir.
2002). The provisional did not describe the drill bit that was later claimed,
so the claims lost the provisional date, and the inventor's own sales more
than one year before the later filing invalidated the patent. An informal
provisional is permitted, and it protects only what it describes in full.

## 11. PDF files: drawings and signed forms

Drawings can be filed as PDF, and signed forms usually are. A PDF must meet
these rules (PDFG):

* **Version:** PDF 1.1 through 1.6. A PDF/A file meets the guidelines.
* **Page size:** Letter or A4. Larger pages are reduced to Letter, which can
  make a drawing unreadable.
* **Fonts:** every glyph embedded. A subset of the font is enough.
* **Text color:** black is recommended. Other colors may convert to unreadable
  or invisible text.
* **Images:** at least 300 DPI, from a lossless format (TIFF, PNG, GIF, BMP),
  with no downsampling when the PDF is created. Alternate images are
  prohibited.
* **Layers:** flatten before upload. Invisible layers are lost.
* **Prohibited content:** multimedia, 3D models, file attachments, multi-page
  objects, comments, annotations, highlighting, and any dependency on an
  external file.
* **Security:** no password protection and no encryption. Such a file fails
  validation and is not submitted.
* **Code:** no executables or other active content.

Check a PDF before upload:

```bash
pdfinfo {pdf_path}
pdffonts {pdf_path}
pdfimages -list {pdf_path}
```

Expected output:

* `pdfinfo`: "PDF version" at most 1.6, "Page size" letter or A4, and
  "Encrypted: no". If the version is 1.7 or higher, re-save the file as PDF/A
  or print it to PDF as an image at 300 DPI.
* `pdffonts`: "yes" in the `emb` column of every row.
* `pdfimages -list`: at least 300 in the `x-ppi` and `y-ppi` columns of every
  row, and no `rgb` or `gray` image in a drawings file unless a color petition
  was granted.

## 12. America Invents Act points that affect timing and content

These points come from the USPTO page on AIA examination provisions (AIA) and
two documents it links (BM, T1).

* **First inventor to file:** applies to an application that ever contains a
  claim with an effective filing date on or after 2013-03-16.
* **Grace period:** a public disclosure made one year or less before the
  effective filing date is not prior art in two cases
  (`35 U.S.C. § 102(b)(1)(A)` and `(B)`): (A) it was made by the inventor or
  a joint inventor, or by another who obtained the subject matter directly or
  indirectly from them; or (B) before it was made, the same subject matter
  had already been publicly disclosed by the inventor, a joint inventor, or
  such a person. Case (B) covers only the subject matter already disclosed:
  a variation that a third party published in between is still prior art.
  The inventor may have to prove either case by declaration
  (`37 CFR 1.130`), so treat the grace period as a rescue, not a plan.
* **Statutory bar:** a disclosure that was publicly available more than one
  year before the effective filing date bars a patent.
* **Worldwide scope:** prior public use or sale counts wherever it happened.
  It is no longer limited to the US.
* **Effective filing date:** includes the filing date of an earlier foreign
  application when the applicant is entitled to its priority. The grace period
  is then measured from that date.
* **Earlier applications of others:** US patents and published applications
  are prior art as of their foreign priority date when the priority
  application discloses the subject matter. Common ownership or a joint
  research agreement can remove such a reference.
* **Best mode in an earlier application:** a later application can get the
  filing date of an earlier one even when the earlier one does not disclose
  the best mode (BM).
* **Who files and signs:** for applications filed on or after 2012-09-16, a
  person to whom the inventor has assigned or must assign the invention can
  file the application (`35 U.S.C. § 118`). An inventor who is under an
  obligation to assign can put the required statements in the executed
  assignment instead of a separate oath or declaration (`§ 115`). The
  inventor's citizenship is no longer required.
* **Prioritized examination (Track One, `37 CFR 1.102(e)`):** requested when
  filing an original utility application under `35 U.S.C. § 111(a)`, or once
  with or after a request for continued examination. The application may hold
  at most 4 independent claims, 30 total claims, and no multiple dependent
  claim. The goal is a final disposition within about twelve months. The
  annual limit is 20,000 accepted requests since 2025-07-08 (T1); the AIA
  page still states 10,000.
* **Third-party submissions:** this is the skill's only copy of the rule.
  After publication, any third party can submit patents, published
  applications, or printed publications with a concise description of their
  relevance (`35 U.S.C. § 122(e)`; `37 CFR 1.290`). The window closes at the
  notice of allowance or, if earlier, at the later of 6 months after
  publication and the first rejection of any claim (`37 CFR 1.290(b)`).
* **Supplemental examination:** this is the skill's only copy of the rule.
  After grant, the patent owner can ask the Office to consider, reconsider,
  or correct information relevant to the patent (`35 U.S.C. § 257(a)`).
  Within 3 months the Office decides whether the information raises a
  substantial new question of patentability and, if so, orders reexamination
  (`§ 257(b)`). It is the route for information that was not considered
  during examination.
* **Tax strategies and human organisms:** the page lists tax strategies as
  deemed within the prior art and a prohibition on claims directed to or
  encompassing a human organism. The linked memoranda are not a source here.

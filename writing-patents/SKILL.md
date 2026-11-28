---
name: writing-patents
description: >-
  Grills a technical idea to isolate what is patentable, writes a
  seven-section Invention Disclosure (IDF) for patent counsel, and prepares
  self-filed USPTO provisional or non-provisional packages: claims,
  specification, Patent Center DOCX, drawings PDF, and filing checklists. Use
  when stress-testing an idea for novelty, obviousness, 35 U.S.C. 101
  eligibility, or design-arounds; drafting or improving an IDF; drafting or
  auditing patent claims or a specification; preparing a USPTO filing;
  planning a PCT or foreign filing; or responding to an office action. Don't
  use for freedom-to-operate or infringement opinions, trademarks or
  copyright, or engineering specs and ADRs (use specs).
---

# Patent writing and self-filing preparation (`writing-patents`)

Work as a technical patent partner across two decoupled stages and the work
that follows a filing:

1. **Stage 1, idea grill and invention disclosure (stops for triage by
   default).** Interrogate a rough idea, code change, design doc, or thin
   existing disclosure round by round. Isolate the mechanism that differs from
   known baselines, stress-test eligibility, detectability, and
   design-arounds, and deliver a linted seven-section *Method and Apparatus
   for Patent Disclosures* document plus a separate working note. In company
   workflows, patent counsel reviews a batch of detailed disclosures to decide
   which to file, combine, hold as trade secrets, defensively publish, or
   release, so Stage 1 is a complete deliverable on its own.
2. **Stage 2, self-filed USPTO application package (from Stage 1 or from an
   existing disclosure).** Run Stage 2 only when the user explicitly asks to
   prepare a USPTO filing. Draft and audit the claim set (2A), stop for the
   user's confirmation of the claims, write the `37 CFR 1.77(b)` specification,
   figures, and abstract and reopen the claims (2B), then build the
   offline-validated Patent Center DOCX files, the `37 CFR 1.84` drawings PDF,
   the filing worksheet, and the cover note (2C).
3. **After filing.** Reply to USPTO notices and office actions, handle
   allowance, claim the benefit of a provisional in a non-provisional, and plan
   foreign or PCT filings from the
   post-filing references and the deadline docket.

**Legal boundary:** every output is a technical draft for the applicant or a
registered patent practitioner to review, not a patentability or
freedom-to-operate opinion. Never write that an idea "is patentable"; state
why a mechanism is a strong or weak candidate. Keep the one-line "draft, not a
legal opinion" notice in the working note and in `{slug}_cover_note.md`, never
inside the disclosure body or a document that is filed.

## Start sequence

Follow this order for every new idea or disclosure. The order matters: the
gates protect rights that later steps cannot restore, and reading what exists
first keeps the grill to questions only the inventor can answer.

1. **Confidentiality gate** (next section).
2. **Urgent gate:** bar dates, filing route and authority, detectability.
3. **Read what is on disk:** code, commits, design docs, and any existing
   disclosure the user referenced. Never ask the inventor for a fact that is
   already written down.
4. **Round 1 of the grill** (Stage 1), or the Stage 2 entry steps when the
   user asks for a filing from an existing disclosure.

## Confidentiality gate (before the user shares invention details)

An unpublished invention loses foreign novelty if leaked and may hold
confidential or attorney-client privileged information. Complete two checks first:

1. **Where drafts live:** Write drafts only to this session's private scratch
   or output directory, or a local path the user names -- never to a shared repository, a
   version-controlled workspace, or shared memory. Never store invention details
   in long-term memory; record only general process lessons.
2. **Searches:** Never paste disclosure prose or the novel combination into a
   web search query; query generic technical terms only.

## Urgent gate

1. **Bar dates (`35 U.S.C. § 102`).** Check past and planned publications,
   public commits, talks, demos, offers for sale, sales, public uses, and
   standards submissions worldwide, including acts by others, with exact dates
   and NDA status. Ask separately whether any confidential showing was an
   offer to sell or license: a sale or offer can start the US clock even
   under an NDA.
   * Over 12 months ago: flag a statutory bar risk and stop for counsel.
   * Within 12 months or planned: flag the 1-year US grace clock
     (inventor-origin disclosures only; the inventor may have to prove the
     origin, and a third party's variation published in between is still
     prior art) and lost foreign novelty. Treat the grace period as a
     rescue, not a plan.
   * Days away from a bar or public disclosure: run the emergency variant of
     the Provisional Application Procedure first, then resume this sequence.
2. **Filing route, authority, domicile, and territories.** Confirm:
   * corporate / patent lawyer triage versus self-filing (when self-filing
     an employer-related disclosure, an assignment or written release);
   * that every applicant is domiciled in the United States or its
     territories. If even one co-inventor or co-applicant is not, regardless
     of citizenship, a registered US patent practitioner must sign every
     paper (`37 CFR 1.31, 1.33(b)`; `91 FR 13510`, effective `2026-07-20`). The filing date is still accorded
     without that signature, so an imminent bar is not a reason to wait;
   * that the applicant will be the inventors and not a company: a
     juristic-entity applicant needs a practitioner for every paper
     (`37 CFR 1.31(a)(1)`);
   * that the filer has a verified USPTO.gov account for Patent Center;
   * the target territories.

   The gate needs only these flags. The full rule and what happens to
   unsigned papers are in section 2 of the Stage 2C reference, which is
   loaded when a filing is prepared.
3. **Detectability.** Confirm in Round 1 whether patent, trade secret, or
   defensive publication fits.

## Core operating laws

1. **Treat built work as evidence, then find the cause.** When engineers build
   a custom mechanism, assume a real constraint collision existed and existing
   options failed for concrete structural reasons. Extract the colliding
   requirements, each baseline's objective disqualifier, and the structural
   asymmetry that shifts the trade-off. Screen out internal API glue, routine
   parameter sizing, and unobservable internal knobs.
2. **Grill before drafting, and respect the stops.** Never jump from a rough
   prompt to a full disclosure or application in one turn. Drafting before the
   grill is settled is allowed in exactly two cases: an imminent statutory bar
   (emergency provisional from existing text), or the user explicitly asks for
   an immediate first-pass draft, in which every unverified point carries an
   `[Open: ...]` marker. Stop after Stage 1 unless Stage 2 is requested, and
   stop between Stage 2A and 2B for the user's confirmation of the claims.
   When the opening request already asks for a filing, still stop at the
   Stage 1 gate for the user's review, then continue without a new request.
   * **When the inventor cannot confirm a point,** do not grill it a third
     time and do not settle it yourself. Record it as `{INVENTOR_CONFIRM:
     ...}` and apply the unconfirmed-point rule of the Stage 1 reference:
     no claim element and no term broader than what the inventor confirmed
     may rest on it, an alternative the agent suggested is left out unless
     the inventor adopts it, and rewording a point to remove its marker is
     allowed only after the user has seen the list of such points.
3. **Follow the search rule of the filing context.**
   * *Corporate disclosure:* Zero proactive patent search and zero
     characterization of third-party patents; record only baselines the
     inventor already knows. This is narrower than the default
     `Corporate` scope of `discovering-inventions`, which also allows the
     agent to look up non-patent baselines; record one of those only after
     the inventor has reviewed and adopted it.
   * *Self-filing (Stage 2):* Prior-art searches are welcome to aim Claim 1;
     log every material hit for the IDS (`37 CFR 1.56, 1.97, 1.98`).
4. **Claim the mechanism, from one actor's perspective.** Anchor every
   independent claim in concrete steps or structure producing the stated
   technological improvement (`MPEP § 2106.05(a)`), performed end-to-end by a
   single entity (`35 U.S.C. § 271(a)`).
5. **Check detectability early.** A non-provisional publishes about 18
   months from its earliest benefit date unless a non-publication request is
   made at filing (US-only filers); a provisional is not published by
   itself. If
   external use cannot be observed via packets, APIs, binaries, bus/timing/EM
   traces, or standards conformance, either re-anchor on an observable
   boundary or weigh trade-secret / defensive-publication protection.
6. **Build every fallback into the filing.** No new matter may enter after
   filing (`35 U.S.C. § 132(a)`). Give each claim element a broad genus, an
   intermediate class, specific working species, explicit feature
   combinations, and the technical effect of each fallback rung.
7. **Separate USPTO rules from practitioner conventions, and never invent
   facts.** Keep hard USPTO rules (`37 CFR`, Patent Center errors) distinct
   from scope-preserving conventions (avoiding `"the present invention"`,
   `"essential"`, `"must"`, and `"Prior Art"` labels). Never report unrun
   examples in the past tense (`37 CFR 1.56`). Never invent names, dates,
   docket numbers, or citations; mark the gap with one of the three markers
   the skill uses: `{APPLICANT_FILL: ...}` (data only the applicant has),
   `{INVENTOR_CONFIRM: ...}` (a technical statement the inventor must
   verify), or `[Open: ...]` (an unresolved question).

## Progressive-disclosure router (load only what the current step needs)

Do **not** preload Stage 2, post-filing, or foreign-filing references during
Stage 1, and do **not** load the Stage 1 templates until the grill frontier is
settled (or the user asks for an immediate first-pass draft):

* **Stage 1A-1C: grill, domain hooks, and counsel triage factors**
  * Load when: Starting from a rough idea, code, design doc, or a thin
    disclosure (`"is this worth an IDF?"`, `"grill my idea"`, `"improve this
    disclosure"`).
  * Reference:
    [Stage 1 grill and triage](references/stage1_grill_and_disclosure.md)
* **Stage 1D: disclosure and working-note templates**
  * Load when: Writing or linting the 7-section disclosure and working note.
  * Reference:
    [Stage 1 templates and authoring rules](references/stage1_templates.md)
* **Stage 2A: claim strategy, construction, audit, and audit report**
  * Load when: The user asks to self-file from a Stage 1 output or an
    existing disclosure (`"draft claims from this IDF"`, `"package this
    disclosure for USPTO"`), or asks only for an audit of a claim set.
  * Reference:
    [Stage 2A claims and eligibility](references/stage2_claims_and_eligibility.md)
* **Stage 2B: specification, figures, abstract, and closing pass**
  * Load when: The user confirmed the audited claim set; it reopens and
    re-audits the claims after the description is written.
  * Reference:
    [Stage 2B specification and drawings](references/stage2_uspto_specification_and_drawings.md),
    with section 1 of the
    [Allowance and prosecution guide](references/allowance_and_prosecution.md)
    for drafting depth
* **Stage 2C: provisional procedure, deliverables, worksheet, cover note,
  DOCX and drawings export**
  * Load when: Filing a provisional (emergency or planned), choosing the
    filing vehicle, writing `{slug}_filing_worksheet.md` or
    `{slug}_cover_note.md`, or building `application.docx` and `drawings.pdf`.
  * Reference:
    [Stage 2C filing package and export](references/filing_package_and_checklists.md)
* **USPTO primary format and validator reference**
  * Load when: Checking exact USPTO rules on sections, margins, fonts, claims,
    abstracts, PDFs, AIA timing, or rule-versus-convention differences.
  * Reference:
    [USPTO drafting requirements](references/uspto_drafting_requirements.md)
* **Post-filing procedures and reply templates**
  * Load when: Any USPTO paper arrives (missing-parts notice, restriction,
    non-final or final rejection, notice of allowance), preparing an examiner
    interview or a post-filing IDS, or converting a provisional into a
    non-provisional.
  * Reference:
    [Post-filing responses](references/post_filing_responses.md)
* **Allowance strategy and prosecution tactics**
  * Load when: Auditing allowance odds before filing, or choosing the argument
    and amendment strategy for a rejection.
  * Reference:
    [Allowance and prosecution guide](references/allowance_and_prosecution.md)
* **Foreign filing, IP5 CAF, and PCT**
  * Load when: Protection outside the US is wanted (for "maybe later", read
    only section 2, the decisions before the first filing), choosing between PCT and
    direct filings, filing a PCT application, handling an international
    search report, at the 12-month priority anniversary, or entering the
    national phase.
  * Reference:
    [Foreign filing and the PCT](references/foreign_filing_pct.md)
* **Law currency log (two parts)**
  * Load when: Before delivering any Stage 2 or post-filing output, or
    answering a fee, deadline, or eligibility-guidance question. Run the
    checker below. Re-verify against the primary text each flagged entry
    that this deliverable relies on, and list the flagged entries that were
    relied on but not re-verified in the cover note; do not skip silently.
  * References: [Law currency log](references/law_currency.md) for drafting,
    filing, and eligibility rules;
    [Law currency log, post-filing part](references/law_currency_post_filing.md)
    for replies, deadline computation, and PCT filing steps.

## Stops and deliverables

* **Stage 1 stop gate (the only copy).** Deliver `{slug}_disclosure.md`
  (strictly the 7 template sections) and `{slug}_working_note.md` (inventors,
  ownership, dates, related disclosures, the eight-field claim strategy
  blueprint, and open questions), both linted. Keep the core-versus-optional
  ranking out of the disclosure so counsel can paste it, or file
  it as an emergency provisional without "essential"-feature traps. Then stop
  and tell the user that Stage 2 starts only on request.
* **Entering Stage 2 from an existing disclosure.** If the user supplies a
  disclosure with no working note, confirm self-filing authority and
  post-disclosure bar dates, fill the eight-field blueprint of the working-note
  template in `{slug}_working_note.md`, get the user's confirmation in one
  turn, and proceed to Stage 2A without redoing Stage 1.
* **Stop between Stage 2A and 2B.** Present the claim set and the audit
  report, and write the specification only after the user confirms the claims.
  The emergency provisional is the only exception.
* **Stage 2 deliverables.** `{slug}_application.md` (linted source),
  `{slug}_cover_note.md`, `{slug}_filing_worksheet.md`, and under
  `{out_dir}/`: `application.docx`, `sections/*.docx`, and `drawings.pdf`.
* **Post-filing deliverables.** Each procedure in the post-filing reference
  names its output file; a reply with amended claims is linted in `claims`
  mode and exported with `--amendment`.

## Validation and build commands (the only copy)

In every command, `{skill_dir}` is the directory that holds this `SKILL.md`,
`{out_dir}` is the folder the user chose for the built package, and `{slug}`
is the short file-name stem of the application; post-filing outputs take the
same `{slug}_` prefix.

Prerequisites: `build_drawings_pdf.py` needs `dot` (Graphviz), `pdflatex`
with the `geometry`, `helvet`, `graphicx`, `adjustbox`, `fontenc`, and
`inputenc` packages, `gs` (Ghostscript), and Poppler's `pdftotext`,
`pdfinfo`, `pdffonts`, and `pdfimages` on `PATH`; it names any that are
missing. The other four scripts use only the Python standard library.

Run the bundled deterministic scripts on every deliverable. `BLOCKING` and
`ERROR` findings must be zero. Every remaining `CHECK` or `WARNING` is either
fixed or recorded with a one-line reason under "Accepted linter findings" in
`{slug}_cover_note.md` (for Stage 1, in the working note's open questions).

```bash
# Stage 1 deliverables
python3 {skill_dir}/scripts/patent_lint.py {slug}_disclosure.md \
  --mode disclosure
python3 {skill_dir}/scripts/patent_lint.py {slug}_working_note.md \
  --mode working-note

# Stage 2A: claims-only working file, before the specification exists
python3 {skill_dir}/scripts/patent_lint.py {slug}_claims.md --mode claims

# Stage 2B/2C: non-provisional source, DOCX, and drawings PDF
python3 {skill_dir}/scripts/patent_lint.py {slug}_application.md --mode uspto
python3 {skill_dir}/scripts/export_uspto_docx.py {slug}_application.md \
  -o {out_dir}/application.docx --separate-dir {out_dir}/sections
python3 {skill_dir}/scripts/build_drawings_pdf.py {slug}_application.md \
  -o {out_dir}/drawings.pdf

# Provisional: same three steps with the provisional mode and flag. Keep its
# files apart from a later non-provisional: {slug}_prov_application.md and
# {out_dir}_prov/
python3 {skill_dir}/scripts/patent_lint.py {slug}_prov_application.md \
  --mode provisional
python3 {skill_dir}/scripts/export_uspto_docx.py {slug}_prov_application.md \
  -o {out_dir}_prov/application.docx --separate-dir {out_dir}_prov/sections \
  --provisional
# Run when the draft has # DRAWINGS blocks
python3 {skill_dir}/scripts/build_drawings_pdf.py {slug}_prov_application.md \
  -o {out_dir}_prov/drawings.pdf

# Reply with amended claims (status identifiers and markings)
python3 {skill_dir}/scripts/patent_lint.py {slug}_reply.md \
  --mode claims
python3 {skill_dir}/scripts/export_uspto_docx.py {slug}_reply.md \
  -o {out_dir}/reply.docx --amendment

# Deadlines (dated docket from the dates the user gives) and law currency.
# The docket prints each nominal date and, when it falls on a weekend or a
# 5 U.S.C. 6103 holiday, the next business day; the status uses that adjusted
# date. Paris and PCT limits roll weekends only. One-off USPTO closures are
# not modeled: the date on the USPTO or WIPO paper controls.
python3 {skill_dir}/scripts/patent_docket.py \
  --provisional-date {YYYY-MM-DD} --today {YYYY-MM-DD}
python3 {skill_dir}/scripts/law_currency_check.py \
  {skill_dir}/references/law_currency.md \
  {skill_dir}/references/law_currency_post_filing.md \
  --references-dir {skill_dir}/references

# Rule catalog: every linter code with severity, topic, and meaning
python3 {skill_dir}/scripts/patent_lint.py --list-rules

# Unit tests (run whenever a script under scripts/ is modified)
for t in patent_lint export_uspto_docx build_drawings_pdf patent_docket \
    law_currency_check; do
  python3 {skill_dir}/scripts/${t}_test.py
done
```

* `--independent` applies only to the Stage 1 modes (`disclosure`,
  `working-note`): it permits patent citations in a self-filing or
  counsel-directed draft. The other modes ignore it.
* The exporter and the drawings builder report an `ERROR` and withhold the
  deliverable (they leave `<name>.rejected.docx` or `<name>.rejected.pdf`;
  never deliver a `.rejected.` file) on: source text missing from the DOCX,
  an unresolved `{INVENTOR_CONFIRM: ...}` or `[Open: ...]` marker, an
  unfilled `{template slot}`, label text printed below `0.32 cm` in a
  figure, a diagram line they cannot parse, and a figure that is described
  but not drawn. They report a `WARNING` and still write the file on: text
  under `# DRAWINGS`, a blockquote inside `CLAIMS`, link and image targets,
  a section heading outside `37 CFR 1.77(b)`, text before the title, an
  open `{APPLICANT_FILL: ...}` slot, color or fill styling removed from a
  figure, and a layout tightened, turned, or re-wrapped to keep text legible. A cover-note
  blockquote before the first section is left out with an `INFO` line.
* A one-figure application gets no `FIG. 1` label (`37 CFR 1.84(u)(1)`):
  write "the figure" in the description. `--keep-single-fig-label` overrides
  this. `build_drawings_pdf.py` also cross-checks rendered sheet numerals against `DETAILED DESCRIPTION`
  (`37 CFR 1.84(p)(5)`, pass `--spec` for `.dot` inputs or `--validate-only`).
  Fix the source; do not hand-edit the outputs.
* After the scripts pass, open the rendered drawings (`pdftoppm -r 80 -png`)
  and read the DOCX text once; offline checks mirror the documented Patent
  Center rules, not a live upload.

## Manual checks (what the scripts cannot decide)

The linter is lexical. It cannot judge whether Claim 1 recites the mechanism
that produces the improvement (`§ 101`), whether a phrase or step is supported
and enabled as a whole (`§ 112(a)`), whether a passive step hides a second
actor (`§ 271(a)`), whether a limitation is needed to clear the known
baselines, or whether a rendered figure shows every claimed feature. Complete
these on every Stage 2 package and record each result under "Manual-check
results" in the cover note:

1. The Stage 2A hostile-examiner self-audit (every test), before and after
   the specification is written.
2. The Stage 2B closing pass, which reopens the claims against the finished
   description.
3. Worksheet part B (inventorship: natural persons, each tied to a conceived
   claim element) and part C (IDS list and the mandatory size-fee assertion).

## Composition with other skills

* **`discovering-inventions` (upstream sibling):** When the user wants to
  explore a broad codebase, commit history, or specification to discover and
  rank multiple invention candidates first, start in `discovering-inventions`;
  it stops at a ranked portfolio and 1-page Invention Briefs ready to feed
  into Stage 1 here (Phase 1A of the Stage 1 reference says how to enter
  from a brief).
* Apply `writing-tech-docs` and `tech-docs-diagrams` rules in Stage 1 prose
  and diagrams (inverting `must` -> `can` for patent safety). The `R` and
  `D` rule numbers in the references are theirs; the references restate each
  rule they use, so loading those skills is optional.
* When the user links an external document, read it with whatever read-only
  document tool is available in the session and keep any Stage 1 export private
  to the user; for Patent Center `.docx` files, always use
  `scripts/export_uspto_docx.py` so only allowlisted fonts and clean OpenXML
  are emitted.

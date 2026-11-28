---
name: discovering-inventions
description: >-
  Mines codebases, commit history, design docs, and specs for overlooked
  inventions, or runs a human-led invention workshop (TRIZ, SIT) on a system's
  unresolved trade-offs, then triages candidates into a ranked portfolio and
  1-page Invention Briefs routed to patent, trade secret, defensive
  publication, or drop. Use when asked to mine a repo or design doc for
  patentable ideas, run an invention harvesting session, brainstorm patent
  candidates, or rank what is worth filing. Don't use for drafting a
  disclosure or patent application (use writing-patents) or for
  freedom-to-operate or infringement opinions.
---

# Invention discovery and harvesting (`discovering-inventions`)

Explore a codebase, commit history, design document, or specification, find
the mechanisms that may be worth protecting, test each one hard, and stop at
a **ranked invention portfolio** plus a **1-page Invention Brief** per
recommended candidate. The briefs feed `writing-patents`.

Two modes, alone or in sequence:

1. **Mode A, retrospective mining.** Find mechanisms that engineers already
   conceived and left in code, commits, reviews, design docs, postmortems, or
   specs without a disclosure. Attribute each one to its human authors.
2. **Mode B, forward workshop.** Map the unresolved contradictions of a
   system or spec, then run an interactive session in which **the human
   inventor proposes and shapes each mechanism**.

**Legal boundary:** every output is a technical brief for the inventor, the
engineering lead, or patent counsel. It is not a patentability, validity, or
freedom-to-operate opinion. Never write that a candidate "is patentable",
"will be granted", or "does not infringe"; state the structural difference,
why the baselines fail, and what is still unknown. Every verdict is a
recommended routing: the owner and counsel decide.

**Finding nothing is a result.** A pass that ends with no recommended
candidate has worked, provided the portfolio shows what was read. There is no
target number of candidates.

## Start sequence

1. **Confidentiality gate** (next section).
2. **Scope gate.** Settle these five with the user:
   * **Ownership and publication, first:** does the user own the source or
     work for its owner, and is the source already public, and since when?
     These two answers can settle a whole pass:
     * *Not the owner:* nothing in the source is the user's to file. Say so
       at once, run Mode A only as a survey of baselines, and offer Mode B
       as the productive path.
     * *Public for more than 12 months:* that material is prior art against
       everyone. Mine only what was first published in the last 12 months
       (find the boundary from release tags before reading closely) and
       treat the rest as baselines.
   * **Search scope**, one of three:
     * *Corporate (default):* no patent search and no statement about a
       third-party patent. Non-patent baselines (standards, RFCs, textbooks,
       open source) may be looked up with generic terms.
     * *Corporate, known baselines only:* use this only when the user asks
       for it. No proactive external search of any kind; baselines are the
       ones the inventors or the inspected sources already name. The check
       for an earlier internal disclosure stays. Lint with
       `--known-baselines-only`.
     * *Independent (`--independent`):* patent and non-patent search are
       both allowed, for a self-filing or a counsel-directed search.
   * **Mode:** A, B, or A then B.
   * **Sources in scope:** repo, directory, commit range, docs, or specs, and
     whether a release, paper, open-source push, or standards submission is
     close. If a public disclosure is days away, say so at once and route the
     urgent item to `writing-patents` for its emergency provisional path.
     Ask also whether the code ships under an open-source licence that
     grants patent rights, and whether a standards body's IPR policy applies
     to it; both change the choice between `Pursue IDF` and `Defensive
     Publication`, and counsel decides how.
   * **Controls:** ask for one mechanism in scope that the user knows to be
     a real invention, whether or not it was disclosed or filed (the positive
     control), and note one known routine change (the negative control) to test that the funnel both
     surfaces real candidates and kills noise. If the user has none (or in a
     Mode B-only workshop), record `none available` / `not run` so the
     portfolio explicitly states that recall is unmeasured.
3. **Phase 1, map and read.** Read the sources before proposing anything or
   asking a question that the sources answer.
4. **Phase 2, extract (Mode A) or run the workshop (Mode B).**
5. **Phase 3, triage.** Label the premises and write the kill criteria, run
   the five gates in the context that found the lead, draft the brief of each
   survivor, then give the draft and the kill criteria to a fresh-context
   red-team (it re-runs Gate 2) and set the final scores.
6. **Phase 4, deliver.** Write and lint the portfolio and the briefs, then
   stop.

## Confidentiality gate (before reading proprietary material)

An unpublished invention loses foreign novelty if it becomes public, and it
may be confidential or attorney-client privileged.

1. **Where drafts live:** write lead sheets, portfolios, and briefs only to
   this conversation's artifact or scratch directory, or to a local path the
   user names. Never write them to a shared repository, a version-controlled
   workspace, or long-term memory. Memory gets general process lessons only.
2. **Search hygiene:** never paste confidential code, spec text, or the novel
   combination into a web or patent search. Query generic problem and
   mechanism terms only, in every search scope.
3. **Sharing:** exported documents stay private to the user, who controls
   sharing and privilege markings.

## Core operating laws

1. **Protect human inventorship (`90 FR 54636`).** An AI system is a tool;
   only natural persons can be inventors.
   * *Mode A:* cite the commits, files, or docs, and name their human authors.
     A commit author is a lead on who the inventor is, not proof: the person
     who conceived the idea in a design review may not be the one who typed
     it. Mark it `{INVENTOR_CONFIRM: ...}`. Check that each author works for
     the owner; a mechanism from an external contributor, a contractor, or
     imported open-source code goes to the open questions as an ownership
     question, not to a `Pursue IDF` verdict.
   * *Mode B:* the human states the complete operative mechanism before it
     is recorded as theirs. Do not hand the user a finished mechanism to
     sign. Present the
     contradictions and the lenses, let the human make the conceptual steps,
     and record each step in the brief's conception log. Write what the agent
     did as "mapped", "asked", or "stress-tested", never as "proposed".
2. **Look for constraint collisions, not features.** Tuning a parameter,
   wiring two APIs, and applying the textbook fix are routine engineering. A
   candidate changes the structure so that improving one property stops
   costing another.
3. **Work inside the closed world first.** A mechanism built from parts the
   system already has (a part removed, a part given a second job, a conflict
   separated in time or space) is harder to reject as an obvious addition
   than one that bolts on a new subsystem.
4. **Expect most leads to die.** Record each dead lead in the kill log with
   its reason. A kill log with nothing in it means the funnel was not shown
   to reject anything.
5. **Label how each claim is held.** Every load-bearing claim in a brief
   carries `[verified: ...]`, `[reported: ...]`, `[inferred: ...]`, or
   `[assumed]`. A baseline or a standard recalled from model memory is
   `[assumed]` until the source is read. The weak labels on important claims
   become the brief's open questions.
6. **Write the kill criteria before the red-team, and red-team in a fresh
   context.** The context that found a lead is biased toward keeping it.
7. **Calibrate the pass** with the two controls of the scope gate. A known
   invention that the pass did not surface means the recall is poor, and
   "nothing else found" cannot be trusted.
8. **Stay inside the search scope** chosen at the scope gate.
9. **Stop at the portfolio and the briefs.** A full disclosure, a claim set,
   and a specification belong to `writing-patents`.

## Progressive-disclosure router (load only what the phase needs)

* **Mode A: reading code, history, and specs**
  * Load when: starting Phase 1 or 2 of a mining pass.
  * Reference:
    [Mode A codebase and spec mining](references/mode_a_codebase_and_spec_mining.md)
* **Mode B: the co-invention workshop**
  * Load when: starting Phase 1 or 2 of a forward session.
  * Reference:
    [Mode B forward ideation workshop](references/mode_b_forward_ideation_workshop.md)
* **Phase 3: premise labels, kill criteria, the five gates, search scopes,
  scores, and rank order**
  * Load when: the first lead is ready to be tested.
  * Reference:
    [Triage and uniqueness verification](references/triage_and_uniqueness.md)
* **Phase 4: portfolio and brief templates, and the linter rules**
  * Load when: writing or linting the deliverables.
  * Reference:
    [Portfolio and brief templates](references/portfolio_and_brief_templates.md)

## Stops and deliverables

* **Mode B stop:** after Phase 1 names the three to five sharpest
  contradictions, stop and run at least one interactive round with the user
  before any brief is written.
* **Mode B session log:** when a workshop ends without a brief, write
  `{project}_mode_b_session.md` (not linted): the contradictions shown, each
  proposal in the inventor's own words, what the agent mapped, asked, and
  stress-tested, and the open points. It is the conception record until a
  brief exists. When the inventor cannot complete a mechanism, record what
  they said, list the gaps as questions, give the lead `Defer`, and stop:
  never complete the mechanism for them.
* **Deliverables:**
  * `{project}_invention_portfolio.md`: scope, coverage and calibration,
    ranked candidates with scores and verdicts, the kill log, and the gaps.
  * `{slug}_invention_brief.md`: one page for each `Pursue IDF` candidate.
    Write one for a `Trade Secret` or `Defensive Publication` candidate only
    when the user asks.
* **Handoff:** after delivery, ask which briefs go to `writing-patents`, and
  stop. With no brief, say that nothing is recommended and what would reopen
  each deferred lead.

## Validation and mining commands (the only copy)

`BLOCKING` findings must be zero. Fix each `CHECK`, or explain it under the
candidate's entry in the portfolio.

```bash
# Phase 1 (Mode A): sample a directory or git repo for places to read
python3 {skill_dir}/scripts/mine_signals.py {target_path} --top 30
# Run --git twice: once since 12 months ago (what can still be filed), once
# wider for baselines. The report says when --max-commits cut the range.
python3 {skill_dir}/scripts/mine_signals.py {target_path} \
  --git --since {YYYY-MM-DD} --max-commits 200 --top 30
# First public date of a commit: the oldest release tag that contains it
git -C {target_path} tag --contains {sha} | sort -V | head -1

# Positive control: does a file that holds a known invention score at all?
python3 {skill_dir}/scripts/mine_signals.py {known_invention_file}

# Phase 4: lint the portfolio (checks each Pursue IDF brief exists and matches
# verdict) and each brief
python3 {skill_dir}/scripts/portfolio_lint.py \
  {project}_invention_portfolio.md --mode portfolio
python3 {skill_dir}/scripts/portfolio_lint.py \
  {slug}_invention_brief.md --mode brief

# Other search scopes (pass --independent on the portfolio too if it cites patents)
python3 {skill_dir}/scripts/portfolio_lint.py \
  {project}_invention_portfolio.md --mode portfolio --independent
python3 {skill_dir}/scripts/portfolio_lint.py \
  {slug}_invention_brief.md --mode brief --independent
python3 {skill_dir}/scripts/portfolio_lint.py \
  {slug}_invention_brief.md --mode brief --known-baselines-only

# Law currency, before delivering a portfolio (needs writing-patents)
python3 {writing_patents_dir}/scripts/law_currency_check.py \
  {writing_patents_dir}/references/law_currency.md \
  {writing_patents_dir}/references/law_currency_post_filing.md

# Rule catalog and unit tests (run whenever scripts/ changes)
python3 {skill_dir}/scripts/portfolio_lint.py --list-rules
python3 {skill_dir}/scripts/mine_signals_test.py
python3 {skill_dir}/scripts/portfolio_lint_test.py
```

* `mine_signals.py` matches words in source and plain-text files. Its lead
  sheet says where to start reading. Its Coverage section lists what it did
  not reach: the file cap, files skipped for size, files of a type it does
  not read (PDF, HTML, notebooks, `Makefile`), and excluded directories
  (`build`, `target`, `vendor`, `third_party`). Hidden files are not
  counted. It exits `1` when the git history scan fails, and still prints
  the file leads.
* Pass the same scope flag to the portfolio and to its briefs. The linter
  reads the portfolio's `Search scope` line and reports a flag that
  disagrees with it.
* `portfolio_lint.py` is lexical. It cannot tell whether a claim is true,
  whether the named person conceived the idea, or whether a candidate is new.

## Things that reliably go wrong here

* **A candidate is invented to fill the portfolio.** Report no candidate
  instead; the linter accepts it.
* **The lead sheet is read as coverage.** A mechanism described without the
  scanner's words gets no lead. Read the interfaces and the design docs
  whatever the scanner says, and report what was not read.
* **A comment convention or a build change tops the ranking.** A rule that
  tags every unsafe block, or a dependency bump whose message says
  "workaround", is not friction. Read before promoting.
* **The context that found the lead also red-teams it.** Use a fresh context
  with only the brief and the kill criteria.
* **A recalled baseline is stated as fact.** Label it `[assumed]`, or read
  the source when the search scope allows.
* **The history is mined before the publication boundary is known.** A
  public mirror or an old release date can settle most leads before any of
  them is read closely. Find it first.
* **Shipped code is recommended without a first-sale date.** A sale or an
  offer for sale more than a year before filing can bar a US patent even when
  the mechanism stayed confidential.
* **Public code is routed to `Trade Secret`.**
* **The commit author is taken as the inventor**, or the agent's idea is
  recorded as the inventor's.
* **The brief grows into a disclosure.** One page; detail waits for
  `writing-patents`.

## Legal rules this skill relies on

The rules cited here (`90 FR 54636`, `35 U.S.C. §§ 101, 102, 103, 271(a)`,
`37 CFR 1.56`, `MPEP §§ 2106.05(a), 2152.02(d)`) have entries in the law
currency log of `writing-patents`. `MPEP § 2106.05(a)` has no entry of its
own there (it is named inside the `§ 101` entry), and the single-actor
reading of `§ 271(a)` rests on case law (*Akamai*), which the log records
separately. Run its `law_currency_check.py` before delivering a
portfolio, and tell the user about any entry it reports as stale or
unverified. If `discovering-inventions` is installed standalone without
`writing-patents`, note in the portfolio that statutory and USPTO guidance
currency was not automatically checked and confirm current rules with patent
counsel. The emergency provisional path is then also missing: when a public
disclosure is days away, tell the user to contact patent counsel the same
day instead of routing the item.

## Composition with other skills

* **`writing-patents` (downstream):** takes a selected brief into its Stage 1
  grill and produces the seven-section disclosure or the filing package.
* **`specs-explore`:** maps system architecture, boundaries, and trade-offs
  before running a Mode B workshop.
* **A local library search skill, when one is installed (for example
  `library-search`):** checks local books, papers, standards, and manuals
  for non-patent baselines without sending queries to external web search.
  Without one, use the sources the user supplies.
* **`git log` / code-review tools and local document/PDF readers:** recover
  review threads, issue context, linked design docs, and PDF specs for Mode A
  leads; keep exported copies in the private scratch directory.

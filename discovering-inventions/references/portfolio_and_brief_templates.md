# Phase 4: Portfolio and 1-Page Brief Templates

Two file types, both plain Markdown with lists and no tables. Lint both with
`scripts/portfolio_lint.py` before showing them to the user.

## 1. Portfolio (`{project}_invention_portfolio.md`)

One to two pages for the ranked candidates; the kill log may run longer.
Every lead that was read, except the positive control (it goes on the
calibration line), appears under Ranked candidates or under Killed or
deferred candidates.

```markdown
> Technical invention-discovery portfolio for inventor and patent-team triage.
> Technical draft, not a legal, patentability, or freedom-to-operate opinion.

# Invention portfolio: {Project or Specification Name}

## Scope and firewall

* **Mode:** {Mode A (Mining) | Mode B (Forward Workshop) | Mode A then B}
* **Search scope:** {Corporate | Corporate, known baselines only | Independent}
* **Sources in scope:** {repo paths at commit, commit range, docs, specs}
* **Bar-date alerts:** {None observed | public commits, launches, papers, sales, with dates}
* **Outcome:** {N candidates recommended for an IDF | No candidate recommended: reason}

## Coverage and calibration

* **Read in full:** {files and documents}
* **Sampled through the lead sheet only:** {directories}
* **Not inspected:** {directories, documents, history ranges}
* **Lead-sheet limits:** {file cap reached or not; files skipped for size}
* **Positive control:** {known invention; where it surfaced, or "missed", or "none available: recall unmeasured"}
* **Negative control:** {known routine change; killed at Gate 1, or "not run"}
* **Red-team:** {fresh-context reviewer | same context | no survivor: advocate review of the closest kills, and its result}

## Ranked candidates

1. **{Candidate Title}** (`{slug}_invention_brief.md`)
   * **Verdict:** Pursue IDF
   * **Origin:** {Mode A (mined) | Mode B (co-invented)}
   * **Core contradiction and delta:** {A against B, and the structural move}
   * **Scores (1-5):** Novelty `{N}`, Detectability `{N}`, Commercial tie `{N}`, Readiness `{N}`
   * **Weakest premise:** {the important [inferred] or [assumed] claim}
   * **Human inventors:** {names, or an INVENTOR_CONFIRM marker}

2. **{Next Candidate Title}**
   * **Verdict:** {Trade Secret | Defensive Publication}
   * **Reason:** {why this routing}

## Killed or deferred candidates

* **{Lead Name}** — **Verdict:** Drop — **Reason:** {gate and reason} ({pointer})
* **{Lead Name}** — **Verdict:** Defer — **Reason:** {what is missing, and what would reopen it} ({pointer})

## Open exploration gaps

* {What a later pass should read, or which contradiction a workshop should take}
```

When no candidate survives, write `None.` under Ranked candidates, say why in
the Outcome line, and keep the kill log and the coverage section complete.
The pass is only as informative as those two sections.

Format rules that the linter depends on:

* Write each ranked candidate as a numbered item at the left margin, as
  shown, or as a `### 1. Title` heading. A candidate written as a bullet is
  not checked, and the linter blocks it.
* Name the brief in backticks.
* Fill every line of Scope and firewall and of Coverage and calibration.
  For a control that does not exist, write `none available` or `not run`.
* In the Corporate scopes, name the positive control by title or internal
  docket, never by a patent or application number.
* Quote a source comment that contains `TODO`, `FIXME`, or `XXX` in
  backticks or double quotes, and put literal braces in backticks.

`Defer` is a verdict only in the kill log. Leads that share one reason and
were judged the same way (for example, from the subject line alone) may share
one line, as long as each is named.

## 2. Brief (`{slug}_invention_brief.md`)

One page: at most 750 words, usually 400 to 600. Each section maps onto
Stage 1 of the patent-drafting guidance.

```markdown
> Technical invention brief for triage and handoff to patent drafting.
> Technical draft, not a legal, patentability, or freedom-to-operate opinion.

# Invention brief: {Descriptive Technical Title}

## Summary and routing

* **Verdict:** {Pursue IDF | Trade Secret | Defensive Publication}
* **Origin mode:** {Mode A (Mining) | Mode B (Forward Workshop)}
* **Problem class:** {the name the field uses for this problem, or "unnamed"}
* **Single-actor framing:** {the one entity that performs every core step}
* **Detectability:** {external channel, or why it is invisible} [{label}]
* **Public-disclosure status:** {Unpublished | Public since YYYY-MM-DD} [{label}]
* **First sale, offer, or public use:** {None | YYYY-MM-DD} [{label}]
* **Planned disclosure:** {None known | release, paper, talk, open-source push, or standards submission, with date}

## Problem and constraint collision

* **Technical context:** {the system and the boundary, one or two sentences}
* **Constraint collision:** improving {A} worsens {B} under {constraint C}.
* **Measurable failure:** {what fails today, in numbers or structure} [{label}]

## Disqualifying baselines

* **Baseline 1 ({name}):** {what it does}. **Why it fails:** {structural reason} [{label}]
* **Baseline 2 ({name}):** {what it does}. **Why it fails:** {structural reason} [{label}]

## Core mechanism and structural delta

* **Structural move:** {subtraction, task unification, separation in time, inversion, transfer, ...}
* **How it works:**
  1. {step with its structures, interfaces, and data}
  2. {step}
  3. {step}
* **Why it holds:** {how the mechanism causes the improvement; why baseline plus an obvious step fails}

## Evidence pointers

* {Mode A: path, line range, and commit hash or PR/MR; document, section, and version}
* {Mode B: the spec sections or measurements that set the contradiction}

## Human inventors and conception log

* **Attributed human inventor(s):** {names} `{INVENTOR_CONFIRM: verify who conceived this}`
* **Conception record (90 FR 54636):**
  * {Mode A: implementation evidence, conception to confirm: implemented by {author} in {commit}, authored {date}}
  * {Mode B: the inventor chose contradiction X, stated the complete mechanism Y, settled trade-off Z}

## Hostile triage scorecard

* **Kill criteria (written before the red-team):** {findings that would kill this candidate}
* **Red-team result:** {survived | weakened: how}; run by {a fresh-context reviewer | the same context}
* **Novelty (`{N}`):** {the barrier, and how it is held}
* **Detectability (`{N}`):** {the channel}
* **Commercial tie (`{N}`):** {product, platform, or standard}
* **Readiness (`{N}`):** {idea, designed, or implemented}
* **Section 101 anchor:** {the technical improvement and its cause}
* **Uniqueness check:** {scope used and what was checked}

## Design-arounds and adjacent views

* **Competitor design-arounds:** {one or two, and the variant that closes each}
* **Adjacent actor views:** {device, host, compiler, provisioning, ...}

## Open questions for patent drafting

* `{INVENTOR_CONFIRM: the important claim that is only inferred or assumed}`
* `[Open: the embodiment, edge case, or date to settle in the Stage 1 grill]`
```

Replace `[{label}]` with one of `[verified: source]`, `[reported: who]`,
`[inferred: basis]`, or `[assumed]`. Write the four scores as a digit in
backticks, as shown; the linter reads that form. An urgent candidate is
written `Pursue IDF (urgent)`. The Planned disclosure line carries the date
that the patent-drafting guidance needs for its urgent gate; ownership, NDA
status, and target territories are settled there, in the Stage 1 working
note.

## 3. Linter rules

`portfolio_lint.py --list-rules` prints the same catalog. `BLOCKING` must be
zero; fix each `CHECK` or explain it in the portfolio; `INFO` needs no
action.

Format:

* **`DISC-TODO` (BLOCKING):** a `TBD`, `TODO`, `FIXME`, or `XXX` token
  outside inline code and double quotes. Quote source comments.
* **`DISC-DUMMY-META` (BLOCKING):** a placeholder name, docket, or patent
  number (`John Doe`, `Acme Corp`, `12/345,678`).
* **`DISC-MISSING-SEC` (BLOCKING):** a required section heading is missing
  or renamed.
* **`DISC-RANKED-FORMAT` (BLOCKING):** Ranked candidates has more Verdict
  lines than numbered entries; a candidate written as a bullet is not
  checked.
* **`DISC-UNFILLED` (CHECK):** text in braces that looks like a template
  placeholder. A comma-separated list of identifiers such as `{slot,
  parity}` is read as set notation and passes; put other literal braces in
  backticks.
* **`DISC-MISSING-FIELD` (CHECK):** a brief lacks Origin mode, Problem
  class, Single-actor framing, or Detectability; or a portfolio lacks Mode,
  Search scope, Sources in scope, Outcome, Read in full, Not inspected, or
  Red-team.
* **`DISC-BRIEF-LENGTH` (CHECK):** the brief is over 750 words.
* **`DISC-FILL-SLOTS` (INFO):** count of `INVENTOR_CONFIRM`,
  `APPLICANT_FILL`, and `[Open: ...]` slots.

Firewall:

* **`DISC-CORP-FIREWALL` (BLOCKING):** a patent or application number, or a
  patent search tool, is named outside the Independent scope. Remove it. A
  bare country code and digits (a part number) counts only with a kind code
  or next to the word "patent".
* **`DISC-PROACTIVE-SEARCH` (BLOCKING):** under `--known-baselines-only`, a
  `[verified: ...]` label names a fetched or external source (a URL,
  "fetched", "online", an RFC number) and no local path. Cite the local
  copy, relabel it `[reported: who]`, or change the scope with the user.
* **`DISC-THIRD-PARTY-PATENT` (CHECK):** prose describes a third-party
  patent ("a competitor patent") without `--independent`.
* **`DISC-SCOPE-MISMATCH` (CHECK):** the portfolio's Search scope line and
  the lint flag disagree.

Triage and consistency:

* **`DISC-INVALID-VERDICT` (BLOCKING):** a Verdict is missing, is not one of
  the five values, or stands in the wrong section. A note may follow the
  value after `(`, `,`, `.`, `:`, `[`, or a dash.
* **`DISC-BRIEF-MISSING`, `DISC-VERDICT-MISMATCH` (BLOCKING):** a `Pursue
  IDF` entry has no readable brief file beside the portfolio, or the brief
  says something else.
* **`DISC-SCORE-MISMATCH` (CHECK):** a score in the portfolio entry differs
  from the brief's scorecard.
* **`DISC-SCORE-MISSING`, `DISC-GATE-SCORE`, `DISC-RANK-ORDER` (CHECK):** a
  `Pursue IDF` candidate lacks one of the four scores, scores below 3 on
  Novelty or Detectability, or is ranked out of the lowest-score order.
* **`DISC-NO-KILL-CRITERIA` (CHECK):** the scorecard lacks the kill criteria
  or the red-team result.
* **`DISC-NO-DETECTABILITY` (CHECK):** the Detectability line of a `Pursue
  IDF` brief names no external channel (wire, bus, API, shipped binary or
  image, dump, timing, format, UI or error output, standard).
* **`DISC-EMPTY-KILL-LOG`, `DISC-NO-CALIBRATION` (CHECK):** the kill log is
  empty, or the Positive control or Negative control line is missing, empty,
  or "skipped".
* **`DISC-NO-CANDIDATES` (INFO):** no candidate is ranked. This is accepted.

Inventorship and dates:

* **`DISC-NO-HUMAN-CONCEPTION` (BLOCKING):** no human inventor, no conception
  record, or wording that gives the idea to an AI system. "No AI system
  proposed ..." and "rejected the layout suggested by the assistant" pass.
* **`DISC-MISSING-BAR-DATE` (BLOCKING):** the public-disclosure or first-sale
  line is missing. An unknown date still gets a line, with an
  `INVENTOR_CONFIRM` marker and `[assumed]`.
* **`DISC-BAR-RISK` (CHECK):** a `Pursue IDF` brief gives a public-disclosure
  or sale date more than 12 months old (`YYYY-MM-DD` or `Month YYYY`). A
  date on an "Unpublished" or "None" line is ignored.
* **`DISC-TRADE-SECRET-PUBLIC` (CHECK):** a `Trade Secret` verdict on a
  mechanism whose status line says it is public.

Grounding, boundary, and substance:

* **`DISC-NO-EVIDENCE`, `DISC-EVIDENCE-UNPINNED` (CHECK):** a Mode A brief
  has no file, commit, PR/MR, or section pointer, or a pointer without a
  commit, PR/MR, version, or date.
* **`DISC-UNLABELED-PREMISE`, `DISC-NO-VERIFIED` (CHECK):** a load-bearing
  claim has no label, or no claim in a `Pursue IDF` brief is verified.
* **`DISC-PREMISE-COUNT` (INFO):** count of premise labels by kind.
* **`DISC-LEGAL-OPINION` (CHECK):** a patentability or non-infringement
  conclusion ("is patentable", "likely patentable", "should be granted",
  "does not infringe"). A sentence that leaves the question to counsel
  passes.
* **`DISC-SOL-AS-PROB` (CHECK):** the problem is framed as the absence of
  the proposed solution ("the lack of a dedicated ...").

The linter reads form, not truth. It cannot tell whether a `[verified]` label
is honest, whether the named person conceived the idea, or whether the
candidate is new.

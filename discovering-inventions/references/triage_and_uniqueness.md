# Phase 3: Triage and Uniqueness Verification

Most leads from a codebase or a workshop should not become a filing. Test
each one hard and early, so that counsel's time goes to the few that survive.
No survivor is a normal result.

## 1. Before the gates

### Label how each claim is held

A brief rests on claims: the baseline fails for this reason, the effect is
visible on that interface, the code has not shipped. Mark each one.

* **`[verified: source]`**: read in the cited source at a pinned revision, or
  fetched and read. The only label that closes a question. Write the source:
  `[verified: src/log.rs@a1b2c3d]`, `[verified: fetched RFC 9000 § 5]`.
* **`[reported: who]`**: the inventor or the user said so. Testimony, not a
  check. A search-result summary of a source that was not opened is also
  only reported: write `[reported: search summary, source not read]`. Cite
  a patent or paper found that way only with that label, and read it before
  stating how the candidate differs from it.
* **`[inferred: basis]`**: derived from other claims. Wrong when they
  are, and when the derivation is.
* **`[assumed]`**: held because nothing contradicts it. Anything recalled
  from model memory, including what a standard or a well-known library does,
  is `[assumed]` until the source is read.

Label at least these, which the linter checks: Detectability,
Public-disclosure status, First sale, offer, or public use, the measurable
failure, and every baseline. Then work the labels:

* Check now whatever is cheap and decisive: a `grep`, a commit date, the
  text of the section that a baseline claim depends on.
* Copy every important `[inferred]` or `[assumed]` claim into the brief's
  open questions. The patent-drafting guidance starts its grill there.
* A `Pursue IDF` brief with no `[verified]` claim is a guess; the linter
  reports it.

### Write the kill criteria first

Before the red-team, write for each candidate what would kill it: a named
baseline that already does the core step, an effect that turns out not to be
visible outside, a first sale before a given date, a standard that requires
the behavior. Record them in the scorecard. Criteria written after the result
is known only describe the result.

### Run the red-team in a fresh context

Order of work: run Gates 1 to 5 in the context that found the lead, draft
the brief of each survivor, then run the red-team on the draft. The red-team
repeats Gate 2 with fresh eyes; set the final scores after it reports.

Give a subagent, or a new session, only the draft brief and the kill
criteria, and ask it to kill the candidate. The context that found the lead
has read its own argument too many times. If no fresh context is available,
run the red-team in place and write `same context` in the scorecard.

When no candidate reaches the red-team, turn the reviewer around. Give a
fresh context the two or three kills that came closest to surviving, each
as its kill-log line plus the evidence pointers, with the definition of
routine engineering and the date and ownership facts of the scope gate, and
ask it to argue for keeping them. A pass that
ends empty can only be wrong in its kills. Record the result on the Red-team
line of the portfolio.

### Calibrate the funnel

* **Positive control:** a mechanism in scope that the user knows to be a
  real invention, filed or not. It must be surfaced by the pass and survive
  Gates 1 to 3. Gates 4 and 5 do not apply to it: it may have an earlier
  disclosure, and its dates may be old. Report it on the calibration line
  only ("surfaced by the word pass and the structure pass; survives Gates 1
  to 3; would stop at Gate 4 on its 2017 publication"); it is not a
  candidate and gets no kill-log entry. If it is missed or killed at Gates 1
  to 3, fix the pass before trusting the other results. In the Corporate
  scopes, name the control by its title or internal docket, never by a
  patent or application number; the linter blocks any such number.
* **Negative control:** a change known to be routine, such as a rename or a
  dependency update. It must die at Gate 1.
* Report both in the portfolio. Write "none available" when the user has no
  known invention to offer; the recall of the pass is then unmeasured.

## 2. The five gates

A candidate that fails a gate goes to the kill log with one line:

* Gate 1 or Gate 2: `Drop`. One exception: a Mode B proposal that fails
  Gate 2 only because the inventor has not yet completed the mechanism is
  `Defer`, with the gaps listed as what would reopen it.
* Gate 3: restate the candidate once (a technical cause, or one side of the
  boundary). If it still fails, `Drop`; if it fails only because the
  mechanism is not yet worked out, `Defer`.
* Gate 5 hit (an earlier internal disclosure, the same behavior in a
  standard or open source, or a blocking reference): treat the hit as a new
  baseline and repeat Gate 2 against it. The candidate keeps its Gate 4
  verdict only if it still survives; otherwise `Drop`, or `Defer` to the
  owner of the earlier disclosure.

### Gate 1: routine engineering

Drop a candidate that is only:

* **Parameter tuning:** a timeout, size, threshold, or retry count changed.
* **Glue:** fields moved between two existing formats, a wrapper, a library
  used as documented.
* **The textbook fix** for a known bug class.
* **A wish:** a desired result with no mechanism that produces it.

### Gate 2: the `35 U.S.C. § 103` red-team

1. Name the one or two closest baselines.
2. Try to build the candidate from baseline A plus a well-known technique B.
3. The candidate survives only with a concrete answer of one of these kinds:
   * *Barrier:* A's structure, or the field's own rule, breaks under B, and
     the candidate adds a specific step that gets past it.
   * *Closed-world asymmetry:* the candidate removes a part or gives a part a
     second job, and a failure mode disappears with it.
   * *Synergy:* the parts together produce a measurable effect that neither
     produces alone.

### Gate 3: `35 U.S.C. § 101` and the single actor

* **Technical improvement:** one sentence on how the mechanism improves the
  operation of the computer, hardware, protocol, storage, or network itself.
* **Cause:** the mechanism produces that improvement (`MPEP § 2106.05(a)`). A
  result with no cause in the mechanism fails.
* **Single actor:** one entity performs every core step
  (`35 U.S.C. § 271(a)`). If the first framing needs two parties, restate it
  from one side of the boundary.

### Gate 4: detectability, dates, and routing

Establish three facts, each with its label:

* **Detectability:** the channel through which use by someone else can be
  shown without their source code (packets, bus traces, a public API, a
  shipped binary, timing or power traces, a file format, a teardown,
  conformance to a standard).
* **Public disclosure:** whether the mechanism is public, and since when.
* **First sale, offer, or public use:** when it first shipped in a product
  that was sold or offered, was first used to deliver a product or service
  commercially (a mechanism behind a paid service never "ships"), or was
  first used in public.

Then recommend one verdict:

* **`Pursue IDF`:** survives Gates 1 to 3, scores at least 3 on Novelty and
  on Detectability, has a commercial or strategic tie, and has no disclosure
  or sale more than 12 months old.
* **`Trade Secret`:** valuable, not visible outside, cannot be recovered from
  shipped artifacts, and **not public**. A trade secret needs access
  controls; published code cannot be one.
* **`Defensive Publication`:** incremental or in a crowded area, yet worth
  keeping others from patenting. Publishing cannot be undone, and it ends
  the owner's own patent rights in most countries at once and in the US
  after 12 months. Say so next to the verdict.
* **`Drop`:** fails Gate 1 or 2, fails Gate 3 after one restatement, or has
  no realistic use.
* **`Defer`:** a real collision with no mechanism in the sources, or a lead
  that waits on something the pass does not have (a date, an owner, a
  workshop). A kill-log verdict only; say what would reopen the lead.

Date rules, from `35 U.S.C. § 102(a)(1)` and `(b)(1)` and `MPEP §
2152.02(d)`:

* A disclosure or sale by the inventor, or by someone who got the subject
  matter from the inventor, **within** 12 months: the US grace period is
  running, and foreign novelty may already be gone (a public disclosure
  ends it at once in most jurisdictions, including EP and CN). Mark the candidate
  urgent: write `Pursue IDF (urgent)` on the Verdict line and add the date
  to the portfolio's Bar-date alerts line.
* An independent third party's earlier public disclosure has no grace
  period, unless the inventor had publicly disclosed the same subject matter
  first (`35 U.S.C. § 102(b)(1)(B)`).
* A sale, an offer for sale, or a public disclosure **more than** 12 months
  ago: statutory-bar risk. A sale counts even when it kept the mechanism
  confidential. Recommend `Drop` or `Defensive Publication`, state the date,
  and leave the decision to counsel.
* The date is unknown: keep the verdict, write `{INVENTOR_CONFIRM: first
  sale date}` (or the missing date), label the line `[assumed]`, and make it
  the first open question.

A verdict is a recommendation. Routing a candidate to a trade secret or
dropping it is the owner's and counsel's decision; do not present a soft
assumption as a hard reason. When a strong candidate is blocked by something
the owner could decide differently, say so.

### Gate 5: uniqueness, inside the search scope

Use generic problem and mechanism terms in every search. Never paste
confidential code or text into a query.

* **Corporate (default).** This scope is wider than the corporate rule of
  the patent-drafting guidance, which records only the baselines the
  inventor already knows. Here a non-patent baseline may be looked up; the
  last paragraph of this section says how it reaches the inventor. Use the
  known-baselines scope below when the owner wants the narrower rule in both
  skills.
  * Not allowed: patent database searches, and any citation or description
    of a third-party patent or application.
  * Do: check the workspace, sibling repos, design docs, and history for an
    earlier internal disclosure of the same mechanism; check the candidate
    against public standards, RFCs, textbooks, and open source; check the
    dates.
  * Write: `Uniqueness check: Corporate scope (internal and non-patent
    baselines; patent search left to counsel)`.
* **Corporate, known baselines only** (only on the user's request).
  * Not allowed: any proactive external search.
  * Do: the internal check and the date check. List the baselines that the
    inventors or the inspected sources already name, each labeled
    `[verified: source]`, `[reported: who]`, `[inferred: basis]`, or
    `[assumed]`.
  * Write: `Uniqueness check: known baselines only (no external search)`.
    Lint with `--known-baselines-only`.
* **Independent (`--independent`).**
  * Do: split the candidate into problem, core mechanism, and neighboring
    field; search patents, papers, standards, and open source; classify the
    result as clear space, a narrow difference (state the feature that must
    stay in the main claim), or blocked.
  * Record every material reference with its identifier and the one-line
    difference. They seed the information disclosure statement
    (`37 CFR 1.56`).

When handing off a brief to the patent-drafting guidance, any fetched
non-patent baseline that the inventor reviews becomes known to the inventor
and carries into Stage 1 Related Technology and any later Information
Disclosure Statement (`37 CFR 1.56`).

## 3. Scores and rank order

Score each `Pursue IDF` candidate from 1 to 5 on four dimensions, each with
one phrase of reasoning. Write the score in backticks after the name.

* **Novelty:** 1, a baseline plus a textbook step reproduces it; 3, one
  barrier is named but held as `[inferred]`; 5, the barrier is `[verified]`
  in the baseline's own source or text.
* **Detectability:** 1, invisible outside; 3, visible with effort
  (disassembly, timing); 5, visible on a public interface or in a standard.
* **Commercial tie:** 1, no product; 3, planned; 5, shipping or required by a
  standard.
* **Readiness:** 1, an idea; 3, designed in a doc; 5, implemented and tested.

One order: rank `Pursue IDF` candidates by their **lowest** score, highest
first. A candidate is as strong as its weakest dimension, and a sum would let
a strong dimension pay for a failing one. Break ties by Novelty, then by
Readiness. List `Trade Secret` and `Defensive Publication` candidates after
them.

The scores are judgments. Do not average them, and do not report them with
more precision than the labels behind them support.

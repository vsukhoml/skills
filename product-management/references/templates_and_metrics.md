# PM Artifact Templates & Quantitative Frameworks

Copy-ready templates and quantitative guardrails. Omit inapplicable optional
sections or write `N/A` with a one-line reason.

## Contents

- [1. Four-Sentence Abstract (4SA) / One-Pager](#1-four-sentence-abstract-4sa--one-pager)
- [2. Product Concept Brief (PCB)](#2-product-concept-brief-pcb)
- [3. Product Requirements Document (PRD) & BRD Delta](#3-product-requirements-document-prd--brd-delta)
- [4. Rumelt Strategy Brief](#4-rumelt-strategy-brief)
- [5. Opportunity Sizing, Net-Value & Balanced Scorecard](#5-opportunity-sizing-net-value--balanced-scorecard)
- [6. Roadmap Trade-Offs & OKR Scoring Sheet](#6-roadmap-trade-offs--okr-scoring-sheet)
- [7. Project Check-In & Decision Log Entry](#7-project-check-in--decision-log-entry)
- [8. Launch Plan & Readiness Checklist](#8-launch-readiness-checklist)
- [9. Reverse-Launch Deprecation Plan](#9-reverse-launch-deprecation-plan)

---

<a id="1-four-sentence-abstract-4sa--one-pager"></a>
## 1. Four-Sentence Abstract (4SA) / One-Pager

1. **Problem:** Observable failure/cost today, for which named user segment.
2. **Why it matters:** Quantified user, reliability, security, or business loss
   if left unsolved.
3. **Solution:** The specific product/workflow change (plain words, zero hype).
4. **Consequence & Ask:** Expected measurable lift, main trade-off/cost, and
   exact decision needed (who decides, by when).

**One-Pager** = the 4SA expanded to at most one page by adding three lines:
the primary segment with its eligible denominator, one outcome metric
(baseline -> target, date), and one numeric kill criterion with a check date.
The PCB and PRD summaries below reuse these four sentences unchanged.

---

<a id="2-product-concept-brief-pcb"></a>
## 2. Product Concept Brief (PCB)

```markdown
# <Initiative Name> — Product Concept Brief

**Authors:** <name> | **Decision Owner:** <name, date> | **Status:** Draft

## 1. Vision & Decision Ask (4SA)
<The four sentences of §1: problem, why it matters, solution, consequence & ask.>

## 2. Customer Problem, Segment & Alternatives
- **Beachhead segment & denominator:** <1 primary segment + eligible population; who is excluded>
- **CUJs & status-quo workaround:** <step-by-step pain + manual/script/base-tool alternative>
- **Evidence:** <At least 2 source classes (interviews or observation, telemetry, ticket/bug clusters, market or search data); tag [ASSUMPTION]>

## 3. Proposed Solution & Durable Moat
- **Workflow before -> after:** <steps removed/automated + human-in-the-loop & failure UX>
- **Build vs. Buy & Durable Moat:** <why base platform, vendor/OSS, or script fails + durable vs. eroding split>
- **Explicit anti-use-cases:** <when users should NOT use this>

## 4. Expected Impact & Sizing (LOW / POINT / HIGH)
- **Outcome metrics & guardrails:** <baseline -> target by date + counter-metric>
- **Net-value & COGS check:** <setup + verification time vs. manual baseline; infra/quota cost>

## 5. Scope, Non-Goals & Trade-Offs
- **MVP in-scope vs. Non-goals:** <strict v1 boundary>
- **Trade-off:** <what work is dropped, retired, or delayed to fund this>

## 6. Resourcing, Riskiest Assumption & Kill Criteria
- **Resourcing & partner KRs:** <headcount + confirmed partner P0/P1 KR alignment>
- **Riskiest assumption & cheapest test:** <pre-build validation experiment + date>
- **Kill criteria:** <numeric stop threshold + check date + decision owner>
```

---

<a id="3-product-requirements-document-prd--brd-delta"></a>
## 3. Product Requirements Document (PRD) & BRD Delta

```markdown
# <Product / Feature Name> — PRD

**Owner:** <name / handle> | **Contributors:** <Eng, UX, data science, program management> | **Status:** Draft | **Updated:** YYYY-MM-DD
**Decision Ask:** <decision needed> | **Decider:** <name> | **By:** YYYY-MM-DD (after the test that informs it) | **Threshold:** <see the §9 kill threshold of assumption 1; state each number once, there>

## 1. Executive Summary (4SA)
<The four sentences of §1: problem, why it matters, solution, consequence & ask.>

## 2. Problem, Evidence & Why Now
<Current workflow, status-quo cost/week, >= 2 source classes, why existing alternatives fail.>

## 3. Target Segment, Denominator & Anti-Use-Cases
- **Primary beachhead:** <1 segment, sub-population, total eligible denominator>
- **Not for / Anti-use-cases:** <excluded personas + tasks better served by alternatives>

## 4. Critical User Journeys (CUJs) & Failure UX
- **Before -> After flow:** <"As a [user], I want [goal], so I [tasks]">
- **Failure & uncertainty states (mandatory):** <what user sees on error/low-confidence; no silent shared-state mutation; verification cost vs. manual redo>

## 5. Requirements (Implementation-Agnostic)
### Functional Requirements
| ID | Priority | User-Observable Capability | Linked CUJ |
| :--- | :--- | :--- | :--- |
| FR-1 | P0 | | CUJ-1 |

### Non-Functional, Trust & Compliance Requirements
<Latency/availability SLOs, COGS/resource caps, Privacy, Security, a11y, i18n, AI safety/evals.>

## 6. Explicit Non-Goals, Retirements & Trade-Offs
- **Non-goals & retirements:** <what this deliberately excludes + any legacy surface being retired>
- **Trade-off:** <what work is dropped, retired, or delayed to fund this>

## 7. Success Metrics, Instrumentation & Guardrails
| Type | Goal -> Signal | Metric | Baseline | Target & Date | Owner & Source |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Outcome | | | | | |
| Guardrail | | | | | |

## 8. Adoption, Rollout & Kill Criteria
- **First 10 users & pre-onboarding path:** <named cohort or [OPEN] with how it will be recruited, access/environment setup steps, p50/p90 Time to First Success (TTFS) target>
- **Rollout gates:** <Dogfood -> Early Access Program (EAP) / Canary -> GA numeric widening bars + rollback trigger>
- **Kill criteria:** <reference the §9 thresholds; add only the evaluation date + decision-maker>

## 9. Riskiest Assumptions, Partner Dependencies & Open Questions
| Rank | Riskiest Assumption (Value / Usability / Feasibility / Viability) | Cheapest Disconfirming Test | Kill Threshold | Check Date |
| :--- | :--- | :--- | :--- | :--- |

| Item | Category | Mitigation / Partner KR / Decision Needed | Owner | Due Date |
| :--- | :--- | :--- | :--- | :--- |
```

**Business Requirements Document (BRD) = PRD sections 1–3 and 6–9 + a
Commercial & Compliance Addendum.** Write one when the initiative involves
external monetization, enterprise contracts, regulated data, or multi-org
commercial obligations. A BRD states the business case and obligations and
leaves PRD sections 4–5 (CUJs, requirements) to the PRD that follows it; when
both would be short, keep one PRD and append the addendum as section 10. A
new segment or market gets its own Market-Entry Plan
([GTM & Market Entry, Part 6](gtm_and_market_entry.md#part-6-market-entry-plan))
instead of a longer go-to-market line here:

```markdown
## 10. Commercial & Compliance Addendum
- **Pricing, Packaging & Unit Economics:** <packaging tier, price metric, margin/COGS ceiling, billing triggers>
- **Service-Level Agreements (SLAs) & Support Tiers:** <uptime commitments, response windows, escalation paths>
- **Regulatory, Legal & Licensing Obligations:** <GDPR/SOC 2/data residency, audit trails, SPDX/OSS licensing>
- **Go-to-Market & Channel Constraints:** <ICP and disqualifiers, primary route (sales-led / inbound / partner), sales/partner enablement, migration/contract terms>
```

---

<a id="4-rumelt-strategy-brief"></a>
## 4. Rumelt Strategy Brief

1. **Diagnosis:** Single crisp root-cause statement of why current approaches
   fail for a specific user segment.
2. **Guiding Policy & Non-Goals:** Our asymmetric durable advantage and what we
   explicitly choose **not** to pursue.
3. **Beachhead Persona:** Single cross-the-chasm user segment + denominator.
4. **Proximate Outcome Metrics:** 3–5 S.M.A.R.T. outcome metrics + guardrails.
5. **Coherent Actions:** 2–4 user-capability tracks sequenced by risk,
   paired with a **Doing / Not Doing Trade-Off Table**.

---

<a id="5-opportunity-sizing-net-value--balanced-scorecard"></a>
## 5. Opportunity Sizing, Net-Value & Balanced Scorecard

- **Shared-Units Rule:** Express both Top-Down and Bottom-Up estimates in the
  **same output units** (e.g., `hours/quarter` or `$/quarter`) before checking
  for `> 3x` divergence.
- **Top-Down:** `eligible_users * segment_share * addressable_share * baseline_value_per_user * plausible_relative_lift - cannibalization`
- **Bottom-Up:** `failing_CUJ_volume * value_per_fixed_CUJ * achievable_fix_rate - cannibalization`
  *(for time-saving products: `expected_adopters * tasks_per_adopter_over_horizon * net_human_time_saved_per_task`,
  using the Net-Value Identity of `SKILL.md` principle 2)*
- **`LOW / POINT / HIGH`:** Compute each estimate three times. `LOW` sets
  every uncertain input to its conservative sourced value, `POINT` to its
  best-sourced value, and `HIGH` to its optimistic sourced value. Tag each
  input with its source or `[ASSUMPTION]`; an input with no source widens the
  range, it does not move `POINT`. Report the bottom-up range as the forecast
  and the top-down range as the reconciliation check. When most inputs have
  no source, do not report a `POINT` at all: give the gross ceiling (every
  eligible user, every task, the full manual baseline) next to the build
  cost, name the one or two inputs that decide the answer, and propose the
  test that measures them. The **staffing bar** is whatever the decider uses
  to fund work; when none is given, use payback of the build cost within
  the planning horizon and say so.
- **Net-Value Identity:** the formula and its first three notes are in
  principle 2 of `SKILL.md`.
  *(Further notes: each failure costs one manual baseline.
  `setup_and_onboarding_time` and
  `expected_tasks_over_horizon` are both per user. For a product whose value
  is not time, keep the same shape in money: value delivered minus price,
  switching cost, and the cost of failures. If
  `human_review_and_fix_time` is unmeasured, report only the break-even bound:
  "Net-positive iff review+fix < N min/task [UNMEASURED]", and list every
  other term that was assumed to reach `N`. The horizon is the planning
  period of the decision, 12 months unless stated. Compare against the best
  alternative the user really has (an existing script or the base tool), not
  only the manual baseline. A wrong result that is published or acted on
  costs more than one redo: name that harm as a guardrail, since the
  identity does not price it.)*
- **Balanced Scorecard:**
  1. **User (HEART):** CSAT, with refusal rate as its behavioral cross-check
     (*Happiness*), completed tasks per active user per week (*Engagement*),
     distinct users with a first completed task / eligible denominator &
     p50/p90 TTFS (*Adoption*), distinct retained users in `>= 3`
     of 4 weeks / eligible denominator (*Retention*), first-attempt task success
     with retries collapsed (*Task Success*).
  2. **System:** Availability/tail-latency SLOs, slice-calibrated eval accuracy,
     COGS per active user or good completion.
  3. **Business / Org:** Revenue/margin, customer retention, or delivery performance (DORA lead time and deployment frequency) /
     cycle-time / security posture lift.

---

<a id="6-roadmap-trade-offs--okr-scoring-sheet"></a>
## 6. Roadmap Trade-Offs & OKR Scoring Sheet

**Roadmap Ranking Table** (method in Stage 4 of the lifecycle playbook):

| Bet | POINT Value / Period | Confidence (`1.0 / 0.8 / 0.5 / 0.2`) & Evidence | Effort (team-weeks) | Priority = Value * Confidence / Effort | Sequencing Override |
| :--- | :--- | :--- | :--- | :--- | :--- |

**Mandatory Roadmap Trade-Off Table:**

| Doing (Bet) | Requires Dropping / Delaying | Opportunity Cost of Dropping | Reversible? |
| :--- | :--- | :--- | :--- |

**Writing OKRs (Objectives and Key Results):**
- **Objective:** one qualitative sentence naming the user or business change
  wanted this period and for whom. No number, no feature name. Keep at most
  3–5 objectives per team (a small team with one product may have one or
  two); more means nothing was prioritized.
- **Key Results (KRs):** 2–4 per objective, each written as
  `<metric> from <baseline> to <target> by <date> (source: <dashboard or
  query>; owner: <name>)`. A KR with no baseline starts as "establish the
  baseline by <date>" and is replaced once measured.
- **Label each KR** `Committed` (will be met; resourced; `1.0` expected) or
  `Aspirational` (a stretch; `0.7` is a good result). Never mix the two in
  one number: a metric carries one KR and one label.
- **Pair every growth KR with a guardrail KR** (quality, latency, trust, or
  cost) so the target cannot be hit by harming users.
- **Dependencies:** a KR that needs another team lists that team's matching
  KR; without one, cut the dependency or lower the target.
- *Example:* Objective "New engineers ship their first change without
  help." KR1 (Committed): median Time to First Success from 3.2 days to 1
  day by 30 June (source: onboarding funnel; owner: PM). KR2 (Guardrail):
  first-change revert rate stays at or below 4%.

**OKR Rules & Scoring:**
- **Shape test:** If the team can hit 1.0 while users' lives stay unchanged,
  rewrite the KR as an outcome (or subordinate a foundational delivery KR to its
  paired outcome KR).
- **Scoring (`[0.0, 1.0]`, rounded DOWN to 1 decimal, e.g. `0.69 -> 0.6`):**
  `score = (actual - baseline) / (target - baseline)`, clamped to `[0, 1]`.
  A measured result always governs; the unmeasured cap below applies only
  when there is no measurement.
  - `0.7 – 1.0` **Green** *(0.7+ = Green for aspirational OKRs; 1.0 = target for
    committed OKRs)* | `0.4 – 0.6` **Yellow** | `0.0 – 0.3` **Red**
  - **Committed KRs:** any score below `1.0` is a miss that needs a written
    explanation, whatever its color.
  - **Unmeasured-outcome cap:** A shipped feature with an unmeasured outcome
    scores at most **`0.6` (Yellow)**, never `0.7+` (Green); score it lower
    when delivery also slipped.
- **Per-KR outputs:** Score, End-of-Period Confidence (`High/Med/Low`),
  **Internal Rationale** (honest drivers, blockers, trajectory action), and
  **Stakeholder Summary**.

---

<a id="7-project-check-in--decision-log-entry"></a>
## 7. Project Check-In & Decision Log Entry

```markdown
## Check-In: <Project> (<YYYY-MM-DD> — Weekly | Monthly | Milestone Gate)
- **4-Axis Status:** Delivery: [G/Y/R] | Outcome: [G/Y/R/Unmeasured] | Discipline: [G/Y/R] | Risk: [G/Y/R]
- **Metrics vs. Original Charter Baseline:** <actual vs. target; never silently move original target>
- **Firing Drift Signals:** <none, or signal # + evidence + corrective owner>
- **Gate / Kill-Criteria Verdict:** <Go | Go with conditions | Pivot | Stop (kill criterion honored)>

### Decision Log Entry (Required Before Changing Any Target, Date, Segment, or Kill Bar)
- **Date & Decider:** <YYYY-MM-DD, name> | **Changed:** <old -> new (original target preserved)>
- **Evidence & Trade-Off:** <what new fact justified this change and what it costs>
```

---

<a id="8-launch-readiness-checklist"></a>
## 8. Launch Plan & Readiness Checklist

The **Launch Plan** says what happens and who is told; the **Readiness
Checklist** is its go/no-go gate. Deliver both for an EAP or GA launch; for a
dogfood or canary step the checklist alone is enough.

**Build the timeline backward from launch day:** place each row by counting
working days back from T-0, using the real lead time of each reviewer and
approver (the offsets in the template are placeholders). Never shorten an
approver's typical lead time to make the date fit: cut or move an asset
instead, and list the cut. Brief sales, support, and partners before anything
public. For a launch that makes public claims, fill section 4 of the checklist
from the claims readiness review
([GTM & Market Entry, Part 7](gtm_and_market_entry.md#part-7-customer-proof--claims-readiness)).

```markdown
## Launch Plan: <Product / Feature Name>
**Launch Owner:** <name> | **Launch Date:** YYYY-MM-DD | **Go/No-Go Decider:** <name>
**Scope & date confirmed by:** <named release owner, date confirmed>

### 1. Launch Tier & Goal
- **Tier:** <Silent / flag-only | Targeted (named segment) | Broad announcement> — <why this tier fits the reversal cost>
- **Launch goal & success bar:** <outcome metric, baseline -> target, read-out date>

### 2. Audiences & Communications
| Audience | What Changes for Them | Message & Call to Action | Channel | Owner | Date |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Target users | | | | | |
| Affected non-users / dependents | | | | | |
| Support, sales / partner teams | | | | | |
| Leadership & stakeholders | | | | | |

### 3. Timeline (built backward from T-0)
| When | Milestone | Approver & typical lead time | Owner |
| :--- | :--- | :--- | :--- |
| T-4 wk | Scope freeze; compliance reviews cleared; instrumentation verified | | |
| T-2 wk | Docs, support enablement, and comms drafts reviewed; public claims sent for approval | | |
| T-1 wk | Sales, support, and partners briefed (before anything public); Readiness Checklist and claims readiness go/no-go | | |
| T-0 | Ramp starts per rollout gates | | |
- **Latest date to fix a blocker:** <launch date minus the longest approval still needed>
- **If the release slips:** <which assets and announcements hold, who tells sales, support, and partners, and by when>

### 4. Post-Launch Review
- **Day 1 / Week 1:** <guardrails, rollback triggers, support volume, TTFS>
- **Week 4 read-out:** <outcome vs. success bar; continue, iterate, or roll back; decision-log entry>
```

```markdown
## Launch Readiness: <Product / Feature Name> (<Target Stage: EAP | Canary | GA>)
**Launch Owner:** <name> | **Eng Lead:** <name> | **Go/No-Go Date:** YYYY-MM-DD

### 1. Compliance, Safety & Trust Gates
- [ ] **Privacy & Security:** Threat model, data retention, and permissions signed off.
- [ ] **Legal & Licensing:** Terms, third-party/OSS licenses, and regulatory checks cleared.
- [ ] **Inclusive Design, a11y & i18n:** Accessibility checks and localization/copy verified.
- [ ] **AI Safety & Evals (if applicable):** Failure taxonomy, human–autorater agreement at or above the pre-set minimum on every slice, and Responsible AI / model-risk sign-off complete.

### 2. Telemetry, Experimentation & Guardrails
- [ ] **Instrumentation live pre-exposure:** Funnel (stages 0–6), p50/p90 TTFS, retry-collapsed success, and `human_review_and_fix_time` verified in staging/dogfood.
- [ ] **Experiment design locked:** Primary metric, MDE, guardrails, `>= 2`-week duration, sample size per arm, and SRM check configured.

### 3. Rollout, Rollback & Support Operations
- [ ] **Gated ramp plan:** `Dogfood -> Early Access / Beta (EAP) -> Canary % -> GA` with numeric widening bars at each step.
- [ ] **Independent rollback flag:** Kill-switch tested; numeric auto/manual rollback triggers agreed.
- [ ] **Ownership & support:** On-call rotation, bad-result seam owner, help docs, and release notes live; partner `P0/P1` KRs confirmed.

### 4. Public Claims & Proof (Broad or Targeted Announcements)
- [ ] **Claims match the product:** Every claim in every public and sales asset describes behavior that ships in this release; no roadmap item is presented as shipped.
- [ ] **Proof within its permission:** Every customer name, logo, quote, and number has a recorded permission status that covers where it appears.
- [ ] **Competitor statements sourced and dated;** assets not supplied for review are listed, not passed.
- [ ] **Verdict recorded:** Go / Fix first / No-go, with the latest date to fix and an owner for every blocker.
```

---

<a id="9-reverse-launch-deprecation-plan"></a>
## 9. Reverse-Launch Deprecation Plan

1. **Forward-ROI Verdict:** Retained distinct users vs. maintenance/on-call/COGS
   and replacement path.
2. **Dependent Inventory:** 100% caller/consumer list with migration dates or
   named waivers from an accountable senior leader.
3. **Migration Bridge:** Automated scripts/shims, docs, and office hours live
   before notice goes out.
4. **Reverse-Launch Schedule:** Freeze new users -> announce ->
   active migration -> **scheduled brownouts ("scream test")** -> final code/
   infra deletion + data retention and deletion obligations met.

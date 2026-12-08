# Product Management Lifecycle Playbook (Stages 1–5)

Stage-by-stage workflows, funnel diagnostics, drift checks, and anti-patterns
across product development lifecycles (PDLC), Critical User Journeys (CUJs),
platform products, and AI features.

**LNO Effort Calibration (Apply Across All Stages):**
- **Leverage (`10x` rigor):** Problem selection, beachhead segment, durable vs.
  eroding moat, metric/guardrail design, and one-way doors (public APIs, wire/
  flash formats, security/privacy architecture, pricing, deprecations).
- **Neutral (`1x` clean execution):** Routine milestone tracking, reversible UI
  copy, minor P2 prioritization.
- **Overhead (`minimize / automate`):** Boilerplate status formatting, duplicate
  trackers.

## Contents

- [Stage 1: Conception & Discovery](#stage-1-conception--discovery)
- [Stage 2: Definition & Strategy](#stage-2-definition--strategy)
- [Stage 3: Build & Launch Readiness](#stage-3-build--launch-readiness)
- [Stage 4: Growth & Driving Existing Products](#stage-4-growth--driving-existing-products)
- [Stage 5: Evolution, Pivot & Deprecation (EOL)](#stage-5-evolution-pivot--deprecation-eol)

---

<a id="stage-1-conception--discovery"></a>
## Stage 1: Conception & Discovery (0 -> 1 Idea)

**Goal:** Prove a high-severity problem exists for a specific segment and test
the riskiest assumption cheaply before committing engineering build capacity.

### Core Activities

1. **Frame user journeys & jobs without features:**
   - Write feature-agnostic CUJs: *"[User] wants to [goal], so they [task]"* in
     user words.
   - Run non-leading behavioral discovery (`>= 50%` of sessions with lapsed
     users and refusers) and test positioning against all 4 competitor classes
     (manual habit, base tool, local script, legacy surface). Load
     [Discovery & Positioning](discovery_and_positioning.md) for the cohorts,
     interview script, and 4-Alternative Matrix, and
     [Stage 0](stage0_opportunity_and_disconfirmation.md) for JTBD 4-Forces.
2. **Triangulate Opportunity Sizing (`LOW / POINT / HIGH`):**
   - Compute both **top-down** and **bottom-up** ranges in the **same output
     units** (e.g., `hours/quarter` or `$/quarter`; see
     [Templates §5](templates_and_metrics.md#5-opportunity-sizing-net-value--balanced-scorecard));
     if they diverge by `> 3x`, locate the broken assumption before pitching.
     Templates §5 defines how `LOW`, `POINT`, and `HIGH` are derived.
   - Deduct cannibalization and overlapping bets. Verify `POINT` lift clears the
     experiment Minimum Detectable Effect (MDE).
   - **Straddling-bar rule:** If `LOW` misses the staffing bar and `HIGH` clears
     it, never average them to ask for full headcount — fund a cheap assumption
     test (painted door, trace eval, concierge pilot) first.
3. **Run a Concierge MVP or Interactive Prototype:**
   - Perform the workflow manually for 3–5 charter users or build an interactive/
     prompt prototype on real sampled data to expose last-mile edge cases before
     writing production specs.

### Exit Gate & Anti-Patterns

- **Artifacts:** Four-Sentence Abstract (4SA) One-Pager or Product Concept Brief
  (PCB).
- **Anti-patterns:** Ivory-tower 6-month V1 with zero charter users; polite
  survey opinions treated as demand; TAM cited as achievable impact; rebuilding
  an eroding base-platform capability.

---

<a id="stage-2-definition--strategy"></a>
## Stage 2: Definition & Strategy (Aligning & Scoping)

**Goal:** Lock *who* we serve (and exclude), *what* outcome must change,
*non-goals*, failure UX, and instrumentation before build starts.

### Core Activities

1. **Apply Rumelt's Strategy Kernel:**
   - **Diagnosis** (root cause of current failure) + **Guiding Policy** (our
     durable lever + what we refuse to do) + **Coherent Actions** (capability
     tracks sequenced by risk, never split into "UI track / Backend track").
2. **Pin Beachhead Segment, Denominator & Anti-Use-Cases:**
   - Name **one** primary segment to cross the chasm, quantify the **eligible
     population denominator**, and list explicit **anti-use-cases**.
3. **Specify Implementation-Agnostic Requirements & Failure States:**
   - Prioritize user-observable capabilities (`P0` launch-blocking, `P1`
     fast-follow, `P2` optional) mapped to CUJs.
   - **Design the failure & verification UX:** Specify what happens when an API,
     device, or model fails or is uncertain. Never allow silent mutation of
     shared state, and keep human verification cheaper than manual execution.
   - **Clean Eng Boundary:** PRD owns *who, why, CUJs, P0–P2 scope, metrics,
     rollout/kill criteria*; Engineering Design Doc (spec-driven development
     outer loop) owns *architecture, schemas, protocols, invariants*.
4. **Lock Instrumentation & Guardrails Pre-Build:**
   - Map `Goal -> Signal -> Metric` (HEART) + counter-metrics (latency, errors,
     trust/refusal rate, COGS/compute/memory budget). Assign an instrumentation
     owner so baselines land *before* first user exposure.

### Exit Gate & Anti-Patterns

- **Artifacts:** PRD (with a BRD or its Commercial & Compliance Addendum when
  commercial or regulatory obligations apply) or Strategy Brief.
- **Anti-patterns:** No non-goals; dictating internal schemas in a PRD; "we will
  add telemetry in V1.1"; automated/AI workflows with no designed failure state.

---

<a id="stage-3-build--launch-readiness"></a>
## Stage 3: Build & Launch Readiness (1 -> N Execution)

**Goal:** Retire highest-blast-radius risks first, clear compliance/trust gates
early, and ramp behind feature flags with pre-agreed launch/rollback rules.

### Core Activities

1. **Risk-First Execution & Pre-Mortem:**
   - Fix time appetite, flex P1/P2 scope (never cut trust, security, or core
     UX craft).
   - Run a kickoff **pre-mortem**: sort failure scenarios into *Tigers* (assign
     owner + date), *Paper Tigers* (look scary, not worth action), and
     *Elephants* (real risks nobody is talking about — Shreyas Doshi).
   - **Cross-Org / Cross-Team Dependency Gate:** Never put a partner team on
     your critical path unless they hold a matching funded `P0/P1` KR; otherwise
     cut the dependency or escalate to the lowest manager both teams share
     before sprint 1.
2. **Front-Load Launch & Compliance Reviews:**
   - Start **Privacy, Security, Legal, Inclusive Design & Accessibility (a11y),
     i18n, and Support/Help Center** reviews at design sign-off, in the order
     the organization's review process requires.
3. **AI / LLM Quality & AI Safety & Governance Gates:**
   - Open-code real failure traces into a **failure taxonomy** and use binary
     pass/fail evals.
   - Prove **human–autorater agreement** per slice: score a human-labelled
     sample with the autorater, report true-positive and true-negative rates
     (or Cohen's kappa), and set the minimum for each slice before reading the
     result. Re-calibrate on any material prompt, retrieval, or model swap
     (*treat model upgrades as launches*).
   - Clear Responsible AI / model-risk sign-off and AI safety policies; hold
     safety and factuality as non-negotiable hard gates. The sign-off covers
     at least: harmful or policy-violating output rates on an adversarial set,
     performance gaps across user slices, data provenance and consent for
     training and retrieval sources, disclosure that the user is dealing with
     AI, and a human escalation path with an off-switch.
4. **Experiment & Rollout Discipline:**
   - Pre-agree primary metric, MDE, guardrails, duration (`>= 2` weeks for
     novelty), and ship/stop rules before exposure. Size each arm from the
     MDE, baseline variance, significance level, and power (commonly 80%); if
     the eligible population cannot reach that size, run a qualitative or
     staged rollout instead of an underpowered test.
   - **SRM Hard Gate:** Test the observed assignment counts against the
     planned split with a chi-square test. `p < 0.001` is a Sample Ratio
     Mismatch: the readout is not interpretable, so fix the assignment or
     logging bug and rerun before any ship decision. Hard guardrail
     regressions block launch regardless of primary metric lift.
   - Ramp in gated cohorts (`Dogfood -> Early Access / Beta (EAP) -> Canary % -> GA`)
     behind an independent rollback flag.

5. **Public Claims & Timeline:**
   - Build the launch timeline backward from launch day using each approver's
     real lead time, brief sales and support before anything public, and
     write the slip plan.
   - For a launch that makes public claims, run the
     [claims readiness review](gtm_and_market_entry.md#part-7-customer-proof--claims-readiness):
     each claim against shipped behavior, the proof ledger, and sourced
     competitor facts, ending in a go / fix first / no-go verdict.

### Exit Gate

- **Artifact:** [Launch Plan & Readiness Checklist](templates_and_metrics.md#8-launch-readiness-checklist).

---

<a id="stage-4-growth--driving-existing-products"></a>
## Stage 4: Growth & Driving Existing Products (Live Product)

**Goal:** Diagnose real adoption leaks, compound retained value, prevent
product-to-project drift, and scale platforms without tyranny or chaos.

### 1. Six-Stage Distinct-User Funnel & Retry Separation

*For a sales-led product, the funnel below reads usage after the sale. When
the problem is deals not closing, run the
[win/loss analysis](gtm_and_market_entry.md#part-5-winloss-analysis) first.*

**Intake before any check-in, funnel read, roadmap, or OKR sheet.** Ask in
one message for what the sources do not show: the eligible denominator;
distinct users at each funnel stage that is instrumented; the original
charter target and the decision log; how often one user does the task;
measured review and fix time; and, for a roadmap, the candidate bets with
effort and the team's capacity for the period. Mark each missing item
`Unmeasured` in the output and make instrumenting it a proposed action; do
not estimate it silently.

Cumulative counts only go up; measure rates of `COUNT(DISTINCT user_id)` across
the 6 funnel stages (1–6), anchored on the **Eligible Population (Denominator)**
in row 0:

| Stage | Definition | Drop-off diagnoses |
| :--- | :--- | :--- |
| **0. Eligible Population (Denominator)** | Total target users who *could* use the product | Invisible denominator check (`10/12` = product; `10/400` = pilot) |
| **1. Onboarded** | Provisioned ACLs/env/install | Pre-onboarding setup & credential walls (measure by timing a new user) |
| **2. Offered / Triggered** | Product invoked or surfaced in workflow | Discoverability gap — product is invisible at the moment of need |
| **3. Accepted** | User let the tool/feature proceed (vs. declined) | Trust or relevance deficit (**Refusal Rate** — segment by user) |
| **4. Task Completed** | Reached verified successful outcome | Mid-task product bug, UX confusion, or infra timeout |
| **5. Returned** | Completed >= 1 task in a subsequent week | Output value did not beat switching + verification cost |
| **6. Retained** | Active in >= 3 of trailing 4 weeks | Novelty wore off; failed to form a durable habit |

**Fitting the funnel to the product:**
- A stage with no data is reported as `Unmeasured`, never skipped or
  inferred from its neighbors.
- For a tool the user starts themselves, stages 2–3 collapse into "started
  a task"; say so rather than reporting a refusal rate.
- "Active" in stage 6 means completed at least one task that week, the same
  event as stage 5.
- **Tasks done less often than weekly:** the 3-of-4-weeks rule cannot be met
  by users who have fewer than three tasks in four weeks. Use a per-task
  definition instead: retained = used the product on at least `N` of the
  user's last `M` tasks (for example 3 of the last 4 releases), and set kill
  criteria in the same per-task terms.

**Mandatory Diagnostic Cuts & De-duplication:**
- **Time to First Success (TTFS):** Report **median and p90** (never mean), plus
  uninstrumented pre-onboarding setup time.
- **Separate Retries from Usage:** Collapse rapid repeat attempts on the same
  task into one attempt group -> report **First-Attempt Success Rate**,
  **Attempts per Success**, and **Abandonment Rate**, splitting *product logic*
  failures from *infra/quota* errors.
- **7 Mandatory Segment Cuts:** Never trust aggregate rates before slicing by
  *Capability, Customer Segment, Org/Team, Surface (CLI/Web/API), User Tenure,
  Access Class (for example employee, contractor, or restricted
  environment; free or paid tier), and Version*.

### 2. Roadmap Sequencing & OKR Honesty

**Step 1, rank by value per effort.** For each candidate bet compute
`priority = (POINT value per period * confidence) / effort`, using the sized
`POINT` value from Templates §5 in the units shared by all bets, effort in
team-weeks from Engineering (one person working one week; state the team
size so effort can be compared with capacity), and confidence from the
evidence behind the value estimate, not from who asked: `1.0` measured on real users, `0.8` two or more primary source
classes, `0.5` one source class, `0.2` `[ASSUMPTION]` only (a feature request from a
team or an executive is `0.2` until behavior backs it; an estimate built on
an assumed rate takes the confidence of that assumption). When delay
destroys value (a regulatory date, a contract, a closing window), rank that
bet by cost of delay divided by duration instead. Show the inputs in the
roadmap table (Templates §6); the score orders the discussion, it does not
replace judgment, and a bet with confidence `0.2` earns a validation test,
not a build slot. When no bet has a sized value, do not invent one: rank by
the sequencing overrides and the evidence, and for each other bet state the
**break-even** it needs to outrank the leader ("bet C needs about 170
retained users to match bet B"), which shows the decision without false
precision.

**Step 2, apply the sequencing overrides.** These outrank the score:
1. **Fix funnel leaks before driving top-of-funnel awareness.**
2. **Attack riskiest assumption first.**
3. **Depth (1 undeniably great workflow) before breadth (9 mediocre ones).**
4. **Retire legacy surfaces before adding new ones** (schedule migrations as
   first-class roadmap work).
5. **Protect trust/reliability over net-new features** when guardrails are red.

**OKR & Headline-Target Honesty** (how to write an Objective and its Key
Results is in [Templates §6](templates_and_metrics.md#6-roadmap-trade-offs--okr-scoring-sheet)):
- Every roadmap carries the Trade-Off Table of Templates §6.
- Before rolling up to an org-wide "hours saved / velocity" headline KR, verify
  baseline quality, measured `human_review_and_fix_time`, denominator, and
  attribution. If any is missing, the honest KR is **establishing measurement**.
- A KR whose feature shipped on time while its user outcome remains
  unmeasured is capped as the scoring rules of Templates §6 say.

### 3. Check-Ins: 4-Axis Status & 11-Signal Drift Detector

At weekly/monthly/milestone check-ins, rate **Delivery**, **Outcome**, **Product
Discipline**, and **Risk** (`Green / Yellow / Red`; Outcome may also be
`Unmeasured`). Flag **Delivery Green + Outcome Unmeasured** in the headline
as a product reverting into a project. Rate **Product Discipline** by the
drift signals (none firing Green, one or two with owners Yellow, more or any
unowned Red) and **Risk** by the top open risk (mitigated and owned Green,
owned but unmitigated Yellow, unowned or past its date Red). When outcome
metrics disagree, rate each on its own line and take the worst for the
headline. When more than three drift signals fire, lead with the three that
most change the decision and list the rest in one line.

Scan for these **11 Drift Signals** (report only firing signals with evidence +
owner):
1. **Moved goalpost:** Target, date, segment, or kill criterion changed with no
   Decision Log entry (keep measuring against original target until logged).
2. **Output-only status:** Reporting "shipped / X runs" with zero user-outcome
   delta.
3. **Dropped/redefined metric:** Charter metric vanished or changed formula.
4. **Instrumentation slipping:** Feature builds while telemetry slips to "post-GA".
5. **Bypassed gate:** Dogfood cut or launch date held despite unmet exit bars.
6. **Unevaluated kill criterion:** Check date passed or threshold tripped without
   action.
7. **Premature scope creep:** New scope added before cohort 1 succeeded, or
   added with nothing dropped.
8. **Consultancy creep:** Roadmap items named after individual requesting teams
   instead of shared platform capabilities.
9. **Zero user contact:** No interviews, dogfood reads, or bug triage this period.
10. **Segment drift:** Building for a different persona than the charter names.
11. **Ownership-seam bounce:** Bad user experiences ping-ponging between platform
    infra and domain config owners.

### 4. Mature Platforms & Live Incidents

- **Default path plus extension points:** Balance an opinionated 80% default path
  with clean plugin/API extension seams — avoiding both **Tyranny** (blocking
  legitimate needs) and **Chaos** (bespoke unmaintainable configs).
- **Live Harm Rule:** On active user harm, P0 CUJ breakage, or safety/trust
  failure, **flip the rollback flag first and diagnose second**.

---

<a id="stage-5-evolution-pivot--deprecation-eol"></a>
## Stage 5: Evolution, Pivot & Deprecation (EOL)

**Goal:** Reclaim engineering focus by pivoting or retiring low-value surfaces
cleanly — executing deprecation as a **Product Launch in Reverse** rather than
leaving a decaying "ghost ship."

### Core Activities

1. **Forward-ROI Audit (Ignore Sunk Cost):**
   - Compare forward maintenance, on-call, security patching, and opportunity
     cost against retained distinct users and realistic upside.
   - Distinguish **value failure** (no real need -> sunset) from **execution
     failure** (real need blocked by fixable latency/UX). Avoid "one more
     rewrite" on unvalidated demand.
2. **Reverse-Launch Execution:**
   - **100% Dependent Inventory:** Enumerate all callers/users via logs + code
     search; require confirmed migration dates or a waiver signed by an accountable
     senior leader
     before final turndown.
   - **Pave the Migration Bridge:** Ship automated migration scripts/adapters,
     clear diff guides, and support channels *before* starting the countdown.
   - **Scheduled Brownouts ("Scream Test"):** Run announced, short-duration
     shutoffs ahead of EOL to flush out hidden/unmonitored dependencies safely.
   - **Flip the Final Off-Switch:** Delete code, reclaim quota/machines, and
     replace docs with redirect banners.

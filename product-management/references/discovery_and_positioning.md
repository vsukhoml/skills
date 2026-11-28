# Discovery Forensics & Positioning Stress-Tests

Playbooks for extracting ground-truth demand from polite users and testing
whether a product has a durable right to exist against base tools, scripts, and
habits.

## Contents

- [Part 1: Discovery Forensics & Non-Leading Interviews](#part-1-discovery-forensics--non-leading-interviews)
- [Part 2: Positioning, Durable Moats & Anti-Use-Cases](#part-2-positioning-durable-moats--anti-use-cases)

---

<a id="part-1-discovery-forensics--non-leading-interviews"></a>
## Part 1: Discovery Forensics & Non-Leading Interviews

Polite colleagues and enterprise customers say *"that sounds useful"* and never
adopt. Discovery exists to test hypotheses against **past behavior**, never
future intent.

### 1. Frame the Decision-Changing Question First

If no interview finding could kill or redirect the plan, cancel the study. State
upfront:

```text
Decision: Whether to build <capability> for <named segment>.
Discovery question: <specific workflow unknown>.
Would change our mind: <concrete behavioral finding that kills or redirects this bet>.
```

### 2. Recruit High-Signal Cohorts (Never Happy-Users Only)

Pick **one** user segment per study so signals do not blur. Within that
segment, mix the four cohorts below and budget **>= 50%** of sessions for
cohorts 1–2:

1. **Lapsed users (highest signal):** Completed >= 1 real task, then stopped.
   Exposes value gaps, trust failures, and verification toil.
2. **Refusers / Abandoned integrators:** Were offered the tool/API or started
   onboarding/extending and quit. Exposes setup walls and contract gaps that
   never get filed as bugs.
3. **Power users:** Reveals the product's ceiling and the custom wrappers/scripts
   they still had to build on top.
4. **Eligible never-adopters:** Inside the target denominator but never tried
   it. Exposes awareness, ACL, and environment barriers.

### 3. Four-Step Interview Sequence (8–12 Questions, 30 Min)

1. **Workflow forensics (zero mention of your product):**
   - *"Walk me through the last time you did `<task>`, start to finish."*
   - *"Which step took longest or did you dread most? What was on your screen?"*
   - *"Have you or your team written any scripts, docs, or shortcuts for this?"*
     *(Strongest possible demand signal: unprompted effort spent building a
     worse version themselves.)*
2. **Friction & failure:**
   - *"What did you have to redo last time, and how did you catch the mistake?"*
3. **The real alternative:**
   - *"Last time you could have used `<product>` and didn't, what did you do
     instead?"*
   - *"If `<product>` disappeared tomorrow, what would break in your week?"*
4. **Hypothesis test (last 5 minutes only — describe workflow change, not UI):**
   - *"When was the last real instance where that change would have mattered?"*
   - *"Who else (security, TL, partner team) would have to approve using this?"*

### 4. Banned Questions vs. Behavioral Replacements

| Banned (Confirmation Trap) | Why it fails | Ask instead (Behavioral Truth) |
| :--- | :--- | :--- |
| *"Would you use X?"* | Free hypothetical politeness | *"When did you last hit this exact problem, and what did you do?"* |
| *"How much time would this save?"* | Invites flattering guesses | *"How long did the last run take? Walk me through each step."* |
| *"What features do you want?"* | Outsources PM synthesis | *"Where did you get stuck or abandon the workflow?"* |
| *"Is the AI/tool output good?"* | Abstract opinion | *"Show me what you edited or deleted in the output before shipping it."* |

> **Edit-Distance Rule:** For any AI, codegen, config, or doc-drafting feature,
> the diff between raw tool output and what the human actually committed/sent is
> the truest quality and verification-cost metric.

### 5. Discovery Synthesis Contract

Never summarize interviews one by one. Deliver:

1. **Ranked pain points** (`frequency * severity * segment reach`), citing `>= 2`
   interviews per theme (or tagged `[SINGLE-SOURCE]`).
2. **Verbatim quotes** for top 3 findings.
3. **Falsified assumptions (mandatory):** What the team believed going in that
   proved false. *(If nothing was falsified, flag likely leading questions.)*
4. **Behavioral artifacts observed:** Workaround scripts, spreadsheets, manual
   checklists, or edit-distance patterns.
5. **Decision update:** Proceed, pivot segment/scope, or stop.

---

<a id="part-2-positioning-durable-moats--anti-use-cases"></a>
## Part 2: Positioning, Durable Moats & Anti-Use-Cases

Every product — especially internal platforms and AI workflows — must
continuously re-earn its right to exist against fast-improving base models/tools
and free habits.

### 1. The Existential Question & 4-Alternative Matrix

Ask separately against all four real competitors:
> *"What does a user get from us that they provably cannot get from the
> alternative plus their own reasonable effort — and is that gap widening or
> narrowing?"*

| Competitor Class | Why users choose it | What actually beats it |
| :--- | :--- | :--- |
| **1. Incumbent manual habit** | Zero setup, predictable, zero trust risk | Only a large, repeatable net-time or error-reduction win after setup + verification |
| **2. Base general-purpose tool / LLM** | Already installed, improves for free every quarter | Proprietary domain invariants, fleet/hardware access, or state the base tool lacks |
| **3. Team-local script / bespoke hack** | Exact local fit, full author control | Zero solo maintenance burden + shared org-wide improvements |
| **4. Your own legacy surface** | Muscle memory, zero migration cost | A migration whose payback accrues to the *user*, not just the platform team |

### 2. Durable vs. Eroding Advantage Audit

Classify every claimed differentiator honestly:

- **Durable (invest build weeks here):**
  - Hard-won domain rules, security/compliance invariants, and curated schemas.
  - Physical hardware, a silicon root of trust, lab fleets, production credentials, or
    systems of record.
  - Cross-stage orchestration seams that no individual wires together alone.
  - Managed reliability (SLOs, on-call, safe rollouts, automated compliance).
- **Eroding (consume from upstream; never rebuild):**
  - Generic prompt wrappers, chat chrome, basic codegen, model routing, or
    generic auth/job-runner plumbing that base platforms are actively shipping.

Score each claimed advantage in a table:
`Claimed Advantage | Bucket [Durable/Eroding] | Evidence | Half-Life (Quarters) | 1-Week Replicable by Eng? | Switching Cost Imposed`

### 3. The Low-Floor, High-Ceiling Rule (Seymour Papert)

When building a platform or standardized workflow on top of rapidly evolving
capabilities, enforce both obligations:

1. **Raise the floor measurably:** Below-median or new users complete tasks
   faster and more safely (measured via Time to First Success (TTFS) and funnel
   conversion).
2. **Never lower the expert ceiling:** Skeptical senior engineers must get
   composable CLIs/APIs, fast paths, and escape hatches. If top engineers are
   slower inside your product than outside it, fix composability instead of
   mandating compliance.

### 4. Audience-Segmented Positioning

Never use one blended pitch. Frame the exact same evidence per audience:

| Audience | Primary concern | Winning honest argument |
| :--- | :--- | :--- |
| **Front-line users** | Finishing today's task with less toil | Concrete steps removed + low verification cost |
| **Skeptical senior experts** | Not being slowed down by a leaky wrapper | Escape hatches, scriptability, transparent failure modes, honest anti-use-cases |
| **Builders / Extenders** | Shipping domain logic without infra yak-shaving | Free auth, deployment, SLOs, compliance, and distribution |
| **Directors (Eng / PM)** | Execution risk, headcount, cross-team friction | Sourced sizing, partner KR alignment, explicit trade-offs & kill gates |
| **VPs / Executives** | Org / business-unit strategy, unit economics, durable moat | Portfolio leverage, baselined org/business lift, why base tools won't obsolete it |

### 5. Walk-in-Order Build-vs-Buy Tree & Explicit Anti-Use-Cases

For every proposed capability, stop at the first **Yes**:
1. Does the base platform/tool already do 80%+ of this? -> **Adopt directly.**
2. Is the base platform shipping it within 1–2 quarters? -> **Write a disposable
   thin shim** and budget its deletion date.
3. Does a sibling internal/partner team own this domain? -> **Integrate** (with
   a matched partner KR), never duplicate.
4. Does a maintained vendor product or open-source project do it? -> **Buy or
   adopt it** when its total cost over the planning horizon (license,
   integration, operations, exit) is below the build-and-maintain cost and the
   lock-in is acceptable (data export, license terms, a second source).
5. Does value come from our unique domain invariants or owned infra/hardware? ->
   **Build** with minimal surface area.
6. Otherwise -> **Reject as scope creep.**

**Publish Explicit Anti-Use-Cases:** Every positioning doc and PRD must state 3–5
cases where users should **not** use the product (e.g., one-off ad-hoc tasks
where setup exceeds task time, latency/footprint-critical paths outside target
bounds, or workflows fully served by the raw upstream tool). Naming when *not*
to use your product is the fastest way to earn engineering trust.

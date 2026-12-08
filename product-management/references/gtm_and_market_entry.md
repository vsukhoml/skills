# Go-to-Market, Market Entry & Commercial Evidence

Playbooks for the commercial side of a product that is sold, not only adopted:
deciding whether to enter a segment or market, who to sell to and who to turn
away, what to claim against alternatives, and what won and lost deals say about
all three.

Every numeric cutoff in this file (row counts, percentage gaps, ages) is a
**starting rule**, not a benchmark. Keep the label when you use one, replace it
with the team's own number when they have one, and tag a cutoff nobody has
agreed as `[ASSUMPTION]`. Nothing here is filled from memory: a market size,
competitor fact, customer name, price, or conversion rate that the user or a
cited source did not supply is `[OPEN: owner, date]`.

**Labels.** This file uses a few working labels; in a delivered document they
map onto the skill's two markers. `Hypothesis`, *inference*, *estimate* (with
its arithmetic), and *provisional* are all `[ASSUMPTION]` with the basis
stated. *Unknown*, *Unverified*, and a blank field are `[OPEN: owner, date]`.

**Legal boundary.** Permission wording, comparative claims about competitors,
and rules on customer references are factual inputs and structural drafts for
review by qualified legal counsel, never standalone legal advice.

## Contents

- [Part 1: Ideal Customer Profile from Outcomes](#part-1-ideal-customer-profile-from-outcomes)
- [Part 2: Segment Ranking](#part-2-segment-ranking)
- [Part 3: Positioning Statement Test](#part-3-positioning-statement-test)
- [Part 4: Competitor Fact Hygiene](#part-4-competitor-fact-hygiene)
- [Part 5: Win/Loss Analysis](#part-5-winloss-analysis)
- [Part 6: Market-Entry Plan](#part-6-market-entry-plan)
- [Part 7: Customer Proof & Claims Readiness](#part-7-customer-proof--claims-readiness)

---

<a id="part-1-ideal-customer-profile-from-outcomes"></a>
## Part 1: Ideal Customer Profile from Outcomes

The beachhead segment (Six-Check Gate, check 2) says who the product is for. The
Ideal Customer Profile (ICP) turns that into tests a seller or a growth loop can
apply to one account, and it is derived from who succeeded, not from who bought.

1. **Say what the profile rests on, first line.** With enough customer rows to
   compare groups (starting rule: `>= 20`), mark criteria `Data`. With fewer, or
   with interview findings only, mark every criterion `Hypothesis`.
2. **Split customers by outcome, not by revenue.** *Good outcome*: still active
   after a full value cycle (starting rule: `12` months) with no dispute over
   value. *Poor outcome*: churned, or active with a known problem. Leave out
   accounts too new to judge and report how many were left out.
3. **Keep an attribute only if it separates the groups.** It must be common in
   the good-outcome group and clearly rarer in the poor-outcome group (starting
   rule: `>= 60%` of good, and `>= 20` points lower in poor). Include *what they
   used before* as an attribute; it is often the strongest one.
4. **Write each criterion as a test** someone can apply from public information
   or one call: *"at least 100 people to train"*, never *"innovative culture"*.
5. **Derive disqualifiers from three sources:** an anti-use-case the buyer
   would need, a known weak spot that caused a churn or a loss, and any
   attribute shared by most of the poor-outcome group. Give the reason for each.
6. **List buying triggers** (the event that makes the purchase urgent) seen in
   `>= 3` customer accounts.
7. **Score accounts by rule:** `A` meets every criterion and has a trigger;
   `B` meets every criterion with no trigger; `C` misses exactly one criterion;
   `Out` misses two or more, or meets any disqualifier.

**Coherence check:** the eligible-population denominator in the PCB or PRD
counts only `A` and `B` accounts, and every disqualifier appears in the
anti-use-cases.

---

<a id="part-2-segment-ranking"></a>
## Part 2: Segment Ranking

1. **Segment by how they buy, not by industry label.** Keep two groups separate
   only if they differ in what triggers the purchase, who signs, or how long the
   deal takes. End with `3–6` segments.
2. **Apply the product gate before scoring.** A segment whose main need is an
   anti-use-case moves to *Not served*, with the reason, and gets no score.
3. **Score four dimensions `1–3` from the user's data:**

   | Dimension | `3` | `2` | `1` |
   | :--- | :--- | :--- | :--- |
   | **Need** | An outside party forces the purchase (regulator, the buyer's own customer) | A recurring cost the buyer already feels | Optional |
   | **Win ease** | Shortest time to close and least price pressure among the segments | In between | Longest and most pressure |
   | **Retention** | Best retention among the segments | In between | Worst |
   | **Reach** | An existing channel, partner, or event already targets it | Reachable through inbound or new spend only | No known route |

4. **A missing score is `1`, marked `unknown`, and makes the rank provisional.**
   Never infer a score from general knowledge of an industry.
5. **Show market size beside the rank but do not score it.** It is often
   unavailable, and a large segment the product cannot win is not an
   opportunity. Break ties by Retention, then Win ease.
6. **Turn the rank into an allocation:** the top segment gets first call on
   effort, the second a stated smaller share, the rest inbound-only or nothing.
   Say which.

---

<a id="part-3-positioning-statement-test"></a>
## Part 3: Positioning Statement Test

The 4-Alternative Matrix and Durable-vs-Eroding audit
([Discovery & Positioning](discovery_and_positioning.md#part-2-positioning-durable-moats--anti-use-cases))
decide whether the product has a right to exist. This test decides what to
*say* to one target, and it fails claims that the evidence does not carry.

1. **One target:** one segment and one buyer role. A statement for two targets
   is two statements.
2. **List the alternatives:** every named competitor plus the status quo.
3. **Keep a difference only if all three hold:** the product has the capability
   today (not on the roadmap); the competitor's gap rests on a sourced, dated
   fact (Part 4); and the difference does not sit on a known weak spot or an
   anti-use-case.
4. **Turn each surviving difference into a value** tied to what the buyer role
   is measured on. Drop a difference that reaches no measure. Keep at most `4`.
5. **Score each value `0–3`, one point each:** public customer proof exists
   (Part 7); it answers a recorded buying trigger; no alternative can make the
   same claim. Lead with the highest score. If the best score is `1` or lower, say the
   position is weak.
6. **Write it in a fixed form** so claims are checkable:

   > *For `<buyer role>` at `<segment>` who `<trigger or situation>`,
   > `<product>` is a `<category>` that `<lead value>`, because `<reason to
   > believe: a product fact>`. Unlike `<alternative>`, `<dated difference>`.*

7. **Name what the statement gives up** (segments and buyer types it will not
   win) and up to `3` things that would **break it** (a competitor closing the
   gap, a proof permission withdrawn, a weak spot the buyer hits first).
8. **Mark it `Hypothesis`** until at least one customer, in their own words,
   backs both the lead value and the category.
9. **When a statement already exists:** same target and lead value means keep
   it and list wording edits only; otherwise state what changed and which
   evidence changed it.

---

<a id="part-4-competitor-fact-hygiene"></a>
## Part 4: Competitor Fact Hygiene

Competitor claims are the easiest place to launder a guess into a document.

- **Nothing from memory,** even when the name is familiar. A fact with no
  source or no date goes under *Unverified* and into the open questions.
- **Classify each source:** *Own* (the competitor's published pages and docs),
  *Buyer* (call notes, lost-deal notes), *Third party* (reviews, articles).
  A newer *Own* source replaces an older one. A *Buyer* or *Third party* item
  never silently replaces an *Own* source: keep both with dates and mark them
  *Contradicted*.
- **Word each fact so its origin shows:** *"lists"*, *"per its help center"*,
  *"three prospects reported"*. Write an absence as *"not found in `<source>`"*,
  never as *"does not have"*.
- **Mark facts stale** after a set age (starting rule: `6` months since last
  checked) and list what to re-check.
- **Show every row where they are stronger.** In a side-by-side table, our
  column comes only from what the product does today, weak spots included, and
  the verdict column allows *Cannot tell* when the two sides measure different
  things.
- **A "where they win / lose" line with one source is an inference** and
  carries that label.

---

<a id="part-5-winloss-analysis"></a>
## Part 5: Win/Loss Analysis

Use for a sold product with flat or falling conversion, before changing
positioning, pricing, or the ICP. For a self-serve product, the Stage 4 funnel
is the instrument instead.

1. **Check the data before reading it.** Deal ID, outcome, and close date are
   required; without them, ask and stop. Remove duplicates and open deals. Skip
   any cut whose column is missing and say so; never fill a value.
2. **Three outcomes, not two:** *Won*, *Lost to a named competitor*, and
   *No decision*. A deal lost to the buyer's current approach is *No decision*
   with the status quo noted. It is usually the largest group and the one a
   won/lost split hides.
3. **One reason code per lost or no-decision deal:** *Product gap, Price,
   Implementation effort, Competitor strength, Timing, Status quo, Not ICP,*
   or *Unknown*. A blank or vague CRM reason is *Unknown*.
4. **Call notes outrank the CRM field.** Where they disagree, use the notes and
   count the disagreements; a high count means the CRM reasons cannot be
   trusted for any cut.
5. **Mark each deal ICP-fit or not** using Part 1. Losses outside the ICP are a
   targeting problem, not a product problem.
6. **Cut by segment, competitor, reason, ICP fit, and deal size,** in that
   order, as far as the data allows. Report counts. Show a percentage only for
   a group large enough to carry one (starting rule: `>= 20` closed deals).
7. **Pattern vs. observation:** a *pattern* has at least `3` deals (starting
   rule) and a call note behind at least one. Anything less is an
   *observation*, and its only allowed action is what data to collect next.
   State each as *"N of M deals"* with the deal IDs.
8. **Say "because" only when a buyer said it.** Otherwise the cause is an
   inference and carries that label (Six-Check Gate, check 3).
9. **Test the current story against the patterns:** for each positioning value
   and each competitor "where they win / lose" line, write *Holds*,
   *Challenged*, or *No data*, with the deals behind it.
10. **Recommend at most `5` changes,** each from a pattern, each with an owner.

---

<a id="part-6-market-entry-plan"></a>
## Part 6: Market-Entry Plan

Use for a new product, a new segment, or a new market. For one release of an
existing product, use the Launch Plan
([Templates](templates_and_metrics.md#8-launch-readiness-checklist)).

1. **Classify the plan:** new product, new segment, or new market. If it is
   more than one, plan for the one that changes most and list the others as
   open.
2. **Run the fit check before anything else.** Compare the target with the ICP
   criteria, the disqualifiers, and the anti-use-cases; for a new market add
   language, region, regulatory, and integration limits (go-to-market
   engineering requirements: privacy, licensing, SLOs, store submission). If
   the target meets a disqualifier or needs something the product does not
   do, the decision line reads **Recommend against as written**, names what
   would have to change, and the plan is still completed so the cost of entry
   is visible.
3. **Restate the positioning for this target** (Part 3) and map proof to each
   value. A value with no public proof *from this target* is a gap, and closing
   it is a task in phase 1.
4. **Pick one primary route:** sales-led, inbound/self-serve, or partner.
   Choose partner only when a partner is named. Name at most `3` channels for
   phase 1, taken from where this buyer role already gets information.
5. **Three phases, each with one exit test that can fail:**

   | Phase | Purpose | Exit test (example shape) |
   | :--- | :--- | :--- |
   | **Prepare** | Close proof gaps, pricing and packaging, enablement, compliance answers | *One approved customer reference in this segment by `<date>`* |
   | **First test** | The smallest run that can pass or fail | *`N` qualified opportunities from `M` target accounts by `<date>`* |
   | **Expand** | Scale only what the test confirmed | Starts only when the first test passed |

   A phase starts only when the previous exit test is met. A failed exit test
   is a kill or pivot decision (Core Principle 4), not a reason to extend.
6. **Targets come from the team's own baselines** with their definitions. Any
   split or backward calculation is labeled an estimate with the arithmetic
   shown. With no baseline, write `[OPEN]` and make the first-phase goal a
   *learning goal*: by a date, know the baseline under an agreed definition.
7. **Capacity check:** count the people and days available against the tasks,
   cut tasks until they fit, and **list the cuts**. List every approval the
   plan needs with its typical lead time. Confirm that sales or the partner has
   both the time and a reason to sell this beside what they already sell.

```markdown
## Market-Entry Plan: <Product> into <Segment / Market>
**Decision:** <Proceed | Proceed with conditions | Recommend against as written> — <one sentence why>
**Plan type:** <New product | New segment | New market> | **Decider:** <name> | **Decision date:** YYYY-MM-DD

### 1. Target & Fit Check
- **Segment / buyer roles / trigger:** <...>
- **Fit check:** <ICP criteria met, disqualifiers checked, product limits hit>

### 2. Positioning for This Target
<statement in the Part 3 form; `Hypothesis` if unbacked>

| Value | Proof | Permission status | Gap |
| :--- | :--- | :--- | :--- |

### 3. Route to Market
- **Primary route:** <sales-led | inbound | partner> — <reason>
- **Phase 1 channels (max 3):** <...>
- **Alternatives to expect:** <competitor or status quo, sourced and dated>

### 4. Phases
| Phase | Dates | Tasks (max 5) | Owner | Exit test |
| :--- | :--- | :--- | :--- | :--- |

### 5. Targets
| Metric (definition) | Baseline | Target | Date | Basis (measured / estimate + math) |
| :--- | :--- | :--- | :--- | :--- |

### 6. Budget, Capacity & Approvals
- **Budget:** <amount or [OPEN]> | **Capacity:** <who, how much> | **Cut to fit:** <tasks dropped>
- **Approvals:** <item, approver, typical lead time>

### 7. Risks & Kill Criteria
<max 3 risks with responses; the result that stops the plan and who is willing to stop it>
```

**Questions to put to the plan before it ships:** Why would a buyer in this
market choose this over doing nothing? Who is the first customer you can name,
and how would you reach them this month? What result would make you stop, and
is anyone actually willing to stop?

---

<a id="part-7-customer-proof--claims-readiness"></a>
## Part 7: Customer Proof & Claims Readiness

### 1. Proof Ledger

Every customer name, logo, quote, and number the product team wants to use
carries a **permission status**, recorded with who granted it, in writing, and
for which uses:

| Status | May appear in |
| :--- | :--- |
| `Public` | Any public surface (site, store listing, press, ads) |
| `Sales only` | One-to-one sales material, not published |
| `Internal only` | Internal documents |
| `Pending` | Nowhere; a request is out |
| `None` | Nowhere |

- A claim may appear only where its status allows. Approval for one item (a
  quote) does not cover the next (the logo, a number).
- A number carries its period, sample, and who measured it.
- **Never write a quote and offer it as the customer's.** Ask one question they
  can answer in their own words. Ask for the smallest item that fills the gap,
  and say plainly that declining changes nothing.
- Do not stretch old proof to cover a new release or a new segment; record the
  gap.

### 2. Claims Readiness Review (Pre-Launch)

Run on the launch plan and the full text of every public and sales asset,
alongside the Launch Readiness Checklist. Review only what was supplied, and
list assets that were *Not supplied* or *Not finished* instead of passing them.

1. **Check every claim against its source, quoting the words at fault:**
   product behavior today (no roadmap item presented as shipped); published
   company numbers; the proof ledger, for the place the asset will appear;
   competitor statements, which need a source and a date (Part 4).
2. **Check the release itself:** a named person has confirmed the scope and
   date.
3. **Check approvals against time left:** for each asset, the approver, the
   status (*Received*, *Requested*, *Not requested*), and the approver's
   typical lead time against the working days remaining.
4. **Check enablement, measurement, and fallback:** sales and support are
   briefed *before* the first public date; the launch measure has a baseline;
   a slip plan exists.
5. **Rate each finding:**
   - **Blocker:** a false claim, a claim the product cannot meet, proof used
     beyond its permission, an unannounced roadmap item, a missing required
     approval, an unconfirmed release, or a missing asset the launch cannot run
     without.
   - **Fix:** weak proof, a missing measure or fallback, a late or unbriefed
     sales or support team.
6. **Set the verdict by rule, stopping at the first that fits:**
   - **No-go:** a blocker cannot be fixed before the launch date, a required
     check cannot be run before it, or the product cannot do what the main
     message claims.
   - **Fix first:** at least one blocker or one check not yet run, all of
     which can be fixed or run before the launch date.
   - **Go:** no blockers and no unrun checks; fixes may remain, each with an
     owner.
7. **State the latest date to fix:** the launch date minus the longest approval
   still needed. Give every blocker and fix an owner and what must change; do
   not rewrite the asset unless asked.

The verdict covers facts, permissions, and timing. It does not judge whether
the strategy is right; say so in the output.

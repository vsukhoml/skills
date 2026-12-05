# Paid Campaigns

Plan paid search and paid audience campaigns so that spend can be judged, and
adjust them from exports. Platform policies, field limits, and benchmark
costs are never taken from memory. Every cutoff is a **starting rule**.

## Contents

- [Part 1: Plan](#part-1-plan)
- [Part 2: Read & Adjust](#part-2-read--adjust)
- [Part 2b: Incrementality Pause Test](#part-2b-incrementality-pause-test)
- [Part 3: Paid as the Seed for Sharing](#part-3-paid-as-the-seed-for-sharing)
- [Part 4: Template & Checklist](#part-4-template--checklist)

---

<a id="part-1-plan"></a>
## Part 1: Plan

1. **Gates first.** List each precondition as met, not met, or unknown:
   conversion tracking verified end to end; the destination page exists and
   carries the ad's claim; budget approved; channel policy allows the product
   and the claims; regulated-category review done. If any is not met, the
   plan says no spend starts until it is.
2. **Target cost per qualified result, with arithmetic.** Use the user's
   number, or derive it:

   ```text
   target_cost_per_lead = contribution_margin_per_retained_customer
                          x share_of_margin_allowed_for_acquisition
                          x lead_to_retained_customer_rate
   ```

   Label it an estimate. With any input blank, write `[target cost needed]`
   and plan a learning budget instead (Step 9).
3. **Channels:** only those the buyer role demonstrably uses. Search-intent
   channels reach people already looking; audience channels reach people who
   fit the ICP but are not looking. Say which problem the campaign solves.
4. **Audience per channel.** Search: buying problems and terms in the
   buyer's own language, with disqualifier terms excluded; volume is unknown
   unless pasted. Audience targeting: role, industry, size, and region from
   the ICP.
5. **Budget split.** If past spend exists, keep its ratio so results compare
   with history. Otherwise start weighted toward the search-intent channel
   (starting rule: `70 / 30`) and hold back a tenth of each line for tests.
6. **Required results per line** = line budget / target cost. This is what
   the line must deliver, not a forecast. A line that could deliver fewer
   than three is dropped and its money moved.
7. **At most two tests.** Each changes one thing and names its winner rule in
   advance: a fixed budget or end date per arm, then one of the three
   verdicts in Part 2 (*clear win*, *leaning*, *cannot tell yet*). Starting
   rule: no verdict below five qualified results per arm, and a *clear win*
   needs about double. If the budget cannot reach that, run one test and
   say so.
8. **Stop rules, set before launch.** *Line:* pause when spend reaches three
   times the target cost with no qualified result. *Campaign:* review when
   cost per result stays above twice the target for two consecutive weeks.
9. **No baseline? Buy information, not growth.** Cap a learning budget, state
   the questions it answers (which query group converts, what a qualified
   result costs), and set the date to decide.
10. **Before launch:** ad sets
    ([Copy, Part 2](copy_and_shareable_content.md#part-2-ad-variations)),
    destination page, tracking links, approvals with lead times.

---

<a id="part-2-read--adjust"></a>
## Part 2: Read & Adjust

1. **Check the export:** date range, columns, whether conversions are the
   agreed qualified result or a softer event. A campaign younger than the
   sales cycle is *still maturing*; draw no conclusion from it.
2. **Count before rating.** With too few results (starting rule: fewer than
   five on a line), write *too few to call* and extend or stop by the stop
   rule, not by impression.
3. **Judge on qualified, retained outcomes.** Cheap leads that sales rejects
   are a targeting problem; trace a sample of leads to their outcome.
4. **What attribution does not show:** that the channel caused the result, or
   that the customer would not have come anyway. Branded-search and
   retargeting lines mostly intercept existing demand. Where it matters,
   test with a holdout (pause in one region or audience, compare).
5. **One change at a time,** each with the number to watch and the date to
   read it. Never cut a channel on a single period, on a line that is too few
   to call, or on one still maturing.
6. **Never add first-touch and last-touch credit together,** and report a
   large *direct or unknown* share as a limit on every channel conclusion.

**Reading small numbers.** Most accounts have too few conversions per period
for decimals to mean anything.

- **Direction, not decimals:** "about double" or "about the same", never a
  percentage to one decimal on two-digit counts.
- **Compare counts of the rarer event,** not rates: a rate gap resting on 8
  against 6 conversions is no gap.
- **Three honest verdicts:** *clear win*, *leaning*, and *cannot tell yet*,
  the last with the count that would tell. No significance language on tiny
  samples.
- **Consistency substitutes for size:** the same direction across several
  independent weeks, sends, or posts is evidence even when each is small.
- **Do not stop a test early because it looks good.** Fix the sample or the
  end date before starting.
- **A change only some visitors reach** (a video, a calculator, a chat
  widget) is judged on visitors who reached the same trigger point in both
  arms, not on all traffic and not on those who clicked.
- **Know each number's quirks before reasoning from it:** ad platforms and
  analytics tools model and backfill conversions for days after the event;
  email opens are inflated by automated fetching; an average search position
  is impression-weighted, not a rank. Check the tool's documentation for the
  current behaviour, and do not call a recent period early.

---

<a id="part-2b-incrementality-pause-test"></a>
## Part 2b: Incrementality Pause Test

A platform's conversion count is a claim about credit, not about cause. Run
this before raising, resuming, or defending material spend.

**Suspect first:** campaigns on the company's own name, retargeting,
view-through conversions, and conversions that happen on the platform's own
surfaces (calls, direction requests, profile actions). These mostly count
people who were already coming.

1. **Plausibility check.** Compare the claimed conversions with the total
   from the business's own record. A channel claiming most of all leads
   invites the question of what every other channel was doing.
2. **Pick the denominator from the business's own record,** never the
   platform: orders, signups, booked demos, or answered inbound calls long
   enough to be real, split into new and returning customers where possible.
   Clean it first (staff, vendors, spam, duplicates, calls about existing
   orders), and record what was excluded.
3. **Look for a natural experiment already in the data:** a pause, a budget
   cut, a failed payment, a policy suspension. Read the denominator before
   and during it.
4. **Plan the pause in writing before pausing.** One campaign only; all else
   unchanged. Whole weeks (starting rule: at least two, four if tolerable),
   with a before-window of the same length immediately prior. Keep a change
   log for both windows: prices, hours, staffing, other campaigns, press,
   season, weather.
5. **Read new-customer measures per day, before against during.** Where
   possible, compare with the same weeks a year earlier or with an unpaused
   region to control for season.
6. **Decide and state the limits.** If the denominator did not fall, the
   campaign's claimed conversions were mostly not incremental: keep it
   paused or cut it, and recheck after a longer window. If it fell, resume;
   a recovery after resuming is the strongest confirmation. Always say what
   the test could not settle (short window, season, a slower money measure).

A channel is recorded as "works" only when its count is plausible against
the denominator and either it captures new demand with clean tracking or a
pause or holdout showed the drop.

---

<a id="part-3-paid-as-the-seed-for-sharing"></a>
## Part 3: Paid as the Seed for Sharing

Sharing seldom sustains itself, but it stretches a paid audience
([Promotion & Word of Mouth, Part 2](promotion_and_word_of_mouth.md#part-2-loop-arithmetic)).

- Boost content or a free tool that already shows a good share rate with an
  unpaid audience; do not pay to distribute a piece nobody passed on.
- The effective cost of a paid user is `paid_cost x (1 - R)` when each
  brings `R` further activated users. Use a measured `R`, not a hoped one.
- Aim the seed at the ICP, not at the cheapest reach. People outside the
  segment share to people outside the segment.

---

<a id="part-4-template--checklist"></a>
## Part 4: Template & Checklist

```markdown
## Paid Plan: <campaign> (<dates>)
**Decision:** <Run | Run as learning test | Do not start> — <why>

### 1. Gates
| Gate | Status | Owner |
| :--- | :--- | :--- |

### 2. Target Cost
<arithmetic, inputs, estimate label>

### 3. Lines
| Channel | Audience & exclusions | Budget | Test reserve | Required results | Destination |
| :--- | :--- | :--- | :--- | :--- | :--- |

### 4. Tests
| Variable changed | Arms | Winner rule | Read-out date |
| :--- | :--- | :--- | :--- |

### 5. Stop Rules
<line rule; campaign rule; who pauses>

### 6. Approvals & Open Questions
```

- [ ] No spend before gates are met.
- [ ] Target cost derives from margin and conversion, with math shown.
- [ ] Each test changes one thing; winner rule set in advance.
- [ ] Stop rules and the person who applies them are named.
- [ ] No platform limit, policy, or benchmark stated from memory.

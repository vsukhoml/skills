# Promotion, Word of Mouth & Viral Mechanics

How to choose, size, and test the mechanisms usually sold as "viral" and
"below-the-line" (BTL: promotions, sampling, events, stunts, direct and
partner channels). Every cutoff here is a **starting rule**. Research findings
are named so they can be checked; the header of each part says what they
support.

## Contents

- [Part 1: What the Evidence Says](#part-1-what-the-evidence-says)
- [Part 2: Loop Arithmetic](#part-2-loop-arithmetic)
- [Part 3: Choosing the Mechanism](#part-3-choosing-the-mechanism)
- [Part 4: Referral Program Design](#part-4-referral-program-design)
- [Part 5: Promotions, Sampling & Trade Deals](#part-5-promotions-sampling--trade-deals)
- [Part 6: Events, Stunts & Gatekeeper Channels](#part-6-events-stunts--gatekeeper-channels)
- [Part 7: High-Trust & Regulated Products](#part-7-high-trust--regulated-products)
- [Part 8: Refusals & Honest Substitutes](#part-8-refusals--honest-substitutes)
- [Part 9: Plan Template & Checklist](#part-9-plan-template--checklist)

---

<a id="part-1-what-the-evidence-says"></a>
## Part 1: What the Evidence Says

Use these as priors. Each is a published finding, not a guarantee for this
product.

| Belief | Finding | Consequence |
| :--- | :--- | :--- |
| "It will go viral" | Almost all sharing cascades die within one generation; reach mostly tracks the size of the largest single broadcast (Goel, Anderson, Hofman & Watts, *Structural Virality*) | Plan for a reproduction rate below 1 and buy or borrow the seed |
| "Find the influencers" | Large cascades depend on many easily influenced people (Watts & Dodds); seeding well-connected people did work better in one large field study, mainly because they take part more (Hinz, Skiera, Barrot & Becker) | Seed broadly among engaged, connected members of the target segment; do not pay a premium for fame |
| "Great content spreads itself" | High-arousal emotion (awe, anger, anxiety), surprise, and practical value raise sharing; low-arousal emotion (sadness) lowers it (Berger & Milkman) | Content design raises the odds; it does not replace a seed |
| "Ask users to invite friends" | Automatic, visible product activity produced more total adoption than personal invites; personal invites converted better per message and went with longer use (Aral & Walker, randomized trial) | Build sharing into use of the product; keep personal invites for depth |
| "Referrals are low quality" | Referred customers had higher margin and retention and referred more themselves (Schmitt, Skiera & Van den Bulte; Gershon & Jiang) | A referral program is worth testing when the product retains |
| "Discounts grow the brand" | Price-promotion lifts fade within weeks and the long-run effect on sales is about zero (Nijs et al.; Pauwels, Hanssens & Siddarth); frequent promotions make buyers more price sensitive (Mela, Gupta & Lehmann) | Count the post-promotion dip; do not expect lasting share from a price cut |
| "Samples are a giveaway" | Free samples showed sales effects up to a year later, varying widely by brand (Bawa & Shoemaker) | Sampling is the promotion most likely to build something |
| "Word of mouth is online" | Most word of mouth is offline and favours brands that are visible and easy to recall (Keller Fay, cited in Kotler & Keller) | Give users something to say and a reason to remember; do not only chase shares |

---

<a id="part-2-loop-arithmetic"></a>
## Part 2: Loop Arithmetic

State these numbers, or mark them `[OPEN]`, before promising growth.

- **Reproduction rate:** `R = invites (or exposures) per active user x
  conversion per invite`, counted to *activated* users, not signups.
- **Amplification of a seed when `R < 1`:** total users `≈ seed / (1 - R)`.
  `R = 0.5` doubles the seed; `R = 0.2` adds a quarter. This is the normal
  case and it is still worth having: it lowers the effective cost of every
  paid or earned user.
- **Cycle time:** how long one generation takes. With `R < 1` it does not
  change the total, only how soon it arrives, which matters for a launch
  window and for how fast a test reads out. Only with `R > 1` does a
  shorter cycle compound.
- **Measure `R` in a quiet period.** A paid spike or press hit inflates
  invites for a while.
- **Effective acquisition cost of an incentivized loop:**

  ```text
  effective_cost = ( P(reward paid) x (referrer_reward + invitee_reward)
                     + abuse_loss_per_invite )
                   / P(invitee activated AND retained past the value cycle)
  ```

  Everything is per invite. Compare the result with the contribution margin
  of a retained customer and with the cost of the next-best channel. When the
  denominator is low, scaling the loop only scales the loss.
- **A loop cannot fix retention.** If few users are still active after the
  value cycle, stop and report that instead of designing the loop.

---

<a id="part-3-choosing-the-mechanism"></a>
## Part 3: Choosing the Mechanism

**First place the product on the visibility spectrum.** Sharing built into
the product works where use naturally exposes it to non-users: collaboration
and communication tools, and anything whose output other people see. It does
not work, and should not be forced, where the product is invisible plumbing,
internal-only, or an edge its users would rather keep quiet. For those, go
straight to rows 4–6 and 8.

Walk in order and stop at the first that fits; earlier rows cost less and
last longer.

| # | Mechanism | Fits when | Design note |
| :--- | :--- | :--- | :--- |
| 1 | **Use requires a counterparty** (paying, invoicing, sharing, scheduling, signing) | The core action involves someone outside the account | Make the recipient's first experience complete without an account, then offer the account at the moment it saves them work |
| 2 | **Exportable artifact** | Users must hand a document, report, link, or file to someone else | The artifact is better than the usual PDF, carries a modest product signature, and lets the recipient do something with it (inspect, rerun, reply) |
| 3 | **Visible use** | Use can be seen by peers without embarrassing the user: an embed, a badge on output, a signature, a public page | Strongest when being seen using it reflects well on the user. Default to private for anything sensitive; a mandatory badge belongs on a free tier only and is stated in the terms |
| 4 | **Free tool or diagnostic** | A buyer has a recurring question the product's data or logic can answer in a minute | No login for the answer; one specific number; a shareable result; see the content reference |
| 5 | **Gatekeeper channel** | An advisor, agency, accountant, integrator, or admin chooses tools for many customers | Part 6 |
| 6 | **Incentivized referral** | Product retains, margin per retained customer is known, and rows 1–3 are weak | Part 4 |
| 7 | **Waitlist with queue position** | Pre-launch, and the offer itself is clearly better on price or capability | It amplifies demand that exists; it does not create it. Never fake the queue or the scarcity |
| 8 | **Promotion, sampling, event, stunt** | A specific barrier to trial, or a moment when the segment gathers | Parts 5–6 |

For each candidate write one line: the barrier it removes, the evidence that
the barrier is real, and the cheapest test.

---

<a id="part-4-referral-program-design"></a>
## Part 4: Referral Program Design

1. **Preconditions:** retention measured; contribution margin known;
   activation event defined; an attribution method that survives a shared
   link and a second device.
2. **Reward both sides.** The referrer is then giving something, not selling.
   Published research on how to split the reward between the two sides was
   not verified for this file; treat the split as a test variable.
3. **Prefer product value to cash:** fee-free volume, extra seats, a higher
   tier, credits. Real users value it, and it cannot be cashed out by people
   who never intended to use the product. Where the reward *is* the first use
   of the product, redemption and activation are the same event.
4. **Gate the reward on activation, not signup,** and where the business has
   ongoing usage, on a second milestone that a one-off transaction cannot
   reach. State the window.
5. **Cap it:** rewards per referrer per period, and total program budget.
6. **Abuse controls before launch:** self-referral, duplicate identity or
   payment instrument, device and network clustering, and reward clawback
   terms. Budget an expected abuse loss and put it in the cost formula.
7. **Size the reward from the margin:** `total reward <= share of
   contribution margin you would otherwise pay the next-best channel`, with
   the arithmetic shown.
8. **Ask at the right moment:** just after the user gets value (a milestone
   reached, a result delivered, a compliment sent to support), with one
   action and a prefilled message they can edit. A single reminder to already
   referred customers is cheap to test.
9. **Disclose.** The invitee is told the sender is rewarded. Program terms are
   one click away. Messages sent on the user's behalf follow the consent and
   messaging rules of the channel and country; check them, do not assume.
10. **Referral is not affiliate.** A referrer is a customer vouching to
    people they know, for a capped reward. An affiliate is a publisher paid
    ongoing commission to reach an audience you lack: it needs written
    terms, approved claims, disclosure in each placement, reconciliation of
    payouts against retained customers, and the same incrementality test as
    any paid channel, because affiliates readily claim buyers who were
    already on their way.
11. **Test with a holdout:** a share of eligible users is not shown the
    program. Read activated-and-retained customers per eligible user in both
    groups, plus abuse loss. A program that only relabels customers who would
    have come anyway shows no difference.

---

<a id="part-5-promotions-sampling--trade-deals"></a>
## Part 5: Promotions, Sampling & Trade Deals

**Sort the tool by what it leaves behind.**

| Builds trial or brand | Mostly moves purchases in time |
| :--- | :--- |
| Free sample or free tier of the real product; trial with full capability; a premium related to the product; an offer that carries the selling message | Price-off, generic coupon, cash rebate, sweepstake or contest unrelated to the product, trade allowance |

**Before running a price promotion, compute incremental profit, not lift:**

```text
incremental_units = units_during - baseline_units
                    - units_pulled_forward (the dip afterwards)
                    - units_bought_by_existing_customers_at_discount
incremental_profit = incremental_units x discounted_margin
                     - discount_given_to_baseline_buyers
                     - promotion_cost
```

- Read the result only after the dip window has passed (starting rule: as
  long again as the promotion ran, and at least one purchase cycle).
- Deep discounts can train buyers to wait. Field evidence on whether
  discount-acquired customers stay is mixed, so check the retention of the
  discount-acquired cohort before repeating one. Prefer a reason (launch,
  first purchase, a named occasion) and an end that is real. Prefer raising the value of the offer
  (a guarantee you can honour, setup done for them, a related extra) to
  cutting its price.
- A guarantee is priced like any promotion: expected claims times cost,
  against the extra customers it wins. Never promise an outcome the product
  does not control.
- A small or new brand may need a deal to get trial or distribution at all; a
  dominant brand mostly subsidizes buyers it already had.
- **Sampling:** give the real product to people who meet the ICP, at the
  moment of the need. Track sampled against a matched unsampled group for at
  least one purchase cycle; effects can arrive late.
- **Free trial or free tier:** the software form of sampling. The trial must
  reach the activation event unaided; if most trials never activate, fix
  onboarding before buying more trials.
- **Trade and channel deals:** resellers may buy ahead at the deal price or
  keep the margin without promoting. Pay on proof of performance (sell-out
  data, display evidence, co-marketing delivered), not on sell-in.
- **Deal platforms and marketplaces** tend to bring deal-seekers. Check
  repeat rate of the acquired cohort before a second run.
- **Loyalty mechanics:** evidence was not verified for this file. Treat any
  points or tier scheme as a test with a holdout, and count its liability.

---

<a id="part-6-events-stunts--gatekeeper-channels"></a>
## Part 6: Events, Stunts & Gatekeeper Channels

Evidence on returns from events, stunts, and experiential work was not
verified for this file. Run them as tests with a stated cost per qualified
conversation, and compare with the next-best channel.

**Small, specific, where the buyers already are.**

- **An event is mostly what happens before and after it.** *Before:* list
  the attendees who fit the ICP and book meetings in advance. *During:* aim
  for qualified conversations, and write down what each person said and the
  agreed next step. *After:* follow up within a day or two, referring to that
  conversation; people scanned but never spoken to get one light touch or
  none.
- **Score events on three tiers:** registrations and badge scans are tracked
  but never reported as success; qualified conversations, meetings, and
  opportunities are the scoreboard; cost per qualified meeting against other
  channels decides whether to repeat. Judge a recurring event on a run of
  two or three, not on the first.
- **Prefer a room of twelve to a booth of thousands** when the buyer is a
  specialist: a peer roundtable, a workshop that earns professional credit,
  a meetup of one community. Count qualified conversations and follow-ups
  that happened, not badge scans.
- **Prove it live.** A pop-up, demo day, or bring-your-own-data session where
  the buyer uses the product on their own case beats any deck.
- **A stunt needs a target and a next step.** It dramatizes one specific,
  documented pain of the status quo or an incumbent, in the place frustrated
  buyers gather, with a single destination page that carries the same claim.
  A generic brand stunt produces impressions and no pipeline.
- **Attack the practice, with facts.** A comparative claim needs a source and
  a date. Do not use another company's marks, do not pose as affiliated with
  an event you did not sponsor, and get property and permit clearance.
  Ridicule of people, as opposed to a failure they can verify, is out.
- **Direct mail and physical kits** work as a pattern-break for a named list
  of high-value accounts; cost each kit against the value of one meeting.

**Community.**

- Build it around who the members are (a role, a craft), not around the
  product, and make every touchpoint answer what the member gets.
- Start with a few dozen hand-invited members and visible activity before
  opening it; reply to everything at first.
- In other people's communities, take part under the company's name with
  useful answers long before asking for anything (Part 8).
- Measure retention and referrals of members against matched non-members,
  not member count.

**Gatekeeper channels (one-to-many).**

- Identify who standardizes tools for many customers: accountants, advisors,
  agencies, integrators, consultants, IT admins, community leaders.
- **Pay them in saved work, not kickbacks.** Give a free multi-client view,
  bulk operations, client-ready reports, training, and priority support.
  Cash commissions can conflict with their duty to clients and often must be
  disclosed; where a commission is used, it is disclosed to the end customer.
- Measure clients onboarded per active partner and their retention, not
  partners signed.

---

<a id="part-7-high-trust--regulated-products"></a>
## Part 7: High-Trust & Regulated Products

For money, health, security, legal, and similar products, trust is slow to
build and fast to lose, and users do not show the product off. Adjust:

- **Lead with mechanisms 1, 2, 4, and 5** in Part 3. Social visibility and
  humour about the user's own data are opt-in and must never expose amounts,
  counterparties, or conditions.
- **Never pay for signups alone.** Incentives attract people who want the
  incentive. Gate on verified identity plus real use, cap per person, and
  model abuse loss explicitly (Part 2).
- **Borrowed fame is a liability.** Celebrity and creator endorsements bring
  curious visitors with poor retention, and in regulated categories the
  company can be responsible for what a paid creator says. If creators are
  used: written agreement, supplied claims only, pre-approval of each post,
  clear disclosure in the post itself, archiving, and no pay-per-signup
  without an activation gate.
- **No game mechanics that push risk-taking** (streaks, confetti, urgency
  prompts on trades, bets, or borrowing).
- **Check the rules that apply, with counsel, before launch.** Examples of
  regimes that govern promotion in finance in the United States: FTC
  endorsement and review rules for everyone; FINRA communications rules for
  broker-dealers; the SEC Marketing Rule for investment advisers; state
  unfair-practice and securities laws. Other countries and other categories
  have their own. This list is a prompt to check, not a statement of current
  law.
- **Benchmarks from platform data** are strong authority-builders here; see
  the content reference for aggregation and privacy rules.

---

<a id="part-8-refusals--honest-substitutes"></a>
## Part 8: Refusals & Honest Substitutes

| Requested | Why not | Offer instead |
| :--- | :--- | :--- |
| Fake, bought, or sentiment-conditioned reviews; reviews by staff or relatives without disclosure | Deceptive; banned by rule in the US and elsewhere; disclosure does not cure a "positive review" condition | Ask every activated customer for an honest review, with any incentive disclosed and not tied to the rating |
| Posts or comments that hide company authorship; sock puppets; seeded "organic" threads | Deceptive; communities ban it and remember | Participate under the company name with useful answers; sponsor openly |
| Undisclosed paid endorsement or affiliate link | Deceptive to the audience | Same partnership with the disclosure in the post |
| Invented scarcity, countdowns that reset, fake queue positions or "N people viewing" | Deceptive urgency | Real limits (seats, cohort size, dated price) stated plainly |
| Buying followers, engagement, or installs | Fake indicators; corrupts every later measurement | Spend the same on a seed audience in the ICP |
| Auto-inviting a user's contacts, or messaging them without the user composing or approving it | Consent and anti-spam rules; burns the user's reputation | Prefilled message the user edits and sends |
| Implying affiliation with an event, body, or competitor | Misleading; trademark and passing-off risk | Run a clearly separate event nearby in time, under your own name |

---

<a id="part-9-plan-template--checklist"></a>
## Part 9: Plan Template & Checklist

```markdown
## Promotion / Loop Plan: <name>
**Decision:** <Run | Run as test only | Do not run> — <one sentence why>
**Mechanism:** <Part 3 row> | **Barrier removed:** <...> | **Owner:** <name>

### 1. Economics
- Contribution margin per retained customer: <value or [OPEN]>
- Activation event & retention window: <...>
- Cost per activated-and-retained customer, with arithmetic: <...>
- Next-best channel cost for comparison: <...>

### 2. Design
<reward and gates, or offer and dates, or event format; caps; abuse controls; disclosure wording>

### 3. Seed
<who sees it first, how many, through which owned, earned, or paid route>

### 4. Test
| Metric (definition) | Control | Baseline | Target | Read-out date | Stop if |
| :--- | :--- | :--- | :--- | :--- | :--- |

### 5. Approvals & Open Questions
<legal or compliance review, pricing owner, partner; every [ASSUMPTION] and [OPEN]>
```

Before delivering, confirm:

- [ ] Retention and margin are stated, or the plan is a learning test with a
      capped budget.
- [ ] Growth claims use `R` to activated users and the seed size, with no
      assumption that `R > 1`.
- [ ] Any incentive is gated on activation, capped, disclosed, and costed
      with abuse loss.
- [ ] A promotion's result is read after the dip, against a control.
- [ ] Nothing in Part 8 is present, and regulated-category review is named.

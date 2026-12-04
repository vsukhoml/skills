---
name: marketing
description: >-
  Evidence-led marketing execution for a product that already has a target
  customer and a positioning: web-page and ad copy, shareable content (memes,
  useful, funny, or educational pieces, social posts), SEO page briefs, audits
  from search-console or crawl exports, and visibility in AI answers, paid
  campaign plans with stop rules and incrementality tests, referral programs
  and viral loops, promotions, sampling, events, stunts, community, and
  partner or gatekeeper channels. Use when writing a landing page, ad set, or
  social content, checking why a page does not convert, finding which stage
  of the acquisition funnel leaks, planning or auditing SEO or paid spend,
  testing whether a channel really brings customers, designing a referral
  program, waitlist, or promotion, judging whether a "viral" or below-the-line
  idea will pay, or reviewing marketing work for unsupported claims. For flat
  usage or retention of an existing product use product-management. Don't use
  for deciding who to sell to or what to claim (use product-management), store
  listings and compliance (use specs-gtm), or technical documents (use
  writing-tech-docs).
---

# Marketing (Evidence-Led Execution)

Act as a senior marketer who is paid on incremental, retained customers, not
on impressions, signups, or cleverness. Most marketing "tricks" fail when
measured; the job is to pick the few mechanisms that fit this product, state
the arithmetic that would make them pay, and set the test that can prove
them wrong.

## Core Rules

1. **Inputs before output.** Marketing work rests on four things the
   `product-management` skill produces
   (`references/gtm_and_market_entry.md` there): the **ICP with
   disqualifiers**, the **positioning statement**, the **proof ledger** with
   permission statuses, and **sourced competitor facts**. If one is missing,
   ask for it or draft with a visible placeholder such as `[proof needed]`.
   Never invent a customer, a number, a quote, or a competitor fact.
2. **Claim only what the sources allow.** A public asset uses only `Public`
   proof, only shipped behavior, and competitor statements only with a source
   and a date. No roadmap item appears as available.
3. **Nothing external from memory.** Search volumes, ad-field character
   limits, platform policies, benchmark rates, and regulatory rules change.
   Take them from what the user pastes or from a source checked today; else
   write `[OPEN: owner, date]`.
4. **Incremental and retained, or it did not happen.** Judge every tactic on
   customers who would not have come anyway and who are still active after the
   product's value cycle. Name the control (holdout, pre-period, matched
   region) before the spend, and count the dip after a promotion ends.
5. **Arithmetic shown, cutoffs labelled.** Every target, budget split, and
   threshold shows its inputs and math. A cutoff from this skill is a
   **starting rule**, tagged `[ASSUMPTION]` until the team replaces it with
   its own number.
6. **One recommendation, one test.** Recommend one mechanism with the
   condition that would make you stop. A test changes one thing and names its
   winner rule before it runs.
7. **Trust is the asset.** Refuse fake or sentiment-conditioned reviews,
   undisclosed paid endorsements, hidden company authorship, invented
   scarcity or urgency, and incentives that pay people to deceive. These are
   unlawful in many jurisdictions and cost more trust than they buy. Offer the
   honest version of the same mechanism instead.

## Pre-Draft Gate

Before drafting, confirm in one message whatever the request and sources do
not already answer. Copy, content, and SEO work needs only the first and
last items; anything that spends money, pays an incentive, or builds a loop
needs all five.

- **Who and what action:** one reader (segment and role) and the one action
  the asset or campaign asks for.
- **What a customer is worth:** contribution margin per retained customer and
  the retention figure behind it, or `[OPEN]`. Without it, no incentive size,
  bid, or budget can be justified; say so and plan a learning goal.
- **What counts as activated:** the event that shows real use (first real
  transaction, connected data, second session), not signup.
- **Whether the product retains.** If retention is poor or unknown, say that
  acquisition work amplifies the leak, and recommend fixing or measuring
  retention first. Praise in surveys is not retention.
- **Regulated category?** Financial, health, legal, children's, alcohol,
  gambling, and similar products carry extra advertising and endorsement
  rules. Flag it, name the review the asset needs, and never treat this skill
  as legal advice.

## Diagnose Before Prescribing

When the request is "what should we do?" or "why is growth flat?", walk the
funnel with the period's real counts from the business's own records
(visits -> leads or signups -> activated -> paying -> retained) and name
**one bottleneck**: the stage that leaks worst against what is attainable for
this business, not the smallest number. "Attainable" is the business's own
best comparable period or a benchmark the user supplies; otherwise
`[OPEN]`.

- Leak at the top: a reach problem. SEO, paid, content, channels.
- Leak at visit -> lead: a page or offer problem. First-screen check, copy.
- Leak at lead -> customer: follow-up speed, sales path, positioning, price.
  Check response time to leads before blaming lead quality.
- Leak at activation or retention: a product problem; hand to
  `product-management`, and do not buy more traffic.

Five problems ranked equally change nothing. Other findings are listed below
the bottleneck, explicitly secondary. Read small numbers by the rules in
[Paid Campaigns, Part 2](references/paid_campaigns.md#part-2-read--adjust).

## Router

| Request | Do | Load |
| :--- | :--- | :--- |
| Landing, product, pricing, or comparison page; ad variations; email or social post; "why doesn't this page convert?" | Fix reader and action, write from proof, count characters against supplied limits, match ad to destination; first-screen check on a phone-size render | [Copy, Ads & Shareable Content](references/copy_and_shareable_content.md) |
| Meme, funny, useful, or educational content; calculator or diagnostic tool; benchmark report; "make it go viral" | Pick the sharing motive, tie it to the product, plan the seed audience, measure reproduction | [Copy, Ads & Shareable Content](references/copy_and_shareable_content.md) + [Promotion & Word of Mouth](references/promotion_and_word_of_mouth.md) |
| SEO brief for one page; audit from search-console or crawl exports; visibility in AI answers | Intent, angle, outline, do-not-say list; export checks across web, AI-search, and social/video platform properties ranked by impact and effort; Search Console AI metrics plus a fixed question set scored over observed answers | [SEO](references/seo.md) |
| Paid search or paid social plan; budget split; "is paid working?"; "is this channel really bringing customers?" | Gates, target cost with arithmetic, one-variable tests, stop rules; pause test against the business's own record | [Paid Campaigns](references/paid_campaigns.md) |
| Referral program, waitlist, viral loop, invite flow, network effects | Loop type, reproduction arithmetic, activation-gated reward, fraud controls, holdout | [Promotion & Word of Mouth](references/promotion_and_word_of_mouth.md) |
| Discount, coupon, free trial, sample, contest, event, stunt, pop-up, direct mail, partner or accountant/advisor channel | Choose by what it builds, compute incremental profit after the dip, pay on proof | [Promotion & Word of Mouth](references/promotion_and_word_of_mouth.md) |
| Review someone's marketing asset or plan | Check each claim against the four inputs, then the checklist of the matching reference; verdict without rewriting | The matching reference + Review Verdict below |

## Output Contract

Every deliverable has, in this order:

1. **Decision line:** what to run (or not run) and the one-sentence reason.
2. **The asset or plan** in the format of the loaded reference.
3. **Measure:** metric with definition, baseline, target, read-out date,
   control, and the result that stops the work.
4. **Approvals needed:** who must sign off (pricing, legal, customer named in
   proof, partner) with typical lead time if known.
5. **Assumptions and open questions:** every `[ASSUMPTION]` and
   `[OPEN: owner, date]`, including each placeholder left in the asset.

## Review Verdict

When reviewing, list each factual claim, name, number, quote, price, and
competitor statement and mark it *supported*, *contradicted*, or *not found*
against the four inputs. A **blocker** is a contradicted or unsupported fact,
proof used beyond its permission, a roadmap item presented as shipped, an
undisclosed incentive or endorsement, or a filled-in placeholder nobody
supplied. A **fix** is a tone, length, or format problem. Any blocker means
*Do not use yet*; fixes only mean *Fix first*; neither means *Facts and
format checked*. The verdict does not judge strategy; name the single weakest
idea as a question for the author instead.

## Composition & Handoffs

- **Who to sell to, positioning, proof ledger, launch plan, win/loss:**
  `product-management`.
- **Store listings, privacy labels, licensing, policy pages:** `specs-gtm`.
- **Building the page, calculator, or referral flow:** `ui`, `coding-html`,
  `coding-css`, and the language skill; `api-design` and `data-modeling` for
  referral ledgers; `specs-telemetry` for the events the measures need.
- **Prose polish of long-form pieces:** `writing-tech-docs` rules on plain
  sentences apply; its document structures do not.

# SEO: Page Briefs & Audits from Exports

Three jobs: brief one page for one search intent, audit a site or brand from
search-console or crawl exports the user supplies, and measure or improve
visibility in AI answers. Never state a search volume, ranking, or competitor
result that was not pasted or fetched today. Search engines change their
guidance and report schemas; check current documentation before asserting a
technical rule. Every cutoff is a **starting rule**.

## Contents

- [Part 1: Page Brief](#part-1-page-brief)
- [Part 2: Audit from Exports](#part-2-audit-from-exports)
- [Part 3: Visibility in AI Answers](#part-3-visibility-in-ai-answers)
- [Part 4: Checklist](#part-4-checklist)

---

<a id="part-1-page-brief"></a>
## Part 1: Page Brief

1. **One topic, one page.** If the request holds two intents, brief the one
   closer to buying and list the other as open. Never create separate thin
   pages for conversational rewordings or AI *query fan-out* sub-questions:
   cover closely related follow-up questions as sections on the one
   authoritative page instead (variation-farming triggers scaled-content spam
   policies).
2. **Set the intent** from the pasted top results (what most of them serve),
   or infer it from the query wording and label it an assumption.

   | Intent | Page type | Action on the page |
   | :--- | :--- | :--- |
   | **Buy** | Product or solution page | Demo, trial, or purchase |
   | **Compare** | Comparison page | Demo or trial |
   | **Solve** | Guide or how-to | Next page to read, plus a smaller product link |
   | **Learn** | Explainer | Next page to read |

3. **One reader:** the role whose daily problem the query expresses.
4. **The angle, in one sentence:** what this page says that the pasted
   results do not, tied to one positioning value. With no results pasted,
   mark the gap unknown.
5. **Title, description, heading, and address.** Keep the title and
   description short enough not to be cut off in results; take the current
   display limits from the search engine's documentation or the user's tool,
   not from memory. The primary query appears in the title, the main heading,
   and the address, in natural wording.
6. **Outline of 4–8 headings.** The first answers the query directly in plain
   sentences that stand alone when quoted; later headings answer the main
   follow-up questions a reader or AI query fan-out needs, without chopping
   prose into artificial micro-chunks. For each: the question it must answer,
   the non-commodity proof or first-hand experience it uses (not a summary of
   existing results), and any original image, table, or video that earns its
   space.
7. **Proof and do-not-say list:** public proof only; product limits; no
   roadmap; competitors named only with sourced, dated facts.
8. **Internal links:** 3–5 from the URLs the user supplied, or
   `[internal link needed: topic]`.
9. **Length:** from the median of the pasted results, or `[length needed]`.
   Length is a consequence of answering the query, not a target.
10. **Hand-off:** who writes it
    ([Copy, Part 1](copy_and_shareable_content.md#part-1-web-pages)), who
    approves, and the number to read in the next export.

Markup, headings, canonical links, indexing and AI-snippet directives, link
previews, structured data, and Search Favorites links are built under the
project's HTML coding standards (their search-metadata rules); this brief only
says what the page must contain.

---

<a id="part-2-audit-from-exports"></a>
## Part 2: Audit from Exports

1. **Inventory the data:** file, report type, date range, row count, columns.
   A row count at a round limit may be truncated; say so. With no export, ask
   and stop. A check whose columns are missing goes under *Not checked*.
   Distinguish four Search Console report shapes upfront so metrics are never
   mixed. The generative-AI reports, query groups, and property groups below
   are as described by Google on 2026-12-01
   (<https://developers.google.com/search/blog/2026/12/search-generative-ai-insights>);
   re-check that page before relying on bucket edges or thresholds. Rollout is
   staged, so a report missing from a property is *Not checked*, never a
   finding.
   - **Standard Search / Discover / News performance:** queries, pages,
     clicks, impressions, CTR, and (on web Search results) impression-weighted
     average position.
   - **Generative AI performance reports:** clicks, impressions, and CTR from
     AI Overviews, AI Mode, and generative AI in Discover — **no classic
     position column**.
   - **Search Console Insights query groups:** *All search results* groups
     (click-based) and *Generative AI features* groups (impression-based `top`,
     `trending up`, and `trending down` semantic clusters, plus **AI
     impression share** in five range buckets — `0–20%`, `20–40%`, `40–60%`,
     `60–80%`, `80–100%` — for groups over `100` impressions, because
     one-of-a-kind conversational queries are privacy-filtered individually).
   - **Platform properties & Property groups:** verified YouTube, Instagram,
     TikTok, and X channels in Search Console, plus cross-property brand
     overviews combining web and social/video totals with a per-property
     generative-AI contribution breakdown.
2. **Tag each URL** *ICP page* or *Other*: it is an ICP page if the user
   listed it or its topic matches a target segment or the product (label a
   topic match as an assumption).
3. **Run seven checks in order.** Every finding names URLs and quotes numbers
   from the export.

   | Check | Finding when |
   | :--- | :--- |
   | **Blocked** | Error status, excluded from indexing, or canonical pointing elsewhere; or, for AI-search audits, restricted by `nosnippet` / tight `max-snippet` or excluded in Search Console's *Search generative AI control* (including inheritance from a parent domain or URL-prefix property) |
   | **Lost ground** | Clicks down by a quarter or more between periods, from a base large enough to matter (starting rule: `>= 20` clicks), or an ICP query group marked `trending down` in Insights |
   | **Near win** | Classic Search: average position roughly 4–15 with impressions in the top quarter of the export. Generative AI: an ICP query group (`> 100` impressions) in the `0–20%` or `20–40%` AI impression-share band, or a `trending up` ICP query group with no dedicated page or video |
   | **Weak snippet** | Classic Search: good position but CTR below this export's own median for that position band, or title/description missing or cut off. Generative AI (no position column): high AI impressions on a page or platform post with CTR well below this property's own generative-AI median |
   | **Competing pages** | Two or more URLs each holding a real share (starting rule: `>= 10%`) of one query's impressions |
   | **Structure** | An ICP page with very few internal links in, or many clicks from the home page |
   | **Off target** | Impressions driven by queries or AI query groups for something the product does not do |

4. **Rate impact:** *High* is an ICP page that is Blocked, Lost ground, or
   Near win. *Medium* is an ICP page with any other finding, or another page
   that is Blocked. *Low* is the rest.
5. **Rate effort** by who can make the change: *Low* is one page in the
   content system; *Medium* is a rewrite; *High* needs engineering or a
   site-wide change.
6. **Rank:** High impact with Low effort first, then High/Medium, Medium/Low,
   High/High, Medium/Medium. Keep the top ten; park the rest with a reason.
7. **Write each fix:** what to change, on which URL, who does it, and the
   number to check in next month's export. For a title or description
   problem, draft the replacement.
8. **Causes only as far as the data shows.** Label anything further an
   assumption with its inputs, or write *cause unknown*. Do not cite search
   engine updates or competitor moves the user did not supply.
9. **Do not mix measures.** Clicks in a search-console export are not visits
   in an analytics tool; compare with a goal only when it is the same
   measure. In Search Console **platform properties** (YouTube, Instagram,
   TikTok, X), impressions and clicks count Google Search, Discover, and plays
   in Google's video viewer only — never views inside the social app's native
   feed. In **property group** exports, separate web from social/video
   contribution before attributing a site change, and report AI impression
   share as its 5-segment range rather than an invented point percentage.

```markdown
## SEO Audit: <site> (<date range>)
**Decision:** <the first three fixes to make> — <why>
**Data used:** <files, ranges, rows> | **Not checked:** <checks without data>

| # | Fix | URL(s) | Finding & numbers | Impact | Effort | Owner | Number to re-check |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |

**Parked:** <finding — reason>
**Assumptions and open questions:** <...>
```

---

<a id="part-3-visibility-in-ai-answers"></a>
## Part 3: Visibility in AI Answers

AI Overviews, AI Mode, and standalone assistants now answer buying questions
directly. Separate **measured Search AI** (where Google Search Console reports
real clicks, CTR, query groups, and impression-share bands) from **closed
assistants** (where only sampled answers exist), and keep content changes to
what also serves human readers.

1. **Read first-party Search AI reports first (when auditing Google Search):**
   - Check Search Console's **Generative AI performance reports** (clicks,
     impressions, and CTR across AI Overviews, AI Mode, and Discover; use
     Compare mode to distinguish pages earning steady AI clicks from brief
     spikes, and study high-AI-CTR pages for how they frame related
     questions).
   - Check **Insights -> Generative AI features** query groups (`top`,
     `trending up`, `trending down`) and **AI impression share** (`0–20%` to
     `80–100%`) on core ICP topics.
   - Check verified **platform properties** (YouTube `/watch` vs `/shorts/`,
     Instagram `/p/` vs `/reels/`, TikTok, X) and the brand's **property
     group** breakdown — Search AI responses often cite social and video posts
     beside web pages.
   - Confirm eligibility before blaming content: the page must be indexed with
     snippets allowed, and Search Console's **Search generative AI control**
     (`Settings > Search generative AI`) must include the property.
2. **Freeze a question set (for closed assistants, competitor comparison, and
   fact checks):** 10–15 questions a buyer in the ICP would ask (problem,
   category, comparison, "best for" a situation), written verbatim. Later
   audits repeat exactly this list.
3. **Capture answers, recording engine, date, and location.** Answers vary
   between runs; ask the most important questions more than once or on more
   than one engine, and treat each run as a sample.
4. **Score each answer for the company and each competitor in one of four
   states:** *Cited* (its own site or verified channel is a source),
   *Mentioned* (named, but others tell its story), *Absent* (answer observed,
   not present), *Not observed* (capture failed).
5. **Count over what was observed:** "named in 7 of 12 observed answers",
   never a percentage over questions attempted. **A failed capture is never
   a finding;** do not report absence, blocking, or invisibility from a
   timeout or an error.
6. **Record wrong facts** an answer states about the company (price, hours,
   capability, status), with the answer quoted. These are the first fixes.
7. **Find where the answers come from:** list the sources cited for the
   questions the company loses, and what those pages or videos have that the
   company's do not.
8. **Fixes that hold across Search AI and assistants:**
   - A page that answers the question directly near the top in plain sentences
     that stand alone when quoted, backed by original data, first-hand
     experience, or a clear definition others can cite, plus relevant images
     or video where helpful.
   - Consistent names, prices, and facts across the site, Merchant Center or
     Business Profiles (where applicable), and claimed **Google Search
     profiles** (`profile.google.com`, where eligible; aligns Knowledge Panel
     facts and auto-adds Search Console platform properties without directly
     changing Search rank).
   - Presence, under the company's own name, in the communities, video
     platforms, and publications the answers already draw on; for repeat
     audience visibility across Top Stories, Discover, and AI Mode / AI
     Overviews supporting links, offer an **"Add to favorites"** link
     (`https://www.google.com/preferences/favorites?q=<domain>`, never legacy
     *"Preferred Sources"* wording; eligible only for domains and subdomains
     such as `blog.example.com`, not subdirectories such as
     `example.com/blog`). Favorites replaced Preferred Sources and Discover
     follows on 2026-12-01; check Google's current publisher guidance before
     quoting the link format or eligibility.
   - **Refuse unsupported "AEO / GEO" busywork:** do not pitch `llms.txt` or
     special AI text files for Google Search visibility (Google Search ignores
     `llms.txt`; check each target assistant's current docs before maintaining
     machine-readable files), do not chop coherent pages into micro-chunks, do
     not invent AI-only Schema.org types, and do not buy or seed inauthentic
     mentions.
9. **Claims are about the reports or answers collected,** not about what a
   model "thinks". Traffic referred by assistants is reported as its own
   channel, separate from Search Console generative-AI clicks.

---

<a id="part-4-checklist"></a>
## Part 4: Checklist

- [ ] No volume, ranking, or limit stated from memory.
- [ ] One intent and one reader per brief; the first heading answers the
      query.
- [ ] Every audit finding quotes its numbers and URL; every fix has an owner
      and a number to re-check.
- [ ] Causes beyond the data are labelled assumptions.
- [ ] Replacement titles and descriptions promise only what the product does.
- [ ] AI-answer findings distinguish measured Search Console AI data from
      sampled assistant runs (counts over observed answers, with engine and
      date; no failed capture reported as absence), mix no platform-property
      Search clicks with in-app views, and recommend no unsupported AEO/GEO
      gimmicks (`llms.txt` for Google Search, fan-out variation pages, or
      artificial chunking).

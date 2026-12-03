# SEO: Page Briefs & Audits from Exports

Two jobs: brief one page for one search intent, and audit a site from
search-console or crawl exports the user supplies. Never state a search
volume, ranking, or competitor result that was not pasted or fetched today.
Search engines change their guidance; check current documentation before
asserting a technical rule. Every cutoff is a **starting rule**.

## Contents

- [Part 1: Page Brief](#part-1-page-brief)
- [Part 2: Audit from Exports](#part-2-audit-from-exports)
- [Part 3: Visibility in AI Answers](#part-3-visibility-in-ai-answers)
- [Part 4: Checklist](#part-4-checklist)

---

<a id="part-1-page-brief"></a>
## Part 1: Page Brief

1. **One topic, one page.** If the request holds two intents, brief the one
   closer to buying and list the other as open.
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
6. **Outline of 4–8 headings.** The first answers the query directly. For
   each: the question it must answer and the proof it uses.
7. **Proof and do-not-say list:** public proof only; product limits; no
   roadmap; competitors named only with sourced, dated facts.
8. **Internal links:** 3–5 from the URLs the user supplied, or
   `[internal link needed: topic]`.
9. **Length:** from the median of the pasted results, or `[length needed]`.
   Length is a consequence of answering the query, not a target.
10. **Hand-off:** who writes it
    ([Copy, Part 1](copy_and_shareable_content.md#part-1-web-pages)), who
    approves, and the number to read in the next export.

Markup, headings, canonical links, indexing directives, link previews, and
structured data are built under `coding-html` (its
`references/search-metadata.md`); this brief only says what the page must
contain.

---

<a id="part-2-audit-from-exports"></a>
## Part 2: Audit from Exports

1. **Inventory the data:** file, date range, row count, columns. A row count
   at a round limit may be truncated; say so. With no export, ask and stop.
   A check whose columns are missing goes under *Not checked*.
2. **Tag each URL** *ICP page* or *Other*: it is an ICP page if the user
   listed it or its topic matches a target segment or the product (label a
   topic match as an assumption).
3. **Run seven checks in order.** Every finding names URLs and quotes numbers
   from the export.

   | Check | Finding when |
   | :--- | :--- |
   | **Blocked** | Error status, excluded from indexing, or canonical pointing elsewhere |
   | **Lost ground** | Clicks down by a quarter or more between periods, from a base large enough to matter (starting rule: `>= 20` clicks) |
   | **Near win** | Average position roughly 4–15 with impressions in the top quarter of the export |
   | **Weak snippet** | Good position but click-through below this export's own median for that position band; or title or description missing or cut off |
   | **Competing pages** | Two or more URLs each holding a real share (starting rule: `>= 10%`) of one query's impressions |
   | **Structure** | An ICP page with very few internal links in, or many clicks from the home page |
   | **Off target** | Impressions driven by queries for something the product does not do |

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
   measure.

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

Assistants and answer engines now answer buying questions directly. How they
choose sources changes often and is poorly documented, so this part fixes
how to **measure**, and keeps advice on influencing answers to what also
serves human readers.

1. **Freeze a question set:** 10–15 questions a buyer in the ICP would ask
   (problem, category, comparison, "best for" a situation), written verbatim.
   Later audits repeat exactly this list.
2. **Capture answers, recording engine, date, and location.** Answers vary
   between runs; ask the most important questions more than once or on more
   than one engine, and treat each run as a sample.
3. **Score each answer for the company and each competitor in one of four
   states:** *Cited* (its own site is a source), *Mentioned* (named, but
   others tell its story), *Absent* (answer observed, not present), *Not
   observed* (capture failed).
4. **Count over what was observed:** "named in 7 of 12 observed answers",
   never a percentage over questions attempted. **A failed capture is never
   a finding;** do not report absence, blocking, or invisibility from a
   timeout or an error.
5. **Record wrong facts** an answer states about the company (price, hours,
   capability, status), with the answer quoted. These are the first fixes.
6. **Find where the answers come from:** list the sources cited for the
   questions the company loses, and what those pages have that the company's
   do not.
7. **Fixes that hold regardless of engine:** a page that answers the question
   directly near the top, in plain sentences that stand alone when quoted;
   original data or a clear definition others can cite; consistent names,
   prices, and facts across the site, listings, and profiles; and presence,
   under the company's own name, in the communities and publications the
   answers already draw on. Crawler access and machine-readable files are
   checked against each engine's current documentation, not assumed.
8. **Claims are about the answers collected,** not about what a model
   "thinks". Traffic referred by assistants is reported as its own channel.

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
- [ ] AI-answer findings are counts over observed answers, with engine and
      date; no failed capture is reported as absence.

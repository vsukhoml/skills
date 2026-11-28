# Stage 0 (-1 -> 0): Opportunity Sensing, Mind-Hacking & Disconfirmation

Playbook for discovering demanded product ideas before a concept exists,
bypassing human rationalization to uncover latent needs, and systematically
trying to falsify your idea before writing a spec.

## Contents

- [1. Where Demanded Product Ideas Live (Six Pain Mines)](#1-where-demanded-product-ideas-live-six-pain-mines)
- [2. "Hacking the Mind" to Uncover Latent Need](#2-hacking-the-mind-to-uncover-latent-need)
- [3. Systematically Hunting Disconfirming Evidence](#3-systematically-hunting-disconfirming-evidence)

---

<a id="1-where-demanded-product-ideas-live-six-pain-mines"></a>
## 1. Where Demanded Product Ideas Live (Six Pain Mines)

Avoid blank-whiteboard brainstorming, which mostly yields **"tarpit ideas"**
(ideas that sound plausible on paper, hiding a structural wall that killed prior
teams). Mine observable friction combined with a **"Why Now?"** inflection:

| Pain Mine | What Signal Proves Real Demand | Public & Internal Sources |
| :--- | :--- | :--- |
| **1. Search Intent & Rising Co-Searches** | Unfiltered private intent: `"how to automate..."`, `"alternative to X"`, `"X to Y converter"`, rising YoY co-searches, and high commercial CPC (buyers already pay to solve it). | **Public:** Google Trends (`trends.google.com`), Search Autocomplete / *People Also Ask*, Ads Keyword Planner. *(Privacy rule: use strictly aggregated k-anonymous tools — never raw individual user logs.)* |
| **2. Spreadsheet & Glue-Script Graveyards** | Repeated CSV exports, manual trackers, cron jobs, or 300-line Python/Bash wrappers around official tools ("unbundling Excel/Bash"). Users already spent effort building a worse version. | **Public:** GitHub wrappers/issues, Notion/Airtable templates.<br>**Internal:** code search (e.g., repo grep, GitHub, Sourcegraph) for `WORKAROUND`, `HACK`, wrapper scripts around CLIs, and shared spreadsheets tracking operational state by hand. |
| **3. 2- and 3-Star Reviews (Skip 1★ & 5★)** | 5★ is generic praise; 1★ is outage/billing anger. **2–3★ reviews** reveal the exact wedge: *"We rely on X daily, EXCEPT we still have to..."* | **Public:** G2, Capterra, Reddit, HN, Play/App/Chrome Web Store 2–3★ filters. |
| **4. Payroll & Support Toil** | Companies or teams spending human headcount on repetitive cognitive glue (agencies, freelance gigs, 10-person on-call rotations babysitting releases). Budget already exists as labor spend. | Job descriptions, Upwork/Fiverr categories, internal on-call toil and ticket-volume dashboards. |
| **5. Shadow IT & Policy Bypass** | Users risking security/compliance pushback (unapproved tools, shared credentials, `--no-verify` bypass flags). Friction is acute enough to override fear. | Exception/waiver queues, linter and pre-merge check bypass rates, security consult logs. |
| **6. Structural Inflections ("Why Now?")** | A recent shift (new hardware capability such as a silicon root of trust, a regulatory mandate such as the EU Cyber Resilience Act, the Digital Markets Act, or a post-quantum cryptography migration deadline, or a model cost/latency cliff) that makes an old "impossible" problem newly viable. | Standards bodies, regulatory timelines, hardware/model capability benchmarks. |

> **Articulated vs. Habituated Pain Boundary:** Search data only surfaces
> **articulated pain** — problems users have words for and believe can be solved.
> When users are habituated to a 20-minute daily tax, they never search for a
> fix; combine Search mining with live behavioral observation (Section 2).

---

<a id="2-hacking-the-mind-to-uncover-latent-need"></a>
## 2. "Hacking the Mind" to Uncover Latent Need

Direct questions (*"What do you need?"*) trigger the **introspection illusion**
(the brain invents a polite, plausible rationalization on the spot) and miss
**habituated pain ("noseblindness")**. Bypass verbal rationalization with four
behavioral mechanics:

### 1. Silent Screen-Shadowing for Compensatory Prosthetics

Watch 5 target users perform a real task live on screen-share without pitching.
Hunt for unconscious workarounds they no longer notice:

- **Monitor sticky notes / personal `.txt` cheat-sheets** -> broken defaults or
  footgun CLI/UI flags.
- **Window & tab ping-pong** (alt-tabbing across 5+ dashboards/docs for one
  decision) -> missing cross-stage workflow seam.
- **Clipboard laundering** (pasting output into Notepad, spreadsheets, or Python to
  reformat or sanity-check) -> broken interface contract or trust deficit.
- **Pre-action anxiety rituals** (asking a peer *"does this look safe to run?"*)
  -> missing dry-run, simulation, or blast-radius preview.

### 2. Bob Moesta's "Switch / Crime-Scene" Timeline (Jobs-to-be-Done / JTBD Four Forces)

Interview people who **recently switched tools, wrote a local hack, or quit an
onboarding flow**, reconstructing the exact chronological trigger (*"What broke
that Tuesday morning that made you stop doing it manually?"*). Map all **Four
Forces**:

```text
Change happens iff:  (Push of breaking-point pain + Pull of new outcome)
                   > (Anxiety of new tool failing + Habit of current workaround)
```

Most 0-to-1 products fail not from weak **Pull**, but because the PM ignored
**Anxiety** (trust, setup risk, lock-in) and **Habit** (zero-setup muscle memory).

### 3. Forced Scarcity & The Deprivation ("Takeaway") Test

Eliminate zero-cost politeness by imposing real trade-offs:

- **100-Point Scarcity Allocation:** Present 5 candidate problems with 100
  points to distribute — *at least two items must receive `0`, and no two
  funded items may tie*.
- **Deprivation / Takeaway Test:** Deliver the outcome manually (Concierge MVP)
  for 5 charter users over 2 weeks, then announce *"We are pausing this Friday."*
  Polite users say *"Thanks, neat demo!"*; real demand pushes back (*"Don't shut
  it off — I need it for Monday's release"*).

### 4. Skin-in-the-Game "Commitment Currencies" (*The Mom Test*)

Count zero verbal compliments as evidence. Demand is validated **only** when the
user pays at least one scarce currency:

1. **Time + Real Messy Data:** Brings actual failing logs, configs, or datasets
   to a 45-minute working session.
2. **Reputation:** Introduces you to their TL, Director, CISO, or buyer and
   co-signs the problem statement.
3. **Workflow Risk:** Runs a rough prototype on a real production-path task this
   sprint.
4. **Budget / Headcount / Quota:** Commits SWE co-development weeks, compute
   quota, or budget *before* GA.

---

<a id="3-systematically-hunting-disconfirming-evidence"></a>
## 3. Systematically Hunting Disconfirming Evidence

Searching for *"evidence users struggle with X"* guarantees false-positive
confirmation. Run these five **Popperian falsification** checks to kill weak
ideas cheaply:

### 1. Query Inversion & Graveyard Forensics

- For every positive search, run the **inverted query** across web, internal
  wikis/search, Reddit/HN/forums, and issue trackers (e.g., GitHub Issues,
  Jira): `"why we migrated off <category>"`, `"<pattern> is a trap"`,
  `"abandoned <tool>"`, `"postmortem <prior internal/startup effort>"`.
- **The Graveyard Law:** When prior startups or internal teams died in this
  space, *"they executed poorly"* is **forbidden** as an explanation. Name the
  exact **structural killer** (low task frequency, CAC > LTV, ACL/compliance
  friction, non-deterministic trust) and prove what changed structurally.

### 2. Pre-Registered Falsification Thresholds

Write the numeric kill bar **before** running interviews or smoke tests:

> *Example:* "We proceed only if `>= 5 of 10` interviewed target users
> experienced this failure in the past 30 days **AND** `>= 3` pay a commitment
> currency (bring messy data or run a concierge pilot next week). If either
> bar is missed, we kill or pivot the concept."

### 3. Friction-First "Painted Door" / Sacrifice Tests

Never run a smoke test or landing page showing only upside (*"1-click magic"*).
**Put the realistic switching cost on the door** — price, required ACL/repo
permissions, setup time, or latency bound — and measure whether intent survives
contact with real cost.

### 4. The "Top-3 Priority" Non-Buyer Audit

Interview target users/buyers who **recognized the pain, had authority to act,
and chose "Do Nothing."** Ask *"Why did status quo win?"* A genuine pain ranked
**#7** on a team's priority list for the planning period loses to "do nothing" every time
unless your product piggybacks with near-zero setup on a Top-3 priority.

### 5. Analysis of Competing Hypotheses (ACH Matrix — Richards Heuer)

**Decision rule:** a hypothesis is ranked by how much evidence is
*inconsistent* with it, not by how much agrees. Weight each evidence row by
its **diagnosticity**: a row that is consistent with every hypothesis proves
nothing and is dropped. Keep the hypothesis with the least weighted
inconsistent evidence. Proceed with H1 only when it is that hypothesis and
each rival has at least one strong refuting row; if a rival survives, the
next test is the cheapest observation that would separate it from H1.

Instead of accumulating points for your pet idea (H1), pit it against rival
null explanations and score evidence by **which hypotheses it refutes**
(`Consistent`, `Inconsistent (Refuted)`, or `Inconclusive`):

| Observed Evidence | H0: Pain is rare / tolerable (Status Quo wins) | H1: Users need new product X (Our Bet) | H2: Existing tool works; gap is docs / ACL / discovery | H3: Root cause is org incentives (Software won't fix) |
| :--- | :--- | :--- | :--- | :--- |
| `<e.g., 18/25 interviewed users maintain custom scripts every week to work around missing API/workflow X>` | **Inconsistent (Refuted)** | Consistent | **Inconsistent** (workarounds cite missing capability, not docs/ACL) | Inconclusive |

---
name: ui
description: >-
  UI and CLI design and review: user journeys, accessibility (WCAG 2.2), layout,
  typography, OKLCh color and contrast, large-data rendering. Use when building
  or reviewing a screen, dashboard, CLI, or UI diff.
last_updated: 2026-12-07
---

# First-Principles User Interface Engineering & Review (`ui`)

This skill designs, builds, and audits user interfaces from human-factors,
perceptual, and frame-budget first principles. It applies to command-line
interfaces (CLIs), terminal dashboards (TUIs), native desktop toolkits, mobile
frameworks, GPU or immediate-mode canvases, and the browser DOM.

The guidance lives in one file per aspect under `references/`. This file routes
each task to its aspect files and holds the rules every aspect shares. It is not
enough to work from: read the aspect files first.

## Step 1: Read the aspect files

Before the first edit or review finding in an aspect, read its file in full. If
a file is no longer in context (for example after compaction), read it again
before the next edit.

Table 1 lists the aspects in priority order. Work through them in this order so
that visual polish never masks a workflow, responsiveness, or accessibility
defect.

| Aspect file | Read when the task touches | Topic file, loaded on demand |
| --- | --- | --- |
| 1. `references/ergonomics.md` | User journeys (CUJs), dashboards, navigation, forms, keyboard shortcuts, destructive actions and undo, empty states, error text, microcopy | `ergonomics-dashboards-and-poka-yoke.md`: friction-log template, KLM-GOMS budgets, dashboard patterns, Poka-Yoke catalog |
| 2. `references/cli.md` | A command-line tool: subcommands and flags, `--help`, `stdout` and `stderr`, `--json`, `--dry-run`, prompts, secrets, exit codes, terminal color | `cli-patterns-and-contracts.md`: exit codes, environment precedence (`NO_COLOR`, `TERM`, `CI`), help and error templates, TTY vs. pipe matrix |
| 3. `references/performance.md` | Lists, tables, logs, or charts that can pass `~200` items, live streams, jank, freezes, slow scrolling, CLI startup time | `performance-large-data-and-rendering.md`: virtualization math, off-thread pipelines, stream conflation, chart decimation, profiling |
| 4. `references/accessibility.md` | Any interactive control, form, dialog, focus order, motion, or text and DPI scaling | `accessibility-platform-trees.md`: accessibility APIs per platform, composite-widget keyboard contracts |
| 5. `references/layout.md` | Spacing and grouping, alignment, responsive reflow, split panes, sticky chrome, overflow, RTL, translation growth | `layout-spatial-and-platform-mapping.md`: layout primitives per toolkit, adaptive patterns, RTL and expansion budgets |
| 6. `references/typography.md` | Fonts and type scale, numbers in tables, wrapping and truncation, Unicode width, BiDi, IME input | `typography-scales-and-platform-mapping.md`: type-scale tokens, OpenType features, platform APIs, BiDi isolation |
| 7. `references/colors.md` | Palettes, light and dark themes, semantic tokens, chart colors, contrast | `colors-oklch-compile-time.md`: OKLCh to sRGB math, compile-time helpers, data-viz scales |

*Table 1: Aspect files in priority order, each with its on-demand topic file.*

Each aspect file names its topic file and when to load it, and ends with a
Before You Finish checklist. Topic files are in `references/` too.

Common task shapes:

- **A new screen, dashboard, or desktop or mobile workflow:** Read every aspect
  file except `cli.md`, in Table 1 order, and follow Step 3.
- **A CLI:** Read `cli.md`. Add `ergonomics.md` for its user journeys and
  destructive commands, and `typography.md` when columns hold CJK, emoji, or
  colored text.
- **A full-screen TUI:** Read `cli.md`, `ergonomics.md`, `performance.md`, and
  `layout.md`, then `typography.md` for cell widths.
- **One symptom** (a janky table, a failing contrast pair, a clipped label):
  Read the owning file from Table 1. Add `accessibility.md` when the fix changes
  a control.
- **A review of a screen or a UI diff:** Read `references/review-and-audit.md`,
  then the aspect file for each domain in scope, and follow Step 4.

`scripts/oklch_palette.py` generates OKLCh ramps, checks WCAG 2.2 and APCA
contrast pairs, and emits constants in Rust, C++, Go, CSS, or JSON. `colors.md`
says when to run it. Run it directly by its literal resolved path, as in
`<skill-dir>/scripts/oklch_palette.py check "<fg>" "<bg>"`, with no `python3`
prefix, no `VAR=val` or shell variables, and no `cd`, `&&`, `;`, or `|`
chaining.

## Step 2: Shared rules for every aspect

The aspect file is more specific and wins where the two differ.

1. **Optimize critical user journeys (CUJs) and interaction cost.** Map the
   `3–5` end-to-end CUJs first. Set explicit step and latency budgets; minimize
   pointer travel, hand-homing (`Keyboard <-> Mouse`), choice overload, and scan
   time; and keep view state addressable and shareable.
2. **Make wrong actions hard (Poka-Yoke).** Constrain inputs so invalid states
   cannot be entered, surface units and blast-radius previews at the locus of
   attention, provide instant **Undo** for routine work, and reserve deliberate
   friction for irreversible actions.
3. **Perceptual math and full Unicode correctness.** Compute color ramps and
   contrast in **OKLab / OKLCh** (compiling down to sRGB, P3, or ANSI when
   needed), size spacing by Gestalt ratios, enforce tabular numerals on data,
   and handle **Unicode** cleanly (`UTF-8`, `NFC`, `UAX #29` graphemes,
   `UAX #11` wide and emoji cell widths, `UAX #9` BiDi isolation, and IME
   preedit composition).
4. **Respect hardware frame budgets at scale.** Hold `16.6 ms` (`60 Hz`) and
   `8.3 ms` (`120 Hz`) frame times even over $10^5\text{–}10^7$ records via
   virtualization, off-thread transforms, stream conflation, and LOD
   decimation.
5. **Write in the project's native idiom.** Never prescribe CSS or HTML fixes in
   a Qt, SwiftUI, Compose, Flutter, ImGui, or `ratatui` codebase. Identify the
   project's UI toolkit, token files, and documented conventions first, and map
   each principle to its own widget, layout, and token primitives.
6. **Prefer the cheapest fix**, in this order:
   1. **Delete** (redundant lines and chrome, confirmation popups on reversible
      actions, animations on high-frequency keys and clicks, unused tokens).
   2. **Use native toolkit primitives** (standard button, dialog, table, and
      focus behavior over custom div or canvas rebuilds).
   3. **Reuse the project's existing tokens and components.**
   4. **Tune the parameter** (OKLCh lightness $L$, spacing multiple, target
      size, shortcut binding).
   5. **Add new structure** only when steps 1 to 4 cannot solve the root cause.

## Step 3: Design or build a new interface

When creating a screen, dashboard, CLI or TUI, or desktop or mobile workflow:

1. **Map critical user journeys, views, and CLI contracts** (`ergonomics.md`,
   `cli.md`). Identify the `3–5` core end-to-end CUJs (`Daily 80% Loop`,
   `Onboarding`, `Incident/Error Triage`, `High-Stakes Commit`) and set step
   and latency budgets. Assign `1` primary action per view, colocate sequential
   controls, wire IME-safe keyboard accelerators, keep filter and selection
   state addressable, and design Poka-Yoke constraints and Undo. For CLIs,
   enforce `stdout` data vs. `stderr` diagnostics, `isatty` auto-degradation,
   `--json`/`--plain`, `--dry-run`, and `< 50 ms` startup.
2. **Size for data volume** (`performance.md`). Pin expected and worst-case row
   and point counts and update rates (`events/s`). Choose virtualization,
   worker offloading, conflation, and rendering tier *before* committing to
   $O(N)$ widget trees.
3. **Establish spatial, Unicode, and visual tokens** (`layout.md`,
   `typography.md`, `colors.md`). Define spacing steps, logical `start`/`end`
   alignment axes, semantic type roles (with `tabular-nums`, grapheme and
   display-width safety, and BiDi isolation for dynamic strings), and OKLCh
   semantic color tokens. Match visual density and tone to the domain rather
   than to generic marketing card templates.
4. **Walk all 6 states plus keyboard and assistive technology**
   (`accessibility.md`). Verify `Empty`, `Filtered-Empty`, `Loading`,
   `Populated`, `Stale/Offline`, and `Error` states, plus narrow and
   `200%`-scaled, RTL and wide-glyph, reduced-motion, and keyboard-only walks
   before declaring completion. When the UI can be run, render it at the sweep
   sizes and have a fresh-context reviewer read the screenshots
   (`review-and-audit.md` §3–§4).
5. **Run the Before You Finish checklist** of every aspect file the work
   touched.

## Step 4: Audit an existing screen or a diff

Read `references/review-and-audit.md` for diff-scope resolution, removed-signal
regression checks, the rendered sweep at fixed sizes, the fresh-context visual
review, and the consolidated output table. Follow four rules on every review:

1. **Resolve scope and recon first (never mutate the tree):**
   * For a **screen or flow audit**, state the exact views and states inspected
     (including empty, loading, error, and resized states).
   * For a **diff or PR review**, resolve `<base>...<head>`, expand `1` hop to
     affected parent surfaces (`2` hops for shared tokens and primitives, up to
     `5` representative consumers), inspect deleted (`-`) lines for stripped
     labels, focus rings, shortcuts, undo paths, or virtualization, and classify
     each finding as `Introduced`, `Regression`, or `Pre-existing` (`<= 3`
     courtesy notes; never block on pre-existing debt).
   * Write every fix in the project's own toolkit (Step 2, rule 5).
2. **Evidence and escalation triggers (`HIGH` on sight):** Every finding cites
   `path/to/file:line` and concrete evidence. Any confirmed instance of these
   universal failures is **`HIGH`** regardless of surface size:
   * Interactive control missing a programmatic accessible name or role or a
     keyboard activation path, or keyboard focus lacking a visible `>= 3:1`
     indicator.
   * High-frequency workflow trapped behind multi-hop pointer travel or menus
     with no keyboard or colocated path, or a mode trap with no
     locus-of-attention cue.
   * Irreversible destructive action lacking spatial separation, a specific
     verb label, a `--dry-run` or impact preview, or a confirmation or undo
     safeguard.
   * CLI command polluting piped `stdout` with logs, spinners, ANSI, or
     truncated `…` values, hanging non-TTY `stdin` on an interactive prompt,
     returning `0` on failure, or requiring secrets via raw `--password` `argv`.
   * Unbounded or large list, table, log, or chart rendered $O(N)$ without
     virtualization or decimation, or blocking the UI thread (`> 50 ms`
     freeze).
   * Body or control text or an active UI boundary failing required contrast,
     or state or meaning conveyed by color alone or motion alone.
   * Control or value clipped or overlapped on a supported resize or `200%`
     scale, or truncated data with no keyboard- and pointer-reachable way to
     view the full text.
   * User-facing error that states no actionable recovery path.
   * Success state shown with no operation behind it (an unwired form that says
     *"Sent"*), or an invented metric, quote, or logo presented as fact
     (`ergonomics.md` §5). Optimistic updates with rollback are not this
     failure.
3. **Prefer the cheapest fix** (Step 2, rule 6).
4. **Consolidate one root cause per row:** Merge duplicate leaf symptoms against
   the shared token or component (`<= 15` ranked findings). The verdict is
   `Block` if any `HIGH` remains on inspected scope and `Approve` otherwise.
   Mark unrun runtime checks `Not verified`.

## Related guidance

Guidance from sibling skills, used when present (this skill works without it):

- The project's coding standards (HTML, CSS, TypeScript, Kotlin): the
  implementation idioms for each fix.
- Performance-engineering guidance: profiling and benchmarks beyond the UI
  thread.
- Web-app security guidance: headers, CSP, and cookies when a fix touches
  markup or scripts.

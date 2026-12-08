# UI Screen & Change-Diff Audit Reference

## 1. Resolving Change-Diff Scope (Read-Only)

When reviewing uncommitted work, a branch, a commit, or a PR/MR:

1. **Never mutate the working tree:** `git fetch` is allowed; `git checkout`,
   `git switch`, `git stash`, and `gh pr checkout` are forbidden. Read non-HEAD
   refs via `git show <ref>:path` or an isolated temporary `git worktree`.
2. **Default target order** (when user gave no explicit ref):
   * Branch ahead of `git merge-base origin/<default-branch> HEAD` (+ any dirty
     files, reporting both counts);
   * Dirty working tree (`git diff` + `git diff --cached`);
   * Otherwise stop and ask whether to review an open PR/MR, `HEAD~1..HEAD`, or a
     whole-surface audit — never guess silently.
3. **Exclude non-UI noise:** Skip lockfiles, generated code, vendored assets, and
   binary snapshots, naming what was excluded.

---

## 2. Checking Removed (`-`) Diff Lines for Silent UI Regressions

Regressions often hide on the deleted side of a diff. Scan removed lines across
changed UI files and check whether an equivalent replacement exists in the same
change before flagging `Regression`:

| Removed Signal (Any UI Stack) | Owning File | Regression Check |
| --- | --- | --- |
| Accessible label/role/description (`aria-*`, `accessibilityLabel`, `contentDescription`, Qt/GTK accessible name) | [accessibility](accessibility.md) | Did an icon control, input, or custom widget lose its programmatic name or state announcement? |
| Focus ring, tab-stop, keybinding, or shortcut handler (`focus-visible`, `onKeyDown`, `QShortcut`, Compose `onKeyEvent`, TUI keymap) | [accessibility](accessibility.md) / [ergonomics](ergonomics.md) | Did a control drop out of keyboard reach, lose visible focus, or lose a fast keyboard accelerator? |
| Undo handler, confirmation guard, unit suffix, or input validator/constraint | [ergonomics](ergonomics.md) | Did a destructive or error-prone action become easy to trigger by mistake? |
| Virtualized list/table/canvas windowing (`LazyColumn`, `ListView.builder`, `QAbstractItemModel`, virtualizer, LOD decimation) swapped for `.map()` / full loop | [performance](performance.md) | Will large datasets now instantiate $O(N)$ widgets or block the UI thread? |
| Reduced-motion or high-contrast branch (`prefers-reduced-motion`, `accessibilityReduceMotion`, `highContrast`) | [accessibility](accessibility.md) / [colors](colors.md) | Does motion or low-contrast chrome now ignore OS user preferences? |
| Tabular numerals (`tabular-nums`, `monospacedDigit`, `tnum`), Unicode grapheme/`wcwidth`/NFC handling, BiDi isolation, or truncation expand/tooltip | [typography](typography.md) / [layout](layout.md) | Do live numbers now jitter horizontally, CJK/emoji/RTL strings misalign or corrupt on slice, or truncated fields hide values permanently? |
| Logical leading/trailing layout properties swapped for hardcoded `left`/`right`, or IME composition guard (`isComposing` / preedit) removed | [layout](layout.md) / [ergonomics](ergonomics.md) | Did RTL mirroring break, or does `Enter`/shortcut handling now corrupt active CJK/IME input? |
| URL/workspace filter synchronization or background-refresh focus/input preservation removed | [ergonomics](ergonomics.md) | Do Back/Forward, refresh, or live polling updates now wipe user filters or clobber active typing? |
| CLI `--dry-run`, `--json`/`--plain`, `isatty` check, `NO_COLOR`, `stderr` separation, or `--yes` non-TTY guard removed | [cli](cli.md) | Do shell pipelines, CI jobs, or operators lose preview safety, clean `stdout` data, or unattended scriptability? |

---

## 3. Rendered Sweep at Fixed Sizes

Reading source finds missing labels and tokens; it does not find a toolbar that
overflows at one width. When the UI can be run, render it and check the result. When
it cannot, mark every row below `Not verified` in the report; never infer a pass from
source.

1. **Sizes.** Cover the narrow floor, each layout breakpoint the project declares, a
   common desktop size, and a wide one. Web default: `320`, `375`, `768`, `1024`,
   `1280`, `1440`, `1920` CSS px wide. Desktop: the minimum window size, a
   half-screen tile, and full screen. TUI: `80x24` and one wide pane (`200+` cols).
   Add one pass at `200%` text scale.
2. **States.** Render the populated state at every size, and the empty, loading, and
   error states at the narrowest and one desktop size at minimum.
3. **Use a real renderer** (the project's own screenshot or end-to-end tooling, a
   browser automation tool, a simulator, or `tmux` with a fixed geometry) and keep
   the screenshots as evidence. Emulate the viewport: a headless desktop browser
   launched at a `320 px` window may clamp to a wider minimum (Chrome reported
   `500`), so read the actual width back.
4. **Checks at every size:**

   | Check | Owning file | Failure |
   | --- | --- | --- |
   | The page or pane scrolls sideways | [layout](layout.md) | Content wider than its container outside a labeled 2D scroll box |
   | A control label wraps or is clipped | [layout](layout.md) | Button, tab, or nav label on two lines at normal text scale, or cut off with no way to read it. At `200%` text scale a wrapped label is acceptable ([layout](layout.md) §3); a clipped one is not |
   | Text is painted under another element | [layout](layout.md) | Sticky chrome, an overlay, or a neighbor covers a line of text |
   | Content is missing at the narrow size | [layout](layout.md) | A column, action, or paragraph visible on desktop is unreachable on the narrow layout |
   | Contrast on the rendered background | [colors](colors.md) | A foreground/background pair measured on what is actually painted falls below its threshold |
   | Focus is visible and unobscured | [accessibility](accessibility.md) | Tabbing lands on a control with no ring, or one hidden behind sticky chrome |
   | Layout shifts when state changes | [ergonomics](ergonomics.md) | An error message, spinner, or late-loading media moves the controls around it |

5. **Web: measure the first three mechanically** by evaluating this in the page at
   each size (run against a test page in headless Chrome, 2026-12-02). It reports
   candidates to inspect, not findings: `overflowing` also lists content inside
   intentional scroll boxes and off-canvas drawers, and `clipped` also lists
   intentional clips.

   ```js
   (() => {
     const root = document.documentElement, vw = root.clientWidth;
     const sel = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList[0] ? '.' + e.classList[0] : '');
     const overflowing = [...document.querySelectorAll('body *')]
       .filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > vw + 1 || r.left < -1); })
       .filter((e, _, all) => !all.some((p) => p !== e && p.contains(e)))   // outermost offenders only
       .map(sel);
     const wrapped = [...document.querySelectorAll('button, [role=button], [role=tab], nav a, input[type=submit]')]
       .filter((e) => { const r = document.createRange(); r.selectNodeContents(e); return new Set([...r.getClientRects()].map((q) => Math.round(q.top))).size > 1; })
       .map(sel);
     const clipped = [...document.querySelectorAll('body *')]
       .filter((e) => e.childElementCount === 0 && e.textContent.trim() && getComputedStyle(e).textOverflow !== 'ellipsis' && getComputedStyle(e).overflow !== 'visible' && (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1))
       .map(sel);
     return { width: vw, pageScrollsSideways: root.scrollWidth > vw, overflowing, wrapped, clipped };
   })()
   ```

6. **Budget the loop:** one batch of captures, one batch of fixes, one confirming
   capture of the sizes that failed. Report what remains instead of looping.

---

## 4. Fresh-Context Visual Review

The session that built a screen reads its own intent into it. After the sweep, hand
the screenshots to a reviewer that has none of that context: a subagent with no
transcript where the harness has one, otherwise a cold re-read of the screenshots
before reopening the source.

1. **Inputs, and nothing else:** the screenshots (narrowest, one desktop, one wide; the
   empty and error states) and the project's token or convention file. Do not pass
   the build transcript, the plan, reasons for any choice, or the screen's intended
   purpose: keep one line stating the purpose and primary action aside, to compare
   with the reviewer's answer to the first question.
2. **Questions, answered from the screenshots:**
   * What is this screen for, and what is its primary action? (An answer that
     differs from the line held back is a hierarchy finding.)
   * At the narrowest size, can every action and every column that names or acts on a
     row still be reached?
   * Is anything clipped, overlapped, wrapped mid-label, or separated from the thing
     it belongs to?
   * Does any number, quote, logo, or success message look invented or unearned?
   * Which states are missing or look unfinished (empty, loading, error)?
   * What is the single largest defect?
3. **Output:** a first word of `recapture` (a screenshot is blank, mid-load, or shows
   the wrong state; list which and stop), `fix`, or `pass`; then at most `8` findings,
   one line each, worst first, with the screenshot and region. The reviewer fixes
   nothing and does not comment on taste or on a direction it would not have chosen.
4. **Settle each finding** against a recapture as `resolved`, `partial`, or
   `unresolved` with a reason, and carry the unresolved ones into the findings table.
   One review round; a second only after a `recapture`.

---

## 5. Consolidated Output Format

### A. Scope & Domain Coverage

State the resolved target, UI toolkit/stack, token/convention docs found, and any
excluded paths or unexpanded consumers. Then show domain coverage:

| Domain | Evidence Inspected | Result |
| --- | --- | --- |
| Ergonomics & Poka-Yoke | CUJs, views, flows, keymaps, destructive guards | `<N> findings` or `Clear` |
| CLI Ergonomics & Streams | Flags, `--help`, `stdout`/`stderr`, `isatty`, `--json`, exit codes | `<N> findings`, `Clear`, or `Not applicable` |
| Performance & Scale | Lists, tables, streams, render loops, CLI cold-start | `<N> findings` or `Clear` |
| Accessibility | Keyboard walk, AT roles/names, focus, hit targets | `<N> findings` or `Clear` |
| Layout & Adaptivity | Grouping, resize/scale bounds, RTL, i18n growth | `<N> findings` or `Clear` |
| Typography | Scale, `tnum` data columns, measure, truncation | `<N> findings` or `Clear` |
| Color & Contrast | OKLCh tokens, light/dark pairs, non-color cues | `<N> findings` or `Clear` |

*(Mark any domain with zero relevant files in a diff as `Not applicable in diff`,
or `Not reviewed (<reason>)` if skipped — never `Clear` without inspection.)*

### B. Ranked Findings Table (`<= 15` rows, one root cause per row)

Order by `Severity` (`HIGH` -> `MEDIUM` -> `LOW`), then by systemic reach (shared
token/widget before single leaf). Include `Status` (`Introduced` | `Regression` on
diff reviews; `Active` on whole-surface audits):

| Severity | Status | Domain | Location | Before | After | Why (Principle & User Impact) |
| --- | --- | --- | --- | --- | --- | --- |

*(For diff reviews, list at most `3` `Pre-existing` items in a separate courtesy
note below; they never affect the verdict.)*

### C. Verification & Verdict

- List commands, contrast/palette scripts, or interactive walks actually run vs.
  items marked `Not verified`. Name the sizes and states rendered in the sweep (§3)
  and whether the visual review (§4) ran in a fresh context or in-thread.
- End with **`Verdict: Block`** (one or more `HIGH` findings remain in scope) or
  **`Verdict: Approve`** (zero `HIGH` findings in inspected scope).

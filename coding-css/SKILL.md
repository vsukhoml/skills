---
name: coding-css
description: >-
  Modern CSS architecture and coding rules. Use whenever creating, editing,
  refactoring, or reviewing CSS stylesheets, design tokens, or <style> blocks
  (.css, .scss, .less, inline styles, Tailwind or CSS-in-JS styling, CSS
  build/minification pipelines), even for small edits or single rules.
last_updated: 2026-12-02
---

Write browser-native CSS with a predictable cascade, tokenized color, intrinsic layout, compositor-safe motion, and accessible focus and form states, so that every selector, layer, and shipped byte is deliberate.

# Core Profile

- **Language & Toolchain:** Modern CSS (`@layer`, `:where()`, `:is()`, `:has()`, native nesting, Grid/Subgrid, Container Queries, `oklch()`, `light-dark()`, `color-scheme`, logical properties, `:focus-visible`, `:user-invalid` are all Baseline Widely available), linted with `biome`, Lightning CSS, or `stylelint`.
- **Precedence:** Project architecture & design-token docs > this guide > formatter (`prettier` / `biome format`). Pair with `ui-colors`, `ui-typography`, `ui-layout`, `ui-accessibility`, and `ui-performance` for visual/human-factors decisions (they own the thresholds quoted here), and `web-hardening` for CSP hash-allowlisting.
- **Scope & proportion:** Apply these rules to the code you touch, in the project's existing idiom. In a Sass/Less, Tailwind, or CSS-in-JS codebase, follow its conventions and apply the cascade, token, and layout rules *inside* it; never migrate preprocessors, frameworks, naming schemes, or build tools as a side effect of another change. A one-page prototype does not need layers, a token tier, or a build pipeline; a shared design system does.
- **Browser support:** The project's stated support target (browserslist, policy doc) governs; without one, assume Baseline Widely available. Features tagged *(newly)* below are Baseline Newly available: check them against the target. Features tagged *(limited)* are not Baseline: use them only as progressive enhancement, with the fallback declaration first or inside `@supports`, and with layout and content intact without them. Tags were checked on 2026-11-28; versions and re-check instructions are in `references/feature-support.md`.

**References (load on demand):**
- `references/feature-support.md` — when the support target is strict, before relying on a tagged feature, or when styling agent-invoked (WebMCP) form states.
- `references/build-and-delivery.md` — when writing or changing bundling, minification, pre-compression, critical-CSS inlining, or the lint/CI gate.

# Philosophy & Principles

1. **Browser-native CSS first.** In new code, native `@layer`, `:has()`, Grid/Subgrid, Container Queries, `oklch()`, and `light-dark()` cover most of what CSS frameworks, preprocessors, PostCSS plugin trees, and runtime CSS-in-JS were added for, with less runtime cost and a smaller supply chain.
2. **Eliminate knowledge duplication, not just characters.** Prefer `currentColor`, `inherit`, `em`, `cqi`/`cqb`, and `initial`/`revert-layer` over redundant custom properties or copy-pasted fallbacks.
3. **Predictable cascade over specificity arms races.** Order layers upfront (`@layer`), keep defaults low-specificity (`:where()`), express exclusions with `:not()` instead of write-then-override pairs, and scope subtrees structurally — never escalate with `!important` or deep ID/descendant chains.
4. **Intrinsic sizing, perceptual tokens & responsive usability.** Let Flexbox, Grid/Subgrid, `minmax()`, `aspect-ratio`, and `@container` adapt to arbitrary viewports, `200%` text zoom, and `+35–50%` localization expansion (`ui-layout`).
5. **Ship small, self-hosted, deterministic bytes.** Prefer native system UI font stacks (`0 B`, no third-party CDN; self-host subsetted `.woff2` if custom fonts are earned), and bundle and compress at build time.

# 1. Cascade Layers, Scoping & Modern Selectors

- **Declare cascade layers upfront (no BEM specificity hacks, no `!important`):**
  - Establish explicit priority zones at the top of the stylesheet:
    ```css
    @layer reset, tokens, base, components, utilities;
    ```
  - Inside a layer, wrap incidental filters or easily overridable defaults in **`:where(...)`** (zero specificity) so selectors compete only on meaningful intent.
  - **Ban global `*` resets** (outside a minimal layered `box-sizing: border-box`): unlayered `*` rules beat every layered rule and shadow-DOM components cannot override them. Reset specific elements instead.
- **Avoid overmatching — express intent with `:not()` and `@scope`:**
  - Exclude irrelevant targets directly instead of writing a rule and undoing it in a later rule (which breaks if rules are reordered):
    ```css
    /* GOOD: order-independent intent */
    button:hover:not(:disabled) { filter: brightness(1.08); }
    .list li:not(:last-child) { border-block-end: 1px solid var(--border); }
    ```
  - Use **`@scope (.card) to (.content)`** *(newly)* when excluding nested subtrees or when DOM proximity must beat source order (`@scope (.dark)` / `@scope (.light)`). Where the target excludes `@scope`, scope under a root class instead (`.card :where(...)`). Shadow DOM `:host` / `::part()` gives the same encapsulation for reusable widgets.
  - Use **`isolation: isolate`** on app roots, sticky headers, modals, and layered cards to create local stacking contexts so internal `z-index: 1` values never escalate into `z-index: 9999` wars.
  - When several surfaces share one stylesheet bundle, scope surface-specific rules under a surface root class or `@scope` so identical component class names never collide.
  - Use `revert-layer` when an override must drop back to the previous cascade layer without hardcoding its value.
- **Use modern selectors instead of JS class toggling or rule duplication:**
  - Use **`:has()`** for parent/sibling state styling (`label:has(:checked)`, `form:has(:user-invalid)`, `.card:has(img)`). Never nest `:has()` or place pseudo-elements inside it.
  - Use forgiving **`:is()` / `:where()`** to combine modern and fallback pseudo-classes in one rule (`[popover]:where(:popover-open, .\:popover-open)`) instead of duplicating rule bodies (not for pseudo-elements).
  - Use **`:nth-child(An+B of <selector>)`** when filtering before counting (e.g., `details:nth-child(1 of [open])`).
  - Use native CSS nesting only where it clarifies local component structure; keep nesting shallow (`<= 2–3` levels).

# 2. Design Tokens, OKLCh & Zero-FOUC Theming

- **Single-source OKLCh + `light-dark()` tokens (no per-scheme duplication):**
  - Declare `color-scheme: light dark;` on `:root` (paired with `<meta name="color-scheme" content="light dark">` in `<head>`) so native scrollbars, form controls, and the initial canvas follow the OS with no flash.
  - Author color tokens in **`oklch(L C H)`** inside **`light-dark(lightVal, darkVal)`**, with token tiers proportional to project size (1–2 tiers for small/medium apps: reference tokens + semantic aliases such as `--bg`, `--panel`, `--text`, `--dim`, `--accent`, `--on-accent`, `--bad`, `--border`). Components reference semantic tokens, never raw hex/RGB literals:
    ```css
    :root {
      color-scheme: light dark;
      --ref-surface: light-dark(oklch(0.984 0.013 322), oklch(0.187 0.012 300));
      --ref-on-surface: light-dark(oklch(0.227 0.010 304), oklch(0.914 0.014 315));
      --ref-primary: light-dark(oklch(0.496 0.130 294), oklch(0.835 0.095 298));
      --bg: var(--ref-surface);
      --text: var(--ref-on-surface);
      --accent: var(--ref-primary);
    }
    :root[data-theme="light"] { color-scheme: light; }
    :root[data-theme="dark"]  { color-scheme: dark; }
    ```
  - Stamp `data-theme` / `data-accent` synchronously before first paint via a tiny pre-paint `<head>` script so user-pinned schemes never flash, and swap alternate brand palettes via `:root[data-accent="..."]` without forking component CSS.
  - **Dynamic derivations & typed tokens:** Use **`color-mix(in oklch, var(--accent), black 15%)`** / `color-mix(in oklch, var(--accent) 18%, transparent)` to derive hover shades, borders, and tints from semantic tokens. Register animated numeric/color/angle custom properties with **`@property`** *(newly)* (`syntax`, `inherits`, `initial-value`) so gradients and token states can transition.
  - **Perceptual dark-mode & contrast discipline (`ui-colors`):** Re-tune dark tokens rather than inverting ramps — reduce dark accent/status chroma by `~15–25%`, widen dark elevation lightness (`bg` < `panel` < `elevated` so depth reads without shadows), reserve solid `--accent` fills for the view's single primary CTA, and measure every foreground/background pair to WCAG 2.2 AA (`>= 4.5:1` text, `>= 3:1` UI/focus) + APCA (`|Lc| >= 75` body). Prefer a two-state manual toggle (`System` vs. pinned opposite polarity). Force `color-scheme` on a component (an always-dark code block or media surface) only when it also sets its own background, and re-declare inherited color properties there (`color`, `accent-color`, `fill`, `caret-color`): `light-dark()` resolves before it inherits, so descendants otherwise keep the parent scheme's color. For the same reason, do not register `light-dark()` design tokens with `@property` as `<color>`.
  - Scope dark-on-light islands (code blocks, media players) via local `color-scheme: dark` on the container; step up border, text, and scrollbar contrast under `@media (prefers-contrast: more)`, and keep real `1px solid transparent` borders on borderless/filled cards and buttons so boundaries survive `@media (forced-colors: active)` (`ui-accessibility`).
  - Exhaust native chrome hooks (`accent-color` *(limited; ignored elsewhere)*, `scrollbar-color` *(newly)* with `scrollbar-width`, `::selection`, `::placeholder`) before rebuilding native controls; never animate `scrollbar-color` (WebKit flicker) and never hide scrollbars (`scrollbar-width: none`) where users rely on them.

# 3. Browser-Native Layout Engine (Flexbox, Grid, Subgrid, Container Queries)

Choose the layout primitive top-to-bottom:
1. **1D row or column** → **Flexbox** (`display: flex`).
2. **Nested card/item aligning internal tracks with grandparent grid** → **Subgrid** (`grid-template-rows: subgrid` / `grid-template-columns: subgrid`).
3. **2D skeleton (rows + columns)** → **Grid** (`display: grid`).
4. **Component adapting to its slot width** → **Container Queries** (`container: name / inline-size`).
5. **Floating overlay tethered to a trigger** → native `popover` *(newly)* / `<dialog>`, plus **Anchor Positioning** *(limited)* behind `@supports (anchor-name: --x)` with a static or centered fallback position.

- **Logical properties with judgment:** Prefer logical properties (`inline-size`, `block-size`, `margin-inline`, `padding-block`, `inset-inline-start`) for directional layout so RTL mirrors automatically — use physical properties only when a dimension must *not* flip in RTL (e.g., media timelines).
- **Flexbox discipline:**
  - Use the `flex` shorthand (`flex: 1 1 15rem`) — never set both `flex-basis` and `width`/`inline-size` on the same item (`flex-basis` wins). Use `gap` instead of child margins, `margin-inline-start: auto` to push one item to the far end, and `align-items: safe center` so overflowing content never clips off the unreachable start edge.
  - Always set **`min-inline-size: 0`** on flex items holding text/URLs/inputs so they shrink instead of blowing out the container, and enable `flex-wrap: wrap` on toolbars and nav bars (optionally followed by `flex-wrap: balance` *(limited)* on pill/tag rows; the earlier `wrap` declaration is the fallback).
  - **Never** use `justify-self` on flex items (does nothing) or `order` / `*-reverse` on interactive controls (breaks DOM-to-Tab focus order).
- **Grid & Subgrid discipline:**
  - Use `grid-template-areas` for named page shells and `repeat(auto-fit, minmax(15rem, 1fr))` (`auto-fit` stretches remaining items; `auto-fill` preserves empty ghost tracks) — only on containers with a definite `inline-size`.
  - A bare `1fr` track is `minmax(auto, 1fr)` and cannot shrink below its content's minimum size, so a `<pre>`, a table, a long unbroken word, or an image widens the track past its share (in a `400px` two-column grid a `<pre>` took `838px`, and a `600px` image took `600px` even with `max-inline-size: 100%`). Use `minmax(0, 1fr)` for tracks that hold user text or media, then let the content handle its own overflow (`overflow: auto` on the `<pre>`, `max-inline-size: 100%` on media, `overflow-wrap: break-word` plus `min-inline-size: 0` on long headings).
  - Solve ragged card internals (misaligned titles/footers across siblings) with **Subgrid** on the ragged axis (leaving the variable-child axis implicit via `grid-auto-rows`).
  - **Never** use `grid-auto-flow: dense` on interactive items (reorders visuals away from keyboard Tab order). Distinguish `justify-items`/`align-items` (item inside track) from `justify-content`/`align-content` (tracks inside container).
- **Container Queries vs. Media Queries:**
  - Use `@container` (`container: card / inline-size` + `cqi`/`cqb` units) for component layout; keep `@media` for viewport-wide page shells, input modality (`pointer: coarse`, `hover: none`), and user preferences (`prefers-reduced-motion`, `prefers-contrast`).
  - Never use `container-type: block-size` (invalid) or `container-type: size` without a definite `block-size` (collapses to `0`).
- **Spatial discipline, grouping & translation resilience (`ui-layout`):**
  - Enforce the **`>= 2x` proximity ratio** (`gap_outer >= 2 * gap_inner`, keeping label-to-input gap tighter than field-to-field gap) on discrete `rem` spacing tokens, and avoid "box-in-box-in-box" bordered nesting (separate with whitespace → alignment rail → subtle surface tint → hairline border).
  - Lock numeric table headers (`th.num`) and cells (`td.num`) to the same `text-align: end` rail; use `min-inline-size` / `min-block-size` (never fixed `width`/`height` on text-bearing buttons, tabs, or badges) so controls survive text zoom and localization expansion.
  - Keep persistent/sticky bars single-row and **`< 12%` viewport height** (never stack multiple sticky bars); a sticky table header or section head inside a page that has a sticky bar sets `inset-block-start` to that bar's height (one shared custom property), or it slides underneath; when auto-hiding headers on downward scroll, translate via `transform` and keep visible on `:focus-within`.
- **Viewport, Overflow & Layout Stability:**
  - Size full-width layouts with `inline-size: 100%` (or `100cqi` inside a full-width `container-type: inline-size` ancestor) — **never `100vw`, and not `100svw`/`100lvw`/`100dvw` either**: per spec every viewport unit ignores classic scrollbars, so all of them overflow horizontally. Use `100dvb` for full-height shells.
  - Use `overflow: clip` (optionally with `overflow-clip-margin` *(limited)*) instead of `overflow: hidden` when only clipping (avoids creating a programmatic scroll container); use `overflow: auto` + `scrollbar-gutter: stable` *(newly)* + `overscroll-behavior: contain` *(limited; harmless when ignored)* on scroll panels; **never** apply `overflow-x: hidden` on `html`/`body` to hide layout bugs.
  - Set `display: block; max-inline-size: 100%; block-size: auto;` on replaced media (`img`, `svg`, `video`, `canvas`) to eliminate baseline gaps without `overflow: hidden`, and set `aspect-ratio` to prevent CLS.
  - Reserve native overlays (`popover`, `<dialog>::backdrop`) for top-layer UI instead of `z-index: 9999` wars; in Anchor Positioning (`position-area`, `position-try-fallbacks`), never mix physical and logical keywords, and prefer the logical `flip-block` / `flip-inline` fallbacks. Put a popover's `inset: auto` and `margin: 0` inside the same `@supports` block as its anchor rules: set unconditionally, they cancel the browser's default centering and leave the popover in a corner where anchoring is missing.
  - **Sticky "stuck" styling:** Changing height, padding, or font size when a bar becomes stuck can oscillate, because scroll anchoring shifts the page and un-sticks it. Change only paint properties (background, shadow, `transform`), or set `overflow-anchor: none` on the sticky element's direct parent (never on `:root`). `@container scroll-state(stuck: top)` *(limited: Chromium 144+)* detects the state in CSS; name the container, and treat the stuck style as an enhancement.

# 4. Typography, Forms, Focus & Accessibility in CSS

- **Typography & wrapping (`ui-typography`):**
  - Prefer native system UI stacks (`system-ui`, `ui-monospace`); use root-relative `rem` sizes (floor `>= 0.75rem` / `12px`, sustained reading `14–16px`, weight `>= 400` at `<= 16px` and in dark mode — never thin `300`), unitless `line-height` (`1.45–1.6` body, `1.1–1.25` headings), a `max-inline-size: 65ch` prose measure (`60–75ch`), never `text-align: justify`, `font-variant-numeric: tabular-nums` on numbers (`.num`), and `font-size-adjust: from-font` *(newly)* when mixing fonts or web-font fallbacks.
  - Use `text-box: trim-both cap alphabetic` *(limited; untrimmed text is the fallback, so do not compensate padding outside `@supports (text-box: trim-both)`)* only on compact single-line controls/badges/icon+label rows, never multi-line prose.
  - Apply `text-wrap: balance` only to short headings (browsers cap it at `6–10` lines; never `*` globally or bordered boxes), `text-wrap: pretty` *(limited; harmless when ignored)* selectively to multi-line prose, `text-wrap: nowrap` for single-line chrome, `overflow-wrap: break-word` for prose, and `overflow-wrap: anywhere` *only* on long unbroken tokens (`a`, `code`). Never apply `user-select: none` to error messages, IDs, metrics, or data cells (chrome controls only).
  - **Truncation is visual only:** Clip with `overflow: hidden; text-overflow: ellipsis; white-space: nowrap` (the flex or grid item also needs `min-inline-size: 0`), never by cutting the string in script, so screen readers, find-in-page, and copy keep the full text. To keep a file extension or ID suffix visible, split the text in markup and let only the first part shrink. Give the full value a keyboard and touch path (reveal on `:hover` **and** `:focus-visible`, a detail view, or an untruncated selected state); `title` alone reaches neither.
- **Forms, targets & focus rings (`ui-accessibility`, `ui-ergonomics`):**
  - Set `font: inherit; font-size: max(16px, 1em);` on `input`, `select`, and `textarea`: iOS zooms the page when a focused control's computed font size is below `16px`, so the floor is in `px` (`1rem` is not a safe floor once the root size changes). Use **`field-sizing: content`** *(newly)* clamped with `min-block-size`/`max-block-size` for auto-growing `<textarea>`/inputs without JS (give `rows`/a fixed size as the fallback), and apply **`touch-action: manipulation`** on interactive controls to remove the double-tap-zoom click delay while preserving pinch-zoom.
  - Enforce modality-aware hit targets (`min-inline-size` / `min-block-size: 24px` fine pointer; `44–48px` under `@media (pointer: coarse)`, with hit-slop halos never overlapping neighbors or clipping viewport edges), and set `scroll-padding-block` to sticky bar height + `env(safe-area-inset-*)` so focused elements never hide behind sticky chrome (WCAG 2.4.11).
  - Style form validation errors with **`:user-invalid`** (never raw `:invalid` alone, which shows errors before interaction).
  - **States must not move the layout:** Keep `border-width` constant across default, hover, focus, and error (change `border-color`, `background-color`, or `outline`, which takes no layout space). Give an input the same block size as the button beside it. Reserve the helper/error line (`min-block-size: 1lh`) and swap the error into that line, so a validation message never pushes the fields below it.
  - **Disabled is more than faded:** pair reduced opacity with `cursor: not-allowed` and the native `disabled` attribute (or `aria-disabled="true"` where the control must stay focusable); opacity alone leaves the control clickable and unannounced.
  - Style keyboard focus with **`:focus-visible`** (`>= 3:1` contrast against the adjacent background; separate from hover and `:active` channels — never `outline: none` without an equal replacement, and beware `currentColor` matching the page background). The ring appears instantly: never put `outline` in a transition. Keep pending buttons at stable width with their label intact.
  - Reveal hover actions also on `:focus-within` and by default under `@media (hover: none)`.
  - Hide visually-hidden accessible inputs/labels with the canonical `.visually-hidden` clip recipe (`position: absolute; clip-path: inset(50%); overflow: hidden; inline-size: 1px; block-size: 1px; margin: -1px; white-space: nowrap;`) — never `display: none` or `visibility: hidden`.

# 5. Rendering Performance, Motion & Delivery

- **CSSOM, containment & compositor budgets (`ui-performance`):**
  - **Ban CSS `@import` chains** (sequential network waterfalls that block CSSOM construction); concatenate/bundle at build time.
  - Use `contain: layout style paint` on isolated widgets; use `content-visibility: auto` *(newly)* paired with content-derived `contain-intrinsic-size: auto <size>` (`rem`/`lh`/`ch`) *only* on large below-the-fold lists/sections (never above the fold or tiny pages).
  - Animate only compositor-friendly properties (`transform` / individual `translate`/`scale`/`rotate`, `opacity`) at `<= 150–200 ms` (`0 ms` on keyboard focus/selection traversal), guarded by `@media (prefers-reduced-motion: no-preference)`. Use **`@starting-style`** + **`transition-behavior: allow-discrete`** *(both newly; without them the element appears instantly)* to animate `<dialog>`, `[popover]`, and elements entering/leaving `display: none` without JS, and **`interpolate-size: allow-keywords`** *(limited; panels snap open elsewhere)* for `0` → `auto` accordion transitions (`::details-content`). For scroll-linked effects (progress bars, shrinking headers, reveal on entry) use **scroll-driven animations** *(newly, 2026-10-27)* (`animation-timeline: scroll()` / `view()`) instead of a scroll listener: declare `animation-timeline` and `animation-range` **after** the `animation` shorthand (the shorthand resets them), wrap the rule in `@supports (animation-timeline: scroll())` inside the reduced-motion guard, and leave decorative effects with no fallback rather than shipping a polyfill. Never apply `will-change` globally (burns VRAM) and never animate `width`/`height`/`top`/`left`/`filter: blur()` over dense views. Never write `transition: all`: it animates layout properties and the focus ring along with the one you meant, so list the properties.
  - **Content is visible without script:** Never hide content at rest with a reveal class (`opacity: 0`, `visibility: hidden`) that only JavaScript removes; a failed or blocked script then ships a blank page. Scope the hidden state under a class the script itself adds (`.js .reveal { opacity: 0 }`), or animate from visible with `@starting-style` or a self-running CSS animation.
  - Fade scrollable overflow edges with alpha masks (`mask-image: linear-gradient(...)`) rather than opaque overlays so fades adapt to any theme and never block text selection or pointer hits.
  - **Print stylesheet hygiene (`@media print` or `media="print"`):** Hide nav chrome, sticky toolbars, theme toggles, and action buttons; reset ink-friendly dark-on-light contrast; prevent awkward page breaks (`break-after: avoid` on headings, `break-inside: avoid` on compact cards/table rows).
- **Delivery (details in `references/build-and-delivery.md`):**
  - Concatenate source sheets in explicit cascade order into one bundle; **never merge or reorder rules across cascade boundaries** when minifying (it silently breaks theme/override precedence for a tiny size gain). Minify with a spec-accurate parser (`lightningcss`, `biome`), not a regex or whitespace stripper (the reference gives the one narrow exception).
  - **Inline compact critical CSS** (`~2–14 KB` gzipped) into `<head><style>` when it removes a render-blocking LCP round trip, registering its exact SHA-256 hash in CSP (`web-hardening`).

# 6. Enforcement & Review

Use the project's existing lint and format gate first. Where none exists, a single static binary covers most needs (install and option detail in `references/build-and-delivery.md`):

```sh
biome check --error-on-warnings .   # format + lint; !important is only a warning by default
lightningcss --minify --targets ">= 0.25%" dist/style.css -o dist/style.min.css   # replace the query with the project's browser targets
```

Before declaring a stylesheet change complete, answer:

- **Cascade:** If these rules were reordered, or another sheet loaded later, would each still win or lose for the right reason? Did the diff add `!important`, an ID/descendant chain, or a write-then-override pair?
- **Support:** Which features in the diff are tagged *(newly)* or *(limited)*, and what does the page look like without each?
- **Tokens & contrast:** Is there a raw color literal? Was every new foreground/background pair measured in both schemes, and does the boundary survive `forced-colors`?
- **Resilience:** What happens at `200%` text zoom, a `320px` viewport, longer translated strings, RTL, keyboard-only use, a coarse pointer, reduced motion, and a script that fails to load?
- **Cost:** What does this add to render-blocking bytes, and does any animation or transition touch layout or paint over a dense view?
- **Scope:** Did the diff stay inside the project's existing conventions and tooling?

# CSS Feature Support Status

Load this when the project's browser support target is strict, or before relying on a feature that `references/css.md` tags *(newly)* or *(limited)*.

Status was read from the webstatus.dev API on **2026-11-28**. Support moves quickly; re-check a feature before a decision depends on it:

```sh
curl -s https://api.webstatus.dev/v1/features/<feature-id>   # e.g. scope, field-sizing, anchor-positioning
```

The project's support target (browserslist or policy document) always wins over this table.

## How to use each tier

| Tier | Meaning | Rule |
| --- | --- | --- |
| Widely | Baseline Widely available (interoperable for 30+ months) | Use freely. |
| Newly | Baseline Newly available (all major engines, recent versions only) | Check against the project target. If the target includes older versions, add a fallback. |
| Limited | Not Baseline: missing from at least one major engine | Progressive enhancement only. Put the fallback declaration first, or wrap the feature in `@supports`. Layout, content, and operability must be intact without it. |

Fallback patterns:

```css
/* 1. Declaration fallback: an unsupported value is dropped, the earlier one stays. */
.tags { flex-wrap: wrap; flex-wrap: balance; }

/* 2. Feature query: use when the enhancement needs companion declarations. */
.tip { position: fixed; inset-block-end: 1rem; inset-inline-end: 1rem; }
@supports (anchor-name: --x) {
  .tip { position: absolute; position-anchor: --trigger; position-area: block-end; inset: auto; }
}
```

## Status table

| Feature | Tier | Detail (first supporting versions) | Without it |
| --- | --- | --- | --- |
| `@layer`, `:is()`, `:where()`, `:has()`, nesting, `:nth-child(of)` | Widely | | |
| Grid, Subgrid, Container Queries (size), logical properties | Widely | | |
| `oklch()`, `color-mix()`, `light-dark()`, `color-scheme` | Widely | `light-dark()` Widely since 2026-11-13 | |
| `:focus-visible`, `:user-invalid`, `overflow: clip`, `dvb`/`svb`/`lvb` units, individual transforms, `text-wrap: balance` | Widely | | |
| `@scope` | Newly (2026-03-24) | Chrome 143, Firefox 146, Safari 26.4 | Scope under a root class |
| `field-sizing` | Newly (2026-06-16) | Chrome 123, Firefox 152, Safari 26.2 | Fixed `rows`/size |
| `@starting-style`, `transition-behavior` | Newly (2024-08-06) | Chrome 117, Firefox 129, Safari 17.4–17.5 | Element appears without transition |
| `[popover]`, `:popover-open` | Newly (2025-01-27) | Chrome 116, Firefox 125, Safari 17 (iOS 18.3) | |
| `@property` | Newly (2024-07-09) | Chrome 85, Firefox 128, Safari 16.4 | Property does not animate |
| `content-visibility` | Newly (2025-09-15) | Chrome 108, Firefox 130, Safari 26 | Everything renders eagerly |
| `scrollbar-gutter` | Newly (2024-12-11) | Chrome 94, Firefox 97, Safari 18.2 | Layout shifts when a scrollbar appears |
| `scrollbar-width` / `scrollbar-color` | Newly (2024-12-11 / 2025-12-12) | Safari 18.2 / 26.2 | Default scrollbars |
| `::details-content` | Newly (2025-09-16) | Chrome 131, Firefox 143, Safari 18.4 | No disclosure animation |
| `font-size-adjust` | Newly (2024-07-25) | Chrome 127, Firefox 118, Safari 17 | Fallback font renders at a different x-height |
| Container style queries | Newly (2026-05-19) | Firefox 151 | |
| Scroll-driven animations (`animation-timeline`, `scroll()`, `view()`, `animation-range`) | Newly (2026-10-27) | Chrome 115, Firefox 159, Safari 26 | Effect is absent; if it is essential, drive it from a scroll listener or `IntersectionObserver` |
| Anchor positioning (`anchor-name`, `position-area`, `position-try-fallbacks`) | Limited | webstatus.dev lists Chrome 157 and Safari 27 for the full feature; earlier versions ship subsets | Static or centered overlay position |
| Scroll-state container queries (`container-type: scroll-state`; `stuck`, `snapped`, `scrollable`) | Limited | Chrome 144 only | State styling is absent; `IntersectionObserver` + a class if essential |
| Anchored container queries (`container-type: anchored`, `@container anchored(fallback: …)`) | Limited | Chrome 143 only | Hide the tooltip arrow |
| `interpolate-size` | Limited | Chrome 129 only | Panels open without animation |
| `text-box` (`text-box-trim`, `text-box-edge`) | Limited | Chrome 133, Safari 18.2; no Firefox | Untrimmed line box |
| `text-wrap: pretty` | Limited | Chrome 117, Safari 26; no Firefox | Normal wrapping |
| `flex-wrap: balance` | Limited | Chromium 150+ (caniuse.com) | Plain `wrap` |
| `overflow-clip-margin` | Limited | Complete only in Firefox 148 | Clips at the padding box |
| `accent-color` | Limited | Chrome 93 (desktop), Firefox 92, Safari 26.2 | Default control tint |
| `overscroll-behavior` | Widely per MDN (since 2022); webstatus.dev lists the full feature as limited | Chrome 144, Firefox 150 pass the full feature; older engines implement most of it | Scroll chains to the parent |

The scroll-driven animation, scroll-state query, and anchored container query rows are taken from Chrome's `modern-web-guidance` ui-atoms guides (read 2026-11-28), not cross-checked on webstatus.dev.

Not checked: `align-items: safe center`, `revert-layer`, and `::part()` had no entry under the IDs tried. Treat them as established but confirm if the target is old.

## Experimental: agent-driven form states (WebMCP)

Chrome's WebMCP Declarative API is an **origin trial** (experimental, subject to change). When an agent invokes a form tool, Chrome applies two pseudo-classes:

- `:tool-form-active` on the `<form>` the agent filled.
- `:tool-submit-active` on the submit button while the browser waits for the user to review and submit.

Chrome ships a default dashed outline for both. If the project has opted in to WebMCP, restyle them with semantic tokens (`--accent`, `--warn`), keep any animation behind `prefers-reduced-motion: no-preference`, and keep the rules in their own block: a browser that does not know the pseudo-class drops the whole rule, so never put them in a selector list with other selectors. Source: `https://developer.chrome.com/docs/ai/webmcp/declarative-api` (read 2026-11-28).

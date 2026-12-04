---
name: coding-html
description: >-
  Modern HTML and web-forms coding rules. Use whenever creating, editing,
  refactoring, or reviewing HTML documents, server/static templates, forms,
  semantic markup, media embeds, canonical links, indexing and link-preview
  metadata, JSON-LD structured data, or Custom Elements (.html, .htm, Go/Jinja/
  Askama templates, JSX/Vue/Svelte markup), even for small edits or single
  components.
last_updated: 2026-12-03
---

Write semantic, accessible HTML that works before JavaScript runs: every element carries accurate built-in semantics and keyboard operability, forms autofill correctly, and markup stays valid under a strict CSP.

# Core Profile

- **Language & Toolchain:** HTML Living Standard (semantic landmarks, `<search>`, `<dialog>`, `[popover]`, `<details name="...">`, `<template>`, `inert`, `fetchpriority`, `loading="lazy"`, native constraint validation, `autocomplete`/`inputmode`/`enterkeyhint`, Declarative Shadow DOM, `ElementInternals`), validated with the Nu Html Checker or `html-validate`, `axe-core`, and rendered-output conformance tests.
- **Precedence:** Project architecture & template docs > this guide > formatter. Pair with `coding-css` for styling/layout, `coding-ts` for client-side scripts/Trusted Types, `ui-accessibility` / `ui-ergonomics` for interaction flows (they own the thresholds quoted here), and `web-hardening` for HTTP headers, CSRF, and CSP.
- **Scope & proportion:** Apply these rules to the markup you touch, in the project's existing idiom. In JSX, Vue, Svelte, Angular, or component-template codebases, follow the framework's conventions and apply the semantics, nesting, form, media, and CSP rules to the *rendered* output; `className`, `htmlFor`, and framework event bindings (`onClick={...}`, `@click`) are that framework's syntax, not inline handlers. Never replace or remove a framework, template engine, or UI kit as a side effect of another change. A static page does not need conformance tests or a CSP hash pipeline; a production app does.
- **Browser support:** The project's stated support target governs; without one, assume Baseline Widely available. Features tagged *(newly)* below are Baseline Newly available: check them against the target. Features tagged *(limited)* are not Baseline: use them only as progressive enhancement, with feature detection or a working fallback, and with content and operability intact without them. Tags were checked on 2026-11-28; versions are in `references/feature-support.md`.

**References (load on demand):**
- `references/feature-support.md` — when the support target is strict, or before relying on a tagged feature.
- `references/validation-tooling.md` — when setting up or changing HTML validation, template linting, or rendered-output conformance tests.
- `references/webmcp-declarative-forms.md` — only when the project asks for agent-callable forms (`toolname` attributes; Chrome origin trial, experimental).
- `references/installable-web-apps.md` — when adding a web app manifest or an install button.
- `references/search-metadata.md` — when a page is public and meant to be found or shared: canonical links, `robots` and AI-snippet/crawler controls, `hreflang`, Open Graph previews, JSON-LD structured data, sitemaps, and Search Favorites links.

# Philosophy & Principles

1. **Server-rendered semantic HTML & native primitives first.** In new work, exhaust `<button>`, `<a href>`, `<form>`, `<dialog>`, `[popover]`, `<details name="...">`, `<template>`, `inert`, and native form validation before adding a client framework or UI kit: each one avoided cuts parse/CPU cost and transitive supply-chain dependencies.
2. **Semantic structure is the accessibility tree (`ui-accessibility`).** Never rebuild buttons, links, headings, or lists from `<div>`/`<span>` + ARIA; never change native element semantics with ARIA unless unavoidable, and maintain label-in-name parity for voice control.
3. **Forms & views are built for human ergonomics (`ui-ergonomics`, `ui-typography`).** Pair explicit `<label for>` + units + `type`/`inputmode`/`autocomplete`/`enterkeyhint`, keep filter/search state addressable in URLs (`<form method="GET">`), allow pasting everywhere, isolate BiDi strings (`<bdi>`), validate without interrupting mid-keystroke, and always treat server-side validation as the real security boundary.
4. **Markup governs LCP, CLS, CSP, and origin trust.** Put LCP images and intrinsic `width`/`height` directly in raw HTML, self-host static assets instead of pulling mutable third-party CDNs, keep render-blocking scripts out of `<head>` (except a tiny hash-allowlisted pre-paint theme stamper), and ban inline `onclick` handlers and static inline `style="..."`.
5. **Enforce invariants with tests on rendered output.** In production apps, assert that every rendered page has one `<main id="main">`, a skip link, valid landmarks and nesting, escaped outputs, and CSP SHA-256 hash parity for any inline `<style>`/`<script>`.

# 1. Document Shell, Landmarks & Semantic Markup

- **Standard document `<head>` & zero-FOUC shell:**
  ```html
  <!DOCTYPE html>
  <html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="color-scheme" content="light dark">
    <title>Page Title | App</title>
  </head>
  <body>
    <a class="skip" href="#main">Skip to content</a>
    <header>...</header>
    <main id="main"><h1>...</h1></main>
    <footer>...</footer>
  </body>
  </html>
  ```
  - Always include `<!DOCTYPE html>`, `<meta charset="utf-8">`, `<html lang="...">` (plus `lang="..."` on embedded foreign-language passages), and `<meta name="viewport" content="width=device-width, initial-scale=1">` — **never** disable zooming (`maximum-scale=1`, `user-scalable=no`).
  - **Public, indexable pages** carry, in server-rendered `<head>`: a unique `<title>` and `<meta name="description">`, exactly one absolute self-referencing `<link rel="canonical">`, and link-preview tags; structured data goes in a `<script type="application/ld+json">` data block generated from the same data as the visible page and JSON-encoded with `<` escaped as `\u003c`. Pages that must stay out of indexes get `<meta name="robots" content="noindex">` and are not blocked in `robots.txt`; snippet and Search-AI grounding limits use `nosnippet` / `max-snippet` / `data-nosnippet` rather than AI-training `robots.txt` tokens. Rules and pitfalls in `references/search-metadata.md`.
  - Emit a keyboard **skip link** (`<a class="skip" href="#main">Skip to content</a>`) first in `<body>` pointing to the page's single `<main id="main">`.
  - Keep at most one `banner` (`<header>`), one `<main>`, and one `contentinfo` (`<footer>`) landmark per page; wrap search and filtering forms in **`<search>`** (replaces `role="search"`).
- **Heading, table, BiDi & element semantics (`ui-typography`, `ui-accessibility`):**
  - Use one `<h1>` per page/view (modal `<dialog>`s may have their own `<h1>`) and maintain a sequential, non-skipping heading outline (`h1` → `h2` → `h3`).
  - Use **`<button>`** for same-page actions (always set **`type="button"`** on non-submit buttons inside `<form>`) with specific **Verb + Object** copy (*"Save changes"*, *"Revoke API key"*, never vague *"OK"* / *"Yes"*), and **`<a href="...">`** strictly for URL navigation. Maintain **label-in-name parity**: any `aria-label` must begin with the control's visible text.
  - Use `<ul>`, `<ol>`, and `<dl>` (`<dt>`/`<dd>` for key-value metadata/readouts) for list content, `<mark>` for highlighted search matches, and `<template>` for inert cloneable DOM fragments.
  - **Data tables & 2D overflow (`ui-layout`, `ui-performance`):** Give data tables `<caption>`, `<th scope="col|row">`, units in the column header (`Latency (ms)`), and matching `.num` classes on numeric headers + cells; wrap horizontally scrollable tables in `<div role="region" aria-label="..." tabindex="0">`, and paginate, filter, or virtualize large collections (as a rule of thumb, beyond `~200` interactive rows) so the live DOM stays `O(visible)` (within the `ui-performance` node budget) instead of emitting every row.
  - **BiDi isolation (`ui-typography`):** Wrap dynamic interpolated strings (`username`, `filename`, `path`, `branch`) in **`<bdi>`**, and mark paths, URLs, code, and signed numbers with `dir="ltr"` inside RTL-capable UIs so punctuation never scrambles.
  - Omit redundant boolean attribute values (`disabled`, `required`, `hidden`, `inert` — never `disabled="disabled"`).
- **Content grouping, quotes & scrollable code blocks:**
  - Use `<blockquote>` (with `cite="https://..."`) only for real quotations — never for indentation; wrap self-contained referenced figures (images, diagrams, code blocks) in `<figure>` with `<figcaption>` as first or last child, and use `<cite>` for the *title of a work* (not author names).
  - Wrap code blocks in `<pre><code>` (never bare `<pre>` for code); if `<pre>` can scroll horizontally, make it keyboard-reachable and labeled:
    ```html
    <figure>
      <figcaption id="cfg-cap">Example configuration</figcaption>
      <pre role="region" aria-labelledby="cfg-cap" tabindex="0"><code>...</code></pre>
    </figure>
    ```
- **Strict valid HTML nesting, clean markup & islands discipline:**
  - **Valid HTML nesting (prevents silent browser DOM repair & hydration bugs):** Never nest flow/block elements inside phrasing-only containers (`<div>` or `<p>` inside `<p>` causes browsers to auto-close `<p>`), never nest interactive elements inside each other (`<a>` inside `<button>`, `<button>` inside `<a>`), and keep strict table/list parenting (`<table>` → `<thead>`/`<tbody>`/`<tfoot>` → `<tr>`; `<ul>`/`<ol>` → `<li>` only).
  - **Clean standards markup (Google HTML Style):** Always use explicit `https:` URLs (never protocol-relative `//...` or `http://`), omit redundant `type="text/css"` and `type="text/javascript"` (keep `type="module"` or non-JS types like `application/json`), and keep explicit closing tags (`</p>`, `</li>`) in authored templates.
  - **Islands / progressive enhancement:** Render static semantic HTML by default and attach `<script type="module">` only to small interactive islands via `data-*` hooks; keep initial server-rendered HTML deterministic (no client-only random IDs or clock jumps).
- **Accessible graphics, external links & focus safety:**
  - Deduplicate repeated UI icons via **SVG sprites** (`<svg><use href="/icons.svg#id"></use></svg>`) styled with `currentColor` instead of pasting raw `<path>` trees across rows. Hide purely decorative `<svg>` with `aria-hidden="true" focusable="false"` and give decorative `<img>` an empty `alt=""`. Give informative `<svg>` / icon buttons explicit accessible names (`role="img"` + `<title>`, `aria-label`, or visually hidden text).
  - Set **`rel="noopener noreferrer"`** explicitly on every `<a target="_blank">` (defense-in-depth against reverse-tabnapping and referrer leakage).
  - **Never** put `aria-hidden="true"` or `role="presentation"` on focusable elements or their ancestors, and **never** use positive `tabindex` (`1`, `2` — use `0` for tab flow or `-1` for programmatic focus only).

# 2. Native Overlays, Disclosures & Focus Boundaries

Choose the native primitive instead of custom JS overlay/accordion libraries:

| Primitive | Modality | Focus & Dismiss | Use Case |
| --- | --- | --- | --- |
| **`<dialog>` + `.showModal()`** | Modal | Auto focus trap + inert backdrop; `Esc` or `<form method="dialog">` | Consequential confirmations, settings |
| **`[popover="auto"]` + `popovertarget`** *(newly)* | Non-modal | Standard Tab flow, top-layer (no `z-index`); `Esc` + click-outside light-dismiss | Menus, overflow actions, tooltips, toasts |
| **`<details name="...">` + `<summary>`** *(`name`: newly)* | Inline | Standard Tab flow; toggle summary (`name` gives JS-free exclusive accordions; without it every panel opens independently) | FAQs, specs, secondary panels |

- **`<dialog>` & non-interruption rules (`ui-ergonomics`):** Never open unsolicited modals, promos, or popovers on page load (keep legally required notices non-modal and `< 15%` viewport with a clear dismiss button), and reserve blocking `<dialog>.showModal()` for consequential/irreversible actions — prefer instant execution + polite Undo toast over `"Are you sure?"` popups on reversible actions. Always provide a visible close button (for voice-control users), use `.showModal()` (not `.show()`) for modals, use `<form method="dialog">` + button `value` / `formmethod="dialog"` to capture `.returnValue`, and **never** call `.showModal()` on an element that has a `popover` attribute. A popover of action buttons is a button group, not a menu: add `role="menu"` / `role="menuitem"` only when you also implement the full menu keyboard contract (arrow keys, Home/End, typeahead, roving focus). `closedby="any"` *(limited: no Safari)* adds click-outside dismissal; the visible close button and `Esc` remain the baseline path.
- **`<details>` / `<summary>` rules:** Place `<summary>` as the *first* child of `<details>`; never nest links or buttons inside `<summary>`; wrap exclusive `<details name="...">` accordions in `<section aria-label="...">`; if heading semantics inside a disclosure are essential, use `<h2><button type="button" aria-expanded="false" aria-controls="panel-id">...</button></h2>` instead; never use `title="..."` for tooltips (unreachable by keyboard).
- **Focus boundaries (`inert`), searchable hidden panels & live regions (`ui-accessibility`):** Add the global **`inert`** attribute to off-screen drawers, inactive multi-step wizard panels, or background shells behind a custom modal so they exit both keyboard Tab flow and the accessibility tree. Use **`hidden="until-found"`** *(limited: no Safari, where it behaves as plain `hidden`, so the panel's own toggle must still reveal it)* on collapsed non-`<details>` panels/tabs so Find-in-Page and `#fragment` jumps discover and reveal hidden text. Use `role="status"` / `aria-live="polite"` for routine async feedback (search counts, saved/Undo toasts, empty-state updates) and reserve `role="alert"` / `aria-live="assertive"` for urgent action-blocking faults. For text that streams in (generated answers, logs, long-task output), put the polite live region in the page from load, set `aria-busy="true"` while it streams and `"false"` when it ends so the finished text is announced rather than each chunk, do not move focus during the stream, and set `lang` on the container if the inserted text is not in the page language. When a control disappears while it has focus (Stop, Download, a dismissed toast action), move focus to the control that started the task or to its status text (`tabindex="-1"`), never let it fall to `<body>`. Distinguish zero-data empty states (with primary Create/Import CTA) from zero-filter-match states (with 1-click Clear filters).

# 3. Modern Forms, Autofill & Global Input Hygiene

- **Form structure, addressable state & selection control matrix:**
  - Use `<form action="/path" method="POST">` for mutations/sensitive data (with a hidden anti-CSRF token input per `web-hardening`) and **`method="GET"`** for idempotent search, filtering, sorting, and pagination (wrapped in `<search>`) — giving addressable, shareable URLs and working Back/Forward with no JS (`ui-ergonomics`). Give `<form>` an `aria-labelledby` pointing to its heading when multiple forms share a page.
  - Never nest `<form>` elements, never auto-submit on `<select>`/radio/checkbox change, and use `form="form-id"` when a control must live outside the `<form>` tree.
  - Group related controls (radios, checkboxes, shipping/billing blocks) in `<fieldset>` with `<legend>` as the first child — never `<fieldset>` for styling alone without a `<legend>`.
  - **Choose the right control:** `1` binary toggle → `<input type="checkbox">`; `2–5` exclusive options → visible `<input type="radio">` (zero-click scan); `6+` exclusive → `<select>`; `10+` / searchable → `<input list="id">` (`<datalist>`) or combobox; `2+` multi-select → checkboxes.
- **Labeling, units, hints & state (`ui-ergonomics`):**
  - Always bind a visible `<label for="id">` to every control (placed before & above text/select/textarea; inline immediately after checkbox/radio) with explicit units/timezones right in the label (`Timeout (ms)`, `Schedule (UTC)`). Never rely on `placeholder` as a label, and never override a visible label with a mismatched `aria-label`.
  - Keep format rules and units visible in persistent helper text linked via **`aria-describedby`**, mark required fields both visually and with `required`, and avoid splitting a single semantic value (OTP, phone, credit card) across auto-advancing inputs.
- **Autofill, virtual keyboards & global inputs:**
  - Coordinate `type`, `inputmode`, `autocomplete`, and `enterkeyhint` (`type="email" inputmode="email" autocomplete="email" enterkeyhint="next"`):
    - Auth: `autocomplete="username"`, **`current-password`** (sign-in) vs. **`new-password`** (sign-up/reset), **`one-time-code`** (`type="text" inputmode="numeric"` for SMS OTPs). Add an accessible password unmask `<button type="button" aria-pressed="false" aria-label="Show password">`.
    - Payments & addresses: `cc-number` / `cc-exp` / `cc-csc` with exact amount on the submit button (`Pay $100`); prefer a **single `autocomplete="name"` field** (no rigid First/Last split or Latin-only regexes), `<textarea autocomplete="street-address">` for international addresses (or `address-line1`/`2` with `shipping`/`billing` section tokens), and optional postal codes (`inputmode="numeric"` where numeric).
  - **Never** use `type="number"` for ZIP codes, credit cards, or OTPs (strips leading zeros, wheel-scrolls accidentally) — use `type="text" inputmode="numeric" pattern="\d*"`.
  - Disable text mangling on identifiers (`autocorrect="off"` *(newly)* `autocapitalize="none" spellcheck="false"` on usernames, emails, URLs, codes, search); leave defaults on for prose.
  - **Never** block `paste` or set `autocomplete="off"` on credentials, OTPs, addresses, or payment fields.
- **Validation timing & progressive enhancement:**
  - Use native constraints (`required`, `minlength`, `maxlength`, `pattern`) + `ValidityState` (`setCustomValidity`) for UX — **always re-validate on the server for security**.
  - **Event timing:** Clear errors on `input`, validate on `blur` (once edited), and on `submit` route focus to the first invalid field (or linked error summary) with `aria-invalid="true"` + polite `aria-live` status updates — never show errors on every keystroke.
  - Never disable the submit button to block validation (let users submit and see errors). When preventing double-submits on an active button in flight, prefer `aria-disabled="true"` + an early JS return over toggling native `disabled` (which drops keyboard focus back to `<body>`). Keep forms submittable when JS fails, and guard Enter-to-submit handlers with `!event.isComposing` (IME safety).
  - In multi-step forms, show progress (`aria-current="step"` or `<progress>`), preserve state on Back, mark inactive steps `hidden`/`inert`, and move focus to the new step heading (`tabindex="-1"`).
- **Agent-callable forms (WebMCP `toolname` / `tooldescription`; Chrome origin trial, experimental):** Add these attributes only when the project asks for them, and load `references/webmcp-declarative-forms.md` first. One rule holds regardless: **never add `toolautosubmit`** to destructive or irreversible actions, payments or other transactional commits, outbound communication to other people, or account/permission changes — the browser must pause for the user to review and submit.

# 4. Resource Prioritization, Media & CLS Prevention

- **Images & LCP:**
  - Put the LCP image in raw HTML (`<img>`, or `<link rel="preload" as="image" fetchpriority="high">` if CSS-driven) with **`fetchpriority="high"`** *(newly; a hint, ignored where unsupported)*, `loading="eager"` (default), and explicit **`width` and `height`** — **never** `loading="lazy"` on above-the-fold images.
  - Put **`loading="lazy"`**, **`decoding="async"`** (off-main-thread decode; keep default/sync on LCP), explicit `width`/`height`, and responsive `srcset` + `sizes` (never omit `sizes` with `w` descriptors) on below-the-fold images; use `<picture>` with `<source type="image/avif">` → `image/webp` → fallback `<img>` for format/art-direction negotiation. Demote off-screen carousel images with `fetchpriority="low"`.
- **Video, audio & iframes:**
  - Always set `width`, `height`, `poster`, `preload="none"`, WebM/MP4 `<source>`s, and `<track kind="captions">` on `<video controls>` (if a video is the LCP element, preload its `poster` via `<link rel="preload" as="image" fetchpriority="high">`). On below-the-fold `<video>`/`<audio>`, `loading="lazy"` *(limited: Chromium 150+; ignored elsewhere, so keep `preload="none"`)* also defers the poster — never on an LCP video. Never autoplay unmuted audio without accessible pause/volume controls. Decorative background `<video>` must be `muted`, omit `controls` (non-focusable), carry `aria-hidden="true"`, and provide a pause control.
  - Set `loading="lazy"`, `title="..."`, explicit `width`/`height`, and least-privilege `allow="..."` / `sandbox` on `<iframe>` embeds.
- **Fonts, stylesheets, hints & scripts (preconnect for origins, preload for the viewport, prefetch for later navigations):**
  - Preload only critical above-the-fold fonts with `<link rel="preload" as="font" type="font/woff2" crossorigin>` (always include `crossorigin`, even same-origin; never add `fetchpriority="high"` on fonts).
  - Split non-critical stylesheets by `media` attribute (`<link rel="stylesheet" href="print.css" media="print">`) so non-matching CSS does not block rendering; inline tiny critical CSS (`~2–14 KB` gzipped) when it saves an LCP round trip.
  - Load scripts with `type="module"` (deferred by default), `defer`, or `async` (demoting non-critical scripts/preloads that compete with LCP via `fetchpriority="low"`) — never render-blocking `<head>` scripts except a tiny hash-allowlisted pre-paint theme stamper.

# 5. Strict-CSP Markup Hygiene & Web Components

- **No mutable third-party CDNs, no inline event handlers, strict CSP:**
  - **Self-host static assets:** Avoid pulling scripts, styles, or fonts from third-party CDNs (`unpkg`, `jsdelivr`, external font CDNs) — third-party origins expand supply-chain risk and add DNS/TLS latency. Where an external immutable asset is unavoidable, pin exact versions with SRI (`integrity="sha256-..." crossorigin="anonymous"`).
  - **Never** write `onclick="..."`, `onload="..."`, or `javascript:` URLs in HTML — attach listeners in external/module scripts via `addEventListener()`.
  - **Never** put static visual styling in `style="..."` attributes — keep presentation in CSS; use `style="--progress: 75%"` *only* to pass dynamic numeric/state custom properties to stylesheets (or avoid inline `style` entirely when strict `style-src` disallows `style-src-attr 'unsafe-inline'`).
  - Escape all dynamic server-side interpolations through a contextually auto-escaping template engine (`html/template`, Jinja `autoescape=True`, Askama/Maud, JSX text nodes) — never raw string concatenation or raw-HTML escape hatches (`|safe`, `dangerouslySetInnerHTML`, `v-html`) on untrusted data.
  - Register every inline `<style>` or `<script>` block as a single named constant/function hashed into the server's CSP header (`web-hardening`).
- **Custom Elements / Web Components (only when cross-framework encapsulation earns the cost):**
  - Prefer Declarative Shadow DOM (`<template shadowrootmode="open">`) so components render without JS/FOUC, implement `static formAssociated = true` + `ElementInternals` when a custom element participates in `<form>` submission/validation/ARIA, and expose styling via CSS custom properties and `::part()`.

# 6. Enforcement & Review

Use the project's existing validation gate first. Otherwise validate **rendered** output, because that is what browsers parse (tool setup, flags, and test design in `references/validation-tooling.md`):

```sh
vnu --Werror --skip-non-html rendered_pages/     # Nu Html Checker: nesting and content-model errors fail CI (flags from its docs; confirm with `vnu --help`)
uvx djlint --lint --profile=golang templates/    # template hygiene; pick the profile for the engine (jinja, django, golang, ...)
```

HTML5 tree-building parsers silently repair illegal nesting, so a test that parses and re-inspects the DOM cannot see the errors above; use the checker, or a tokenizer-level test.

Before declaring a markup change complete, answer:

- **No JS, no pointer:** With scripts blocked and only a keyboard, can the user still read, navigate, and submit everything this diff touches?
- **Validity:** Would the rendered output pass the checker — nesting, one `<main>`, a non-skipping heading outline, no interactive element inside another?
- **Controls:** Does every control have a visible bound label that matches its accessible name, the right `type`/`inputmode`/`autocomplete`, and an error that is announced and reachable?
- **Loading:** Which element is the LCP, is it discoverable in raw HTML with dimensions, and can anything this diff adds shift layout after first paint?
- **Trust:** Can any interpolated value reach the output without contextual escaping? Is every inline `<script>`/`<style>`, handler, or third-party URL covered by the CSP and SRI?
- **Discovery (public pages):** Does the raw HTML hold one absolute canonical that agrees with internal links, sitemap, and `og:url`? Does every value in structured data match the visible page?
- **Support:** Which features in the diff are tagged *(newly)* or *(limited)*, and what does the user get without each?
- **Scope:** Did the diff stay inside the project's existing templates, framework, and conventions?

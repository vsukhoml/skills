# HTML Validation, Template Linting & Conformance Tests

Load this when setting up or changing HTML validation, template linting, or rendered-output conformance tests. Use the project's existing gate when it has one. Pin releases by signature, checksum, or digest; never pipe an unverified installer into a shell (supply-chain security guidance).

## 1. Nu Html Checker (`vnu`): nesting and Living Standard validation

The reference checker for content-model errors: flow content in `<p>`, interactive content inside interactive content, invalid list and table children.

- **Get it:** release files at `https://github.com/validator/validator/releases` include `vnu.jar` and per-OS bundles (`vnu.linux.zip`, `vnu.osx.zip`, `vnu.windows.zip`) that carry their own Java runtime; each has a detached `.asc` signature (the `.md5`/`.sha1` files are not integrity protection on their own). A container image is published at `ghcr.io/validator/validator`; pin it by digest.
- **Run it on rendered output**, not on templates: template syntax is not HTML, and the checker must see what the browser will parse.

```sh
vnu --Werror --skip-non-html rendered_pages/
```

`--Werror` makes warnings fail the run and `--skip-non-html` ignores other file types in the directory. These flags are from the checker's documentation; they were **not executed** in the 2026-11-28 check, so run `vnu --help` once on the pinned version.

## 2. Rendered-output conformance tests

Write these in the project's own test framework and run them on every rendered route. Typical assertions:

- a skip link and exactly one `<main id="main">`;
- CSP SHA-256 hash parity for every inline `<style>` and `<script>` block;
- no inline event-handler attributes (`onclick=` and similar) and no `javascript:` URLs;
- no unescaped interpolation (render with hostile fixture values such as `"><script>` and assert they come out escaped);
- optionally, if the project strips comments from served assets, that embedded CSS/JS is non-empty and comment-free.

**Parser caveat:** spec-compliant HTML5 tree builders (for example `golang.org/x/net/html.Parse`, `html5ever`, `parse5`, `html5lib`) repair illegal nesting exactly as browsers do, so the resulting tree looks valid. To test nesting, either run `vnu` on rendered snapshots, or scan tokens (a tokenizer or SAX-style parser such as Go's `html.NewTokenizer` or Python's `html.parser.HTMLParser`) with your own open-element stack that rejects flow content in `<p>`, interactive in interactive, and invalid list or table children.

## 3. Complementary linters

- **djLint** (`https://github.com/djlint/djLint`): template hygiene for Jinja, Django, Go, Nunjucks, Handlebars, and other engines; choose the matching `--profile`. Verified 2026-11-28: `uvx djlint --lint --profile=golang templates/` runs and reported an `http://` link (H022) on a test template, but did **not** report a `<div>` inside `<p>`. It complements the checker and does not replace content-model validation.
- **Biome** (`https://github.com/biomejs/biome/releases`): useful for the CSS and JS that accompany the markup. Do not rely on it for HTML content-model nesting; pair it with `vnu` or a tokenizer-level test.
- **Node/pnpm repos:** `html-validate` (`https://html-validate.org`) or `markuplint` (`https://markuplint.dev`) give offline content-model and WAI-ARIA linting (`markuplint` also has parsers for JSX, Vue, and Svelte templates); add Playwright + `axe-core` on rendered routes for accessibility checks.

```sh
vnu --Werror --skip-non-html rendered_pages/     # nesting and spec errors fail CI
uvx djlint --lint --profile=golang templates/    # template hygiene
biome check .                                    # companion CSS and JS formatting + linting
```

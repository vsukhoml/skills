# CSS Build, Minification, Delivery & Lint Toolchain

Load this when writing or changing a CSS bundling, minification, pre-compression, or critical-CSS step, or when setting up the lint/CI gate. Use the project's existing pipeline when it has one; this file describes a low-dependency default.

## Bundling and source layout

- Keep modular, commented source sheets (for example `tokens.css` → `base.css` → `components.css`) and concatenate them in explicit cascade order into a single build-time bundle (`dist/style.css`). The concatenation order is part of the cascade contract: keep it in one reviewed list.
- Do not ship CSS `@import` chains; resolve them at build time.

## Minification

- **Never merge or reorder rules across cascade boundaries.** Rule reordering silently breaks theme and override precedence for about 1% of compressed size.
- Prefer a spec-accurate parser in a single compiled binary (`lightningcss`, `biome`) over a regex or whitespace minifier and over a large Node/PostCSS plugin graph.
- A hand-written whitespace minifier is acceptable only for a tiny, fully controlled stylesheet, and only if the build checks its own assumptions and fails otherwise (for example: whitespace inside `calc()`, descendant combinators before pseudo-classes, and punctuation inside strings must survive).
- Lightning CSS transpiles for the `--targets` you pass: with `">= 0.25%"` it rewrote `light-dark()` and `oklch()` into fallback forms in a test run (2026-11-28). Set targets from the project's support policy, and review the output when a modern feature must stay untouched.

## Compression and caching

- Pre-compress the bundle at build time (`style.css.gz`, `style.css.br`) so serving static CSS costs no per-request CPU. Make the output deterministic (fixed `mtime=0`, stable file order) so builds are reproducible and cache keys are stable.

## Critical CSS

- Inline a compact critical bundle (`~2–14 KB` gzipped) into `<head><style>` when it removes a render-blocking round trip before LCP.
- Register the exact SHA-256 hash of each inline block in the CSP (web-app security guidance); compute the hash from the same bytes the server emits.

## Optional: comment-free served assets

Some projects strip maintainer comments from served CSS so internal notes do not reach public bundles. If the project has that policy, keep comments in source, strip them in the build, and add a CI test that asserts served and inlined CSS is non-empty and comment-free. It is a project choice, not a general requirement (license comments may need to stay).

## Lint and format toolchain

Choose the lowest-dependency tool that fits the stack. Never pipe an unverified installer into a shell; pin release checksums or lockfiles (supply-chain security guidance).

- **Biome** (formatter + CSS/JS/TS/JSON linter, single binary): download a verified release binary from `https://github.com/biomejs/biome/releases`, or pin `@biomejs/biome` in a locked `pnpm`/`npm` repo. Verified on 2.6.9 (2026-11-28): `biome check .` reports formatting and lint findings, and `!important` is reported by `lint/complexity/noImportantStyles` as a **warning**, so add `--error-on-warnings` in CI. Other rule coverage (duplicate properties, invalid at-rules, descending specificity) depends on the Biome version and config; confirm on the project's version.
- **Lightning CSS** (parser, bundler, minifier, target-aware transpiler): `cargo install --locked lightningcss --features cli` (`https://github.com/parcel-bundler/lightningcss`), or a locked `lightningcss-cli` in Node repos. Verified CLI options: `--minify`, `--targets <browserslist query>`, `--browserslist`, `--bundle`, `-o/--output-file`, `-d/--output-dir`, `--sourcemap`.
- **Stylelint** (npm, optional): add only when project-specific architectural rules (banning raw color literals, token-naming patterns) go beyond what Biome offers.

```sh
biome check --error-on-warnings .
lightningcss --minify --targets ">= 0.25%" dist/style.css -o dist/style.min.css   # replace the query with the project's browser targets
```

Useful build/test conformance checks beyond linting: CSP hash parity for inlined `<style>`, no `!important` outside a documented allowlist, and (if adopted) the comment-free check above.

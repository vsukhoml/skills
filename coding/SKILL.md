---
name: coding
description: >-
  Coding standards for C/C++, Go, Python, Rust, TypeScript/JS, Kotlin/Android,
  HTML, and CSS. Use whenever writing, editing, or reviewing code, markup,
  templates, or build/config files, even for small edits.
last_updated: 2026-12-07
---

# Language Coding Standards (`coding`)

The standards live in one file per language under `references/`. This file
routes to them and holds the few rules every language shares. It is not enough
to write code from: read the language file first.

## Step 1: Read the language file

Before the first edit or review comment in a language, read its file in full.
If a file is no longer in context (for example after compaction), read it
again before the next edit.

A change that spans languages reads each language's file. A JSX or TSX
component needs `ts.md` and `html.md`. A Vue or Svelte component needs the TS,
HTML, and CSS files. A Rust crate with a C header needs `rust.md` and `c.md`.

Each language file lists its topic files and when to load them. Load a topic
file only when that trigger fires. Topic files are in `references/` too.

| Files touched | Read in full | Topic files |
| --- | --- | --- |
| `.c`, `.h`, C++ (`.cpp`, `.cc`, `.cxx`, `.hpp`, `.hh`), Make, CMake, meson | `references/c.md` | `c-performance-and-simd.md`, `c-embedded-and-code-size.md` |
| `.go`, `go.mod`, TinyGo, Go WebAssembly | `references/go.md` | `go-profiling-and-pgo.md`, `go-code-size-wasm-tinygo.md` |
| `.py`, `pyproject.toml`, uv or pip lockfiles, Cython, PyO3 bindings | `references/python.md` | `python-removed-and-deprecated-apis.md`, `python-wasm-and-native-extensions.md` |
| `.rs`, `Cargo.toml`, `clippy.toml` | `references/rust.md` | `rust-code-size-and-layout.md`, `rust-lints-and-profiles.md`, `rust-async-and-ffi.md` |
| `.ts`, `.tsx`, `.mts`, `.cts`, `.js`, `.jsx`, `.mjs`, `.cjs`, `package.json`, `tsconfig.json` | `references/ts.md` | `ts-browser-dom-and-rendering.md`, `ts-browser-agent-and-auth-apis.md`, `ts-profiling-and-engine-diagnostics.md` |
| `.kt`, `.kts`, `libs.versions.toml`, Compose, Wear OS, KMP | `references/kotlin.md` | `kotlin-keystore-and-data-protection.md`, `kotlin-r8-ndk-jni.md`, `kotlin-wear-and-large-screens.md` |
| `.html`, server templates, JSX/Vue/Svelte markup, forms, page metadata, JSON-LD | `references/html.md` | `html-feature-support.md`, `html-validation-tooling.md`, `html-search-metadata.md`, `html-installable-web-apps.md`, `html-webmcp-declarative-forms.md` |
| `.css`, Sass/Less, design tokens, Tailwind, CSS-in-JS | `references/css.md` | `css-feature-support.md`, `css-build-and-delivery.md` |

*Table 1: Language files and their on-demand topic files.*

No file covers the language? Apply Step 2 and the project's own conventions,
and do not borrow another language's file. SQL schemas and migrations belong
to the data-modeling and storage guidance, and Dockerfiles to the container
image optimization guidance.

## Step 2: Shared rules for every language

The language file is more specific and wins where the two differ.

1. **Precedence.** Project architecture docs and the code's own docs come
   first, then the language file, then the language's public style guide, then
   the formatter. Never argue about what the formatter settles.
2. **The project's versions govern.** Its language standard or edition,
   toolchain, `minSdk`, and browser support target decide which rules apply.
   On an older target use the language file's fallback. Never raise a version,
   add a plugin, or migrate a framework, preprocessor, or build tool as a side
   effect of another change. Propose it separately.
3. **Proportionality.** Security, input-validation, error-handling, and
   concurrency rules apply to all code. Allocation, layout, SIMD, and code-size
   rules apply to measured hot paths and constrained targets. Elsewhere, match
   the surrounding code and write the plainest correct version.
4. **Validate once at the trust boundary.** Parse, range-check, and convert
   external input into a typed value at entry. Code past that gate relies on
   the type instead of parsing the input again.
5. **KISS, YAGNI, MVP.** Do not add abstraction layers, configuration knobs,
   or extension points until a concrete caller requires them. Iterate on
   working versions.
6. **Earn every dependency.** Use the platform and standard library first. A
   new dependency needs a reason that a short local function cannot meet, and
   goes through the project's lockfile.
7. **Comments explain *why* in plain English.** Write self-contained comments
   that state the reason for an invariant, numeric bound, or edge-case guard so
   a reader understands the code without opening external docs. Never put
   opaque spec, requirement, or decision IDs (`SPEC-*`, `REQ-*`, `INV-*`,
   `DEC-*`, `ADR-*`, or `Governing:` tags) in production code comments — keep
   ID citations in tests and commit messages.

## Step 3: Verify and review

- Before calling a change done, run the project's existing gate. If it has
  none, run the commands in the language file's enforcement or verification
  section that fit the change.
- When reviewing, walk the language file's review checklist for every
  language in the diff.

## Related guidance

Guidance from sibling skills, used when present (this skill works without it):

- Test-driven development (red-green-refactor): test-first slices.
- API design guidance: public signatures and error contracts.
- Performance-engineering guidance: profiling and benchmarks.
- Release binary hardening and supply-chain security guidance: release
  compiler flags, lockfiles, and pinned downloads.
- Web-app security guidance: headers, CSP, and CSRF.
- UI design and review guidance: the visual and interaction thresholds the
  HTML and CSS files quote.
- Code readability guidance: comment review.

# Personal Skills for Coding Agents

A curated suite of **first-principles engineering skills** for AI coding agents across the full software lifecycle: product discovery and strategy, pre-code specification and premise fact-checking, language-specific systems guidelines, data modeling, API and UI/CLI design, test-driven development, formal verification, scientific debugging, performance engineering, brownfield refactoring, container and release engineering, host/service/supply-chain/binary security hardening, plain-English technical documentation, and invention discovery / patent drafting.

## Design Principles

- **Flat 1-level layout:** Every skill lives at `<skill-dir>/SKILL.md` (with optional `references/` and `scripts/` subdirectories), ready to symlink directly into `~/.gemini/config/skills/`, `~/.claude/skills/`, or `.agents/skills/`.
- **Modular subgroup isolation:** Multi-skill families (`specs*` + `dev-loop`, `ui*`, `harden*`) route cleanly within their own family while standalone skills carry no hard cross-skill dependencies (handoffs to sibling skills are optional), so any individual skill or family installs independently. The one hard dependency: `dev-loop` runs `specs/scripts/specctl.py`, so install it together with `specs`.
- **Mechanical sympathy & minimalism:** Challenges unnecessary services, databases, frameworks, and dependencies first; pairs architectural guidelines with deterministic verification gates.

## Software Lifecycle Map

The diagram below shows how the skill families connect from specification and formal modeling through the gated development loop and production hardening.

```mermaid
flowchart TD
  S["Specify and Decide"] -->|"capability contracts"| D["Model and Design"]
  D -->|"frozen invariants"| C["Execute Dev Loop"]
  C -->|"candidate increment"| V["Review and Tune"]
  V -->|"verified release"| H["Harden and Ship"]
  C -.->|"contradiction or pivot"| S
```

*Figure 1: Each stage pairs first-principles constraints with deterministic verification, escalating contradictions back to the Decision Log.*

---

## Skill Catalog (28 Skills)

### 1. Specification-Driven Engineering & Development Loop (`specs` + `dev-loop` — 5 Skills)

| Skill | Role & Scope |
| --- | --- |
| [specs](specs/SKILL.md) | Outer-loop SDD umbrella: capability-scoped living specs (`SPEC-NNNN`), EARS traceability (`REQ-<cap>-NNNN`, `INV-<cap>-NNNN`, `ASM-<cap>-NNNN`), `scripts/specctl.py` CLI, plus on-demand playbooks for read-only ideation & brownfield gap audits (`references/explore.md`), adversarial premise grilling & contradiction re-alignment (`references/grill.md`), and the two-tier unified `DEC-NNNN` Decision Log (`references/decide.md`). |
| [dev-loop](dev-loop/SKILL.md) | Inner-loop SDD umbrella. A short core runs the session loop from `specctl.py status` and the code-wave loop, and loads one stage reference at a time: decomposition with a deterministic plan check (`references/decompose.md`), pre-code `formal-verification` models and `brake` gates (`references/formal-and-brake.md`, `references/guardrails-and-gates.md`, `references/gate-templates.md`), closeout and security remediation (`references/closeout.md`), contradiction escalation (`references/contradictions.md`), and `.worktrees/` preparation (`references/worktrees-and-repo-prep.md`). Parallel waves of `3+` slices are claimed with `specctl.py claim`. Each slice goes to a `slice-implementer` subagent that inherits the project's tools, skills, and `AGENTS.md`, and in Claude Code starts with `tdd` loaded (`assets/slice-implementer.md` for Claude Code, `assets/slice-implementer.agy.md` for Antigravity). Its one-line prompt fetches its handoff, and `scripts/subagent_probe.py` checks that each CLI still gives it those. Project-specific stack rules come from a short `docs/agents/implementer.md` (`assets/implementer-rules.md`). Each slice is checked with `slice-check --run-gates` on the exact commit that merges. |
| [specs-gtm](specs-gtm/SKILL.md) | Commercial, regulatory, privacy/AI-data-use, SPDX licensing, SLO, support, and App Store / Play Store readiness. |
| [specs-telemetry](specs-telemetry/SKILL.md) | Hardware-to-cloud observability: tokenized MCU `.noinit` rings, flash/battery budgets, PII-safe wide events, and traces. |
| [specs-readability](specs-readability/SKILL.md) | Idiomatic readability, high-signal `"why"` comments, API contract docs, and `Governing:` traceability review. |

### 2. Language & Platform Guidelines (`coding` — 1 Skill)

[coding](coding/SKILL.md) points each edit at the language files it touches, under `references/`, and holds the rules every language shares: precedence, the project's versions, proportionality, trust-boundary validation, KISS/YAGNI, and earning dependencies. Each language file lists its own topic files, loaded on demand.

| Language file | Role & Scope |
| --- | --- |
| [c.md](coding/references/c.md) | C23 (C11/C99 fallbacks) and embedded/HPC C-style C++: UB and untrusted-input gates, ownership and arenas, sanitizer/fuzz build gates; references for SIMD/lock-free performance and embedded/code size. |
| [css.md](coding/references/css.md) | Modern browser-native CSS: `@layer`/`:has()` cascade control, OKLCh + `light-dark()` tokens, Grid/Subgrid/Container Queries, compositor motion, support-tier tagging with fallbacks, and a build/delivery reference. |
| [go.md](coding/references/go.md) | Go systems guidelines: goroutine lifecycle, escape/allocation control, HTTP/SSRF hardening; references for profiling/PGO and code size, TinyGo, and WebAssembly. |
| [html.md](coding/references/html.md) | Semantic HTML & web forms: native `<dialog>`/`[popover]`/`<details>`/`inert`, autofill and global input hygiene, LCP/CLS media rules, strict-CSP markup, canonical/indexing/AI-snippet/link-preview metadata and JSON-LD structured data, support-tier tagging, and validation tooling. |
| [kotlin.md](coding/references/kotlin.md) | Kotlin 2.x & Android: pure `domain`/`commonMain` cores, coroutines and flows, Compose state/side effects/skipping, lifecycle and process death; references for Keystore, R8/NDK/JNI, and Wear OS/large screens. |
| [python.md](coding/references/python.md) | Python 3.14+ (3.15-aware: lazy imports, UTF-8 default, `profiling.sampling`): boundary validation, strict typing, `asyncio` structured concurrency, hot-path memory discipline (`__slots__`, `memoryview`), and `uv` hash-locked supply chain. |
| [rust.md](coding/references/rust.md) | Rust 2024 ownership, borrowed-view APIs, panic-free arithmetic and checked casts, `unsafe`/Miri proofs, and Cargo supply chain; references for code size/layout, lints/profiles, and async/FFI. |
| [ts.md](coding/references/ts.md) | TypeScript 6/7 (floor `5.8`) and JavaScript: runtime boundary parsing, strict erasable-syntax tsconfig, async/cancellation and stream discipline, browser XSS/`postMessage`/Trusted Types, V8 hot-path rules, Google TS Style, and mock-free tests. |

### 3. Architecture, Storage, APIs & Release Engineering (4 Skills)

| Skill | Role & Scope |
| --- | --- |
| [data-modeling](data-modeling/SKILL.md) | Files-first 5-rung storage escalation ladder (OS files $\to$ SQLite/DuckDB $\to$ PostgreSQL/ClickHouse), entity minimalism, and zero-downtime DDL. |
| [api-design](api-design/SKILL.md) | Two-horizon RFC 9457 errors for LLM self-correction with zero internal disclosure, strict unknown-field rejection, batching, and idempotency. |
| [docker-opt](docker-opt/SKILL.md) | Multi-stage Dockerfiles, minimal base images (`scratch`, Distroless, Wolfi, Chiseled), BuildKit caching, and runtime least privilege. |
| [release-engineering](release-engineering/SKILL.md) | Hermetic bit-for-bit reproducible builds, artifact size budgets, 4-rung CI/CD actuation ladder, canary physics, and sub-minute rollback. |

### 4. UI, CLI & Human-Factors Engineering (`ui` — 1 Skill)

[ui](ui/SKILL.md) routes each task across CLI, TUI, Desktop (Qt/GTK/WinUI/egui), Mobile (Compose/SwiftUI), and Web to the aspect files it touches, under `references/`, in priority order (workflow, responsiveness, and accessibility before visual polish). It holds the rules every aspect shares, the build sequence, and the audit rules with their `HIGH`-on-sight triggers. `references/review-and-audit.md` covers diff audits, a rendered sweep at fixed sizes, and a fresh-context visual review. Each aspect file names its own topic file, loaded on demand.

| Aspect file | Role & Scope |
| --- | --- |
| [ergonomics.md](ui/references/ergonomics.md) | Critical User Journeys (CUJs), Fitts's/Hick's/KLM-GOMS interaction budgets, addressable state, and Poka-Yoke mistake-proofing. |
| [cli.md](ui/references/cli.md) | Dual-audience human TTY vs. pipe/agent CLI design (`stdout` data vs. `stderr` diagnostics, `--json`/`--plain`, `--dry-run`, exit codes). |
| [performance.md](ui/references/performance.md) | `60/120 Hz` frame-budget engineering, `10^4–10^8` row virtualization, off-thread snapshots, stream conflation, and chart LOD decimation. |
| [accessibility.md](ui/references/accessibility.md) | Platform accessibility trees (`Name`, `Role`, `State`, `Actions`), 100% keyboard roving focus, modal containment, and WCAG 2.2 AA. |
| [layout.md](ui/references/layout.md) | Gestalt proximity ratios, low-noise containment, shared alignment axes, adaptive split panes, RTL mirroring, and string-growth resilience. |
| [typography.md](ui/references/typography.md) | Semantic type scales, tabular numerals (`tnum`), UTF-8/`NFC`/`UAX #29` grapheme safety, BiDi isolation, and copyable data text. |
| [colors.md](ui/references/colors.md) | Perceptual OKLCh/OKLab ramps, semantic/dataviz tokens, WCAG 2.2 + APCA contrast gates, and `scripts/oklch_palette.py` compile-time codegen. |

### 5. Verification, Debugging, Performance & Refactoring (6 Skills)

| Skill | Role & Scope |
| --- | --- |
| [tdd](tdd/SKILL.md) | Vertical-slice red-green-refactor loop at public module seams, golden-oracle tests, and anti-tautological assertions. |
| [formal-verification](formal-verification/SKILL.md) | Kernel isolation, 7-part formal specification contracts (assumptions, state, guards vs. caller preconditions, postconditions, frames, variants/fairness, non-vacuity), representation routing (`Z3`, `Alloy`, `TLA+` via `TLC`/`warpspec`/`Apalache`, `Quint`, `Kani`/`CBMC`, `Dafny`/`Verus`/`Frama-C`, `Lean 4`), `scripts/proof_gate.py`, and spec-to-code bridges. |
| [code-review](code-review/SKILL.md) | Structural guardrail execution followed by parallel cold-diff specialist subagents across Correctness, Spec Conformance, Module Depth, and Domain Gates. |
| [debug](debug/SKILL.md) | Three-horizon defect prevention by construction, design for debuggability (`Clock`/`Rng` seams, `check_rep()`), and hypothesis-driven crash/race forensics. |
| [perf-engineering](perf-engineering/SKILL.md) | Speed-of-light & Amdahl/Roofline/USL bounds, CPU/off-CPU/PMU profiling, anti-gaming `ABBA` benchmarks, and open-loop load testing; references for assembly reading, `llvm-mca` simulation and SIMD, and Rust tuning with PGO. |
| [refactoring](refactoring/SKILL.md) | Brownfield Behavioral Contract Ledger (Hyrum's Law), boundary characterization + sabotage gate, module deepening, Mikado Method, and Strangler Fig. |

### 6. Security & Infrastructure Hardening (`harden` Suite + Web — 4 Skills)

| Skill | Role & Scope |
| --- | --- |
| [harden](harden/SKILL.md) | Linux server hardening in one skill: core principles, adversary model, agent operator-safety rules, and the lockout-safe timed-rollback change protocol, with one reference per topic loaded on demand — read-only audit (`scripts/audit.sh`, attack paths, drift), host baseline, SSH and VPN admin plane, nftables firewall and egress tiers, Docker, data stores and proxies, control plane — plus drop-in config templates under `assets/`. |
| [harden-supply-chain](harden-supply-chain/SKILL.md) | Per-repo `Signed-By` APT/RPM pinning, verified binary downloads, hash-locked/cooled language deps, cosign/SLSA, and GitHub Actions hardening. |
| [harden-build](harden-build/SKILL.md) | Production ELF, Mach-O, and PE mitigations (`PIE`, Full `RELRO`, `FORTIFY=3`, `CET`/`PAC+BTI`, LTO `CFI`, `/GS`/`/guard:cf`), `scripts/check-elf.sh`, and references for compiler flags, fuzzing/coverage/mutation, and formal tooling. |
| [web-hardening](web-hardening/SKILL.md) | Centralized HTTP security headers, session-bound CSRF with explicit exemption tables, hash-allowlisted CSP + Trusted Types, XSSI, BREACH scoping, object-level authorization sweeps, SSRF-safe clients, and session lifecycle. |


### 7. Technical Writing & Domain Reference Tools (`tech-docs` + References — 3 Skills)

| Skill | Role & Scope |
| --- | --- |
| [tech-docs](tech-docs/SKILL.md) | Technical-writing umbrella. A short router sends each task to its sub-type file under `references/` (a task that spans sub-types reads each one) and holds the accuracy limits all sub-types share. Writing (`references/writing.md`, `R1`–`R32`): decision docs (specs, ADRs, RFCs) and developer/operator docs (READMEs, runbooks, references), scoped structural restructuring, native Google Docs code blocks. Diagrams (`references/diagrams.md`, `D1`–`D11`): source-backed Mermaid and Graphviz DOT (spatial value, cognitive-load limits, parent-child decomposition, ID-free labels, Okabe-Ito red-green-safe palette). Comments (`references/comments.md`, `C1`–`C14`): Google Docs margin comments and Suggesting-mode triage (`282 px` sidebar geometry, anchor safety, selective resolution). Review rounds (`references/review-round.md`, `RR1`–`RR10`): daily or iterative Google Docs review rounds (watchlist + 3-day Drive discovery, cumulative `ack` diffs, staleness radar, 3-axis action queues). Each sub-type has its own script in `scripts/`. |
| [library-search](library-search/SKILL.md) | Full-text Recoll search and page-level extraction across the curated local `~/library` of books, papers, datasheets, and standards (`libsearch.py`). |
| [schwab-api](schwab-api/SKILL.md) | Three-legged OAuth 2.0, account/order REST endpoints, WebSocket streaming, and TypeScript schemas for the Charles Schwab Trading API. |

### 8. Product Strategy, Marketing, Invention Discovery & Patent Drafting (4 Skills)

| Skill | Role & Scope |
| --- | --- |
| [product-management](product-management/SKILL.md) | Principal PM lifecycle partner (`-1 -> 0` opportunity sensing and ACH disconfirmation through CUJs, PRDs/PCBs, go-to-market and market entry (ICP, segment ranking, win/loss, claims readiness), launch readiness, funnel/drift audits, and reverse-launch EOL). |
| [marketing](marketing/SKILL.md) | Evidence-led marketing execution on top of the `product-management` ICP, positioning, and proof ledger: page and ad copy, shareable content (memes, useful and educational pieces, free diagnostics, benchmarks), first-screen page checks, SEO briefs, Search Console / platform-property / AI-search export audits, and AI-answer visibility, funnel bottleneck diagnosis, paid plans with stop rules and incrementality pause tests, and referral, viral-loop, promotion, event, and gatekeeper-channel design with reproduction-rate arithmetic, holdout tests, and a refusal list. |
| [discovering-inventions](discovering-inventions/SKILL.md) | Retrospective codebase/spec mining (Mode A) and human-led TRIZ/SIT co-invention workshops (Mode B) with a 5-gate triage funnel, `scripts/mine_signals.py`, and `scripts/portfolio_lint.py`. |
| [writing-patents](writing-patents/SKILL.md) | Stage 1 idea grilling and 7-section invention disclosures, Stage 2 self-filed USPTO Patent Center DOCX + `37 CFR 1.84` drawings PDF packages, post-filing/PCT playbooks, and deterministic lint/export/docket scripts. |

---

## Installation

I don't want to maintain it as plugins, so installation is manual.
Symlink the repository (or individual `<skill-dir>/` folders) into your agent harness's skills directory:

```bash
# Antigravity / Gemini CLI
ln -s /path/to/skills ~/.gemini/config/skills

# Claude Code
ln -s /path/to/skills ~/.claude/skills
```

## Bundled Verification Scripts

Several skills include CLI tools for deterministic verification. Every script under `scripts/` is executable (`chmod +x`) with a hardened shebang (`#!/usr/bin/env -S python3 -P -B` — safe `sys.path` plus zero `__pycache__/*.pyc` writes — or `#!/usr/bin/env bash`), and every skill prescribes **running its bundled scripts directly by literal resolved path with zero variables, zero interpreter prefixes (`python3`/`bash`/`sh`), and zero shell chaining (`&&`, `||`, `;`, `|`, `cd &&`)** so narrow full-string permission rules match `argv[0]` cleanly (`Deny > Ask > Allow` — ensure no blanket `ask` rule such as `command(*)` overrides these `allow` entries). Commands that run on another host inside an `ssh` argument, such as the `harden` remote audit, are outside this rule.

**Requirements:** The Python shebang needs Python 3.11+ (for `-P`) and an `env` that supports `-S` (GNU coreutils 8.30+, macOS, and the BSDs do). Ubuntu 22.04 ships Python 3.10, and BusyBox `env` (Alpine) may lack `-S`: there, install a newer Python or GNU coreutils rather than adding a `python3` prefix.

```text
# Antigravity CLI (/permissions -> Global Allowlist, or ~/.gemini/antigravity-cli/settings.json):
command(regex:^/home/<user>/(\.gemini/config/skills|\.claude/skills|experimental/skills)/[a-z0-9-]+/scripts/[a-z0-9_-]+\.(py|sh)( [^\n;&|><`$]*)?$)
command(regex:^mypy( [^\n;&|><`$]*)?$)
command(regex:^shellcheck( [^\n;&|><`$]*)?$)
command(regex:^git (-C [^\s;&|><`$]+ )?(status|diff|log|show)( [^\n;&|><`$]*)?$)

# Claude Code (~/.claude/settings.json -> permissions.allow):
"Bash(/home/<user>/.claude/skills/*/scripts/*)"
```

All scripts use only the Python standard library or POSIX shell, except `build_drawings_pdf.py`, which also needs Graphviz, `pdflatex`, Ghostscript, and Poppler:

| Script | Purpose |
| --- | --- |
| [specs/scripts/specctl.py](specs/scripts/specctl.py) | Scaffolds capability-scoped living specs, appends Tier-1/Tier-2 `DEC-NNNN` decisions as `proposed` until the user's verdict (`resolve`), cascades item-scoped `suspect` invalidation on acceptance with Git-native `impact` detection (each re-queued node records which decision changed which of its items, and its handoff opens with that), re-queues on `ack` or, with `--delta`, keeps finished nodes `done` and adds a small delta node for the changed items, lists approved items no node plans with a ready `dag-add` command, refuses to approve specs that still hold template text, open markers, or unaccepted governing decisions, computes milestone/priority WBS DAG waves (`docs/dag.jsonl` -> gitignored `BACKLOG.md`) with a legal-transition table and `plan-check`, marks a spec `implemented` once its DAG work is done or skipped and every requirement is covered (tests on lean specs; tests plus source `Governing:` comments on hardened ones, the default when `track:` is absent), answers session start with one `status` call (stage, repo readiness, blocking findings, open decisions, open claims, and the next command), synthesizes compact active `brief` packets, `claim`s ready nodes whose targets overlap no in-progress work and gives each a one-line implementer prompt whose `brief --handoff` command prints the node's handoff (contract, scope, done criteria, the project's stack rules, pointers), checks a finished slice before merge with `slice-check` (files other slices hold, spec-spine edits, scope drift, commit subjects, `slice_line_budget`, `escalate` rules the user approves, and stale slices whose node is not open or whose commits predate a re-queue) and, with `--run-gates`, runs its gates on the exact commit a fast-forward lands, which `transition` then reuses, offers a `stop-cord` SubagentStop hook that sends a failing slice implementer back up to 3 times, reports first-pass yield in `status`, runs two-speed `docs/gates.json` checks (with `@specctl`, `@doc_lint`, and `@diagram_lint` command aliases), and enforces `SP001`–`SP014` traceability, waiver-expiry, and track gates. When `HELMDESK_AGENT` is set, it claims through the helmdesk desk and records desk answers (`resolve --desk-item`; only the operator accepts Tier 2), per `references/decision-desk.md`. |
| [specs/scripts/desk_contract.py](specs/scripts/desk_contract.py) | Writes or checks `specs/assets/desk-contract.json`: `specctl.py`'s answers on fixed glob-overlap, claim, stage, ready-node, wave, spec-gate, and coverage cases, which helmdesk vendors for its contract test. |
| [tech-docs/scripts/doc_lint.py](tech-docs/scripts/doc_lint.py) | Lints Markdown against measurable `R1`–`R32` prose/table/code/link rules and `--compare ORIG REVISED` (`--allow-restructure`) preservation limits. |
| [tech-docs/scripts/diagram_lint.py](tech-docs/scripts/diagram_lint.py) | Lints Markdown, `.mmd`, and `.dot` files against `D1`–`D11` source-backed diagram, capacity, label, and colorblind-safe palette rules. |
| [tech-docs/scripts/comment_lint.py](tech-docs/scripts/comment_lint.py) | Lints staged JSON or Markdown Google Docs comments and Triage replies against `C1`–`C14` payload, folding, prefix, anchor, emoji, and mention rules. |
| [tech-docs/scripts/review_round_collect.py](tech-docs/scripts/review_round_collect.py) | Read-only Google Drive/Docs/Calendar collector computing cumulative `ack` diffs, reply sentiment, business-day/OOO staleness warnings, and lint runs of the `doc_lint.py` and `diagram_lint.py` scripts beside it. |
| [ui/scripts/oklch_palette.py](ui/scripts/oklch_palette.py) | Generates perceptual OKLCh ramps, verifies WCAG 2.2 + APCA contrast & sRGB gamut clamping, and emits Rust/C++/Go/CSS constants. |
| [library-search/scripts/searchlib.sh](library-search/scripts/searchlib.sh) | Direct executable wrapper invoking `~/library/.tools/libsearch.py` via system `/usr/bin/python3 -P` so Recoll C bindings resolve regardless of active virtualenvs or interpreter-blocking policies. |
| [harden/scripts/audit.sh](harden/scripts/audit.sh) | Read-only Linux host, listener, firewall, sshd, sysctl, SUID, storage/NFS/SMB/LUKS/dump, ELF mitigation, and Docker security evidence collector (`--deep` optional). |
| [harden-build/scripts/check-elf.sh](harden-build/scripts/check-elf.sh) | Audits ELF binaries and shared libraries for `PIE`, Full `RELRO`, `NX`, `TEXTREL`, unsafe `RPATH`/`RUNPATH`, `FORTIFY`, `CET`/`PAC+BTI`, `CFI`, `buildid`, and leaked sanitizer runtimes. |
| [formal-verification/scripts/proof_gate.py](formal-verification/scripts/proof_gate.py) | Audits formal specs, proofs, solver scripts, and prover run commands (`.lean`, `.dfy`, `.rs`, `.tla`/`.cfg`, `.qnt`, `.als`, `.c`/`.h`, `.py`, `.sh`, Makefiles, CI YAML) for `FV000`–`FV016`: `sorry`/`sorryAx`/`admit`/`axiom`/`assume`/`OMITTED` loopholes, Lean elaborator/codegen hooks (`initialize`/`builtin_initialize`/`@[csimp]`/`@[extern]`/`@[implemented_by]`) and `opaque`/`partial` hides, untranslated PlusCal blocks, bodyless Dafny axioms, disabled CBMC/Kani unwinding or unsound `warpspec` CLI flags, vacuous checks, unannotated TLC `.cfg` `CHECK_DEADLOCK FALSE`/`VIEW`/`SYMMETRY` shortcuts, non-machine-closed or deterministic-`CHOOSE` TLA+ traps, and `--freeze` / `--check-frozen` spec tampering (fails closed; lists every waiver and emits `tainted`/`taint_reasons` in `--json`). |
| [discovering-inventions/scripts/mine_signals.py](discovering-inventions/scripts/mine_signals.py) | Scans repositories, design docs, and git history for constraint collisions, workarounds, and architectural deltas to produce Mode A reading lead sheets. |
| [discovering-inventions/scripts/portfolio_lint.py](discovering-inventions/scripts/portfolio_lint.py) | Lints invention portfolios and 1-page Invention Briefs for required sections, human-conception records (`90 FR 54636`), premise labels, bar dates, and search-scope firewalls. |
| [writing-patents/scripts/patent_lint.py](writing-patents/scripts/patent_lint.py) | Lints Stage 1 disclosures/working notes and Stage 2 claims, specifications, provisionals, and Office-action replies against USPTO drafting and claim rules. |
| [writing-patents/scripts/export_uspto_docx.py](writing-patents/scripts/export_uspto_docx.py) | Exports Patent Center-compliant `.docx` packages (and `--amendment` replies) using allowlisted fonts and clean OpenXML with offline fidelity validation. |
| [writing-patents/scripts/build_drawings_pdf.py](writing-patents/scripts/build_drawings_pdf.py) | Compiles Mermaid/DOT figures into monochrome `37 CFR 1.84` PDF sheets with margin, font-embedding, text-height, and numeral cross-check validation. |
| [writing-patents/scripts/patent_docket.py](writing-patents/scripts/patent_docket.py) | Computes US and PCT patent prosecution, priority, maintenance, and response deadlines with weekend/federal-holiday rollover (`35 U.S.C. § 21(b)`). |
| [writing-patents/scripts/law_currency_check.py](writing-patents/scripts/law_currency_check.py) | Audits `law_currency.md` and `law_currency_post_filing.md` for malformed entries, stale volatile rules, unverified citations, and unlogged legal references. |

## License

MIT — see [LICENSE](LICENSE).

# Personal Skills for Coding Agents

A curated suite of **first-principles engineering skills** for AI coding agents across the full software lifecycle: product discovery and strategy, pre-code specification and premise fact-checking, language-specific systems guidelines, data modeling, API and UI/CLI design, test-driven development, formal verification, scientific debugging, performance engineering, brownfield refactoring, container and release engineering, host/service/supply-chain/binary security hardening, plain-English technical documentation, and invention discovery / patent drafting.

## Design Principles

- **Flat 1-level layout:** Every skill lives at `<skill-dir>/SKILL.md` (with optional `references/` and `scripts/` subdirectories), ready to symlink directly into `~/.gemini/config/skills/`, `~/.claude/skills/`, or `.agents/skills/`.
- **Modular subgroup isolation:** Multi-skill families (`specs*`, `coding-*`, `ui*`, `harden*`) route cleanly within their own family while standalone skills carry no hard cross-skill dependencies (handoffs to sibling skills are optional), so any individual skill or family installs independently.
- **Mechanical sympathy & minimalism:** Challenges unnecessary services, databases, frameworks, and dependencies first; pairs architectural guidelines with deterministic verification gates.

## Software Lifecycle Map

The diagram below shows how the skill families connect from problem framing through production operations.

```mermaid
flowchart LR
  S["Specify & Fact-Check (specs*)"] --> D["Model & Design (data-modeling, api-design, ui*)"]
  D --> C["Build & Test (coding-*, tdd)"]
  C --> V["Verify, Debug & Tune (formal-verification, code-review, debug, perf, refactoring)"]
  V --> H["Harden & Ship (harden*, docker-opt, web-hardening, release-eng)"]
```

*Figure 1: Each stage pairs first-principles constraints with deterministic verification before advancing.*

---

## Skill Catalog (56 Skills)

### 1. Pre-Code Engineering Synthesis (`specs` Suite — 11 Skills)

| Skill | Role & Scope |
| --- | --- |
| [specs](specs/SKILL.md) | Core router, traceability spine (`SPEC-NNNN`, `REQ-NNNN`, `INV-NNNN`, `ASM-NNNN`), and `Situate -> Plan -> Establish -> Code -> Solidify` protocol. |
| [specs-explore](specs-explore/SKILL.md) | Read-only thinking partner for framing problems, surveying prior art, and comparing design options. |
| [specs-discover](specs-discover/SKILL.md) | Evidence-based documentation gap analysis for undocumented or brownfield codebases. |
| [specs-grill](specs-grill/SKILL.md) | Adversarial load-bearing premise fact-checker and round-by-round design-tree frontier interview. |
| [specs-adr](specs-adr/SKILL.md) | Proportional MADR Architecture Decision Records (`ADR-NNNN`) with pre-draft research and critic/advocate council. |
| [specs-gtm](specs-gtm/SKILL.md) | Commercial, regulatory, privacy/AI-data-use, SPDX licensing, SLO, support, and App Store / Play Store readiness. |
| [specs-telemetry](specs-telemetry/SKILL.md) | Hardware-to-cloud observability: tokenized MCU `.noinit` rings, flash/battery budgets, PII-safe wide events, and traces. |
| [specs-tools](specs-tools/SKILL.md) | Deterministic module-boundary, AST, license, and migration guardrails, golden oracles, and cold-diff domain gates. |
| [specs-plan](specs-plan/SKILL.md) | Dependency-ordered task DAG (`PLAN-NNNN`) with acceptance criteria, verification commands, and Generator–Critic review. |
| [specs-implement](specs-implement/SKILL.md) | Parallel isolated-worktree task execution with vertical-slice red-green seam tests and cold-diff gates. |
| [specs-readability](specs-readability/SKILL.md) | Idiomatic readability, high-signal `"why"` comments, API contract docs, and governing-comment traceability review. |

### 2. Language & Platform Guidelines (`coding-*` Family — 8 Skills)

| Skill | Role & Scope |
| --- | --- |
| [coding-c](coding-c/SKILL.md) | C23 (C11/C99 fallbacks) and embedded/HPC C-style C++: UB and untrusted-input gates, ownership and arenas, sanitizer/fuzz build gates; references for SIMD/lock-free performance and embedded/code size. |
| [coding-css](coding-css/SKILL.md) | Modern browser-native CSS: `@layer`/`:has()` cascade control, OKLCh + `light-dark()` tokens, Grid/Subgrid/Container Queries, compositor motion, support-tier tagging with fallbacks, and a build/delivery reference. |
| [coding-go](coding-go/SKILL.md) | Go systems guidelines: goroutine lifecycle, escape/allocation control, HTTP/SSRF hardening; references for profiling/PGO and code size, TinyGo, and WebAssembly. |
| [coding-html](coding-html/SKILL.md) | Semantic HTML & web forms: native `<dialog>`/`[popover]`/`<details>`/`inert`, autofill and global input hygiene, LCP/CLS media rules, strict-CSP markup, canonical/indexing/AI-snippet/link-preview metadata and JSON-LD structured data, support-tier tagging, and validation tooling. |
| [coding-kotlin](coding-kotlin/SKILL.md) | Kotlin 2.x & Android: pure `domain`/`commonMain` cores, coroutines and flows, Compose state/side effects/skipping, lifecycle and process death; references for Keystore, R8/NDK/JNI, and Wear OS/large screens. |
| [coding-python](coding-python/SKILL.md) | Python 3.14+ (3.15-aware: lazy imports, UTF-8 default, `profiling.sampling`): boundary validation, strict typing, `asyncio` structured concurrency, hot-path memory discipline (`__slots__`, `memoryview`), and `uv` hash-locked supply chain. |
| [coding-rust](coding-rust/SKILL.md) | Rust 2024 ownership, borrowed-view APIs, panic-free arithmetic and checked casts, `unsafe`/Miri proofs, and Cargo supply chain; references for code size/layout, lints/profiles, and async/FFI. |
| [coding-ts](coding-ts/SKILL.md) | TypeScript 6/7 (floor `5.8`) and JavaScript: runtime boundary parsing, strict erasable-syntax tsconfig, async/cancellation and stream discipline, browser XSS/`postMessage`/Trusted Types, V8 hot-path rules, Google TS Style, and mock-free tests. |

### 3. Architecture, Storage, APIs & Release Engineering (4 Skills)

| Skill | Role & Scope |
| --- | --- |
| [data-modeling](data-modeling/SKILL.md) | Files-first 5-rung storage escalation ladder (OS files $\to$ SQLite/DuckDB $\to$ PostgreSQL/ClickHouse), entity minimalism, and zero-downtime DDL. |
| [api-design](api-design/SKILL.md) | Two-horizon RFC 9457 errors for LLM self-correction with zero internal disclosure, strict unknown-field rejection, batching, and idempotency. |
| [docker-opt](docker-opt/SKILL.md) | Multi-stage Dockerfiles, minimal base images (`scratch`, Distroless, Wolfi, Chiseled), BuildKit caching, and runtime least privilege. |
| [release-engineering](release-engineering/SKILL.md) | Hermetic bit-for-bit reproducible builds, artifact size budgets, 4-rung CI/CD actuation ladder, canary physics, and sub-minute rollback. |

### 4. UI, CLI & Human-Factors Engineering (`ui` Suite — 8 Skills)

| Skill | Role & Scope |
| --- | --- |
| [ui](ui/SKILL.md) | Cross-stack UI architecture and diff-audit router across CLI, TUI, Desktop (Qt/GTK/WinUI/egui), Mobile (Compose/SwiftUI), and Web; reference for diff audits, a rendered sweep at fixed sizes, and a fresh-context visual review. |
| [ui-ergonomics](ui-ergonomics/SKILL.md) | Critical User Journeys (CUJs), Fitts's/Hick's/KLM-GOMS interaction budgets, addressable state, and Poka-Yoke mistake-proofing. |
| [ui-cli](ui-cli/SKILL.md) | Dual-audience human TTY vs. pipe/agent CLI design (`stdout` data vs. `stderr` diagnostics, `--json`/`--plain`, `--dry-run`, exit codes). |
| [ui-performance](ui-performance/SKILL.md) | `60/120 Hz` frame-budget engineering, `10^4–10^8` row virtualization, off-thread snapshots, stream conflation, and chart LOD decimation. |
| [ui-accessibility](ui-accessibility/SKILL.md) | Platform accessibility trees (`Name`, `Role`, `State`, `Actions`), 100% keyboard roving focus, modal containment, and WCAG 2.2 AA. |
| [ui-layout](ui-layout/SKILL.md) | Gestalt proximity ratios, low-noise containment, shared alignment axes, adaptive split panes, RTL mirroring, and string-growth resilience. |
| [ui-typography](ui-typography/SKILL.md) | Semantic type scales, tabular numerals (`tnum`), UTF-8/`NFC`/`UAX #29` grapheme safety, BiDi isolation, and copyable data text. |
| [ui-colors](ui-colors/SKILL.md) | Perceptual OKLCh/OKLab ramps, semantic/dataviz tokens, WCAG 2.2 + APCA contrast gates, and `scripts/oklch_palette.py` compile-time codegen. |

### 5. Verification, Debugging, Performance & Refactoring (6 Skills)

| Skill | Role & Scope |
| --- | --- |
| [tdd](tdd/SKILL.md) | Vertical-slice red-green-refactor loop at public module seams, golden-oracle tests, and anti-tautological assertions. |
| [formal-verification](formal-verification/SKILL.md) | Kernel isolation, 7-part formal specification contracts (assumptions, state, guards vs. caller preconditions, postconditions, frames, variants/fairness, non-vacuity), representation routing (`Z3`, `Alloy`, `TLA+`/`Quint`, `Kani`/`CBMC`, `Dafny`/`Verus`/`Frama-C`, `Lean 4`), `scripts/proof_gate.py`, and spec-to-code bridges. |
| [code-review](code-review/SKILL.md) | Structural guardrail execution followed by parallel cold-diff specialist subagents across Correctness, Spec Conformance, Module Depth, and Domain Gates. |
| [debug](debug/SKILL.md) | Three-horizon defect prevention by construction, design for debuggability (`Clock`/`Rng` seams, `check_rep()`), and hypothesis-driven crash/race forensics. |
| [perf-engineering](perf-engineering/SKILL.md) | Speed-of-light & Amdahl/Roofline/USL bounds, CPU/off-CPU/PMU profiling, anti-gaming `ABBA` benchmarks, and open-loop load testing; references for assembly reading, `llvm-mca` simulation and SIMD, and Rust tuning with PGO. |
| [refactoring](refactoring/SKILL.md) | Brownfield Behavioral Contract Ledger (Hyrum's Law), boundary characterization + sabotage gate, module deepening, Mikado Method, and Strangler Fig. |

### 6. Security & Infrastructure Hardening (`harden` Suite + Web — 10 Skills)

| Skill | Role & Scope |
| --- | --- |
| [harden](harden/SKILL.md) | Core security hardening router, adversary and risk model, agent operator-safety rules, lockout-safe timed-rollback change protocol, and a control-plane reference (cloud account, DNS/CAA, repo rulesets, leavers). |
| [harden-audit](harden-audit/SKILL.md) | Read-only Linux/container/ELF attack-surface collector (`scripts/audit.sh`), IPv4/IPv6 outside-in port scan workflow, attack-path tracing, drift checks, and compromise triage. |
| [harden-host](harden-host/SKILL.md) | Linux OS baseline: package/service minimization, unattended updates, sudo, sysctl/cmdline, mounts, systemd sandboxing, and auditd. |
| [harden-ssh](harden-ssh/SKILL.md) | OpenSSH & Dropbear hardening: key-only/FIDO2/certificate auth, `PerSourcePenalties`, subtractive post-quantum crypto, KRL revocation, WireGuard/Tailscale admin-plane hardening, and dead-man rollout. |
| [harden-firewall](harden-firewall/SKILL.md) | `inet` nftables at IPv4/IPv6 parity, Docker published-port bypass defense (`docker_guard.nft` & `DOCKER-USER`), ICMPv6, kernel rate meters, and egress tiers. |
| [harden-docker](harden-docker/SKILL.md) | Daemon loopback publish defaults, rootless/userns trade-offs, `read_only` + `cap_drop: ALL`, internal Compose networks, and scratch images. |
| [harden-services](harden-services/SKILL.md) | Hardening Redis/Valkey, PostgreSQL, MySQL/MariaDB, MongoDB, Elasticsearch, message brokers, admin UIs, and nginx/Caddy TLS proxies. |
| [harden-supply-chain](harden-supply-chain/SKILL.md) | Per-repo `Signed-By` APT/RPM pinning, verified binary downloads, hash-locked/cooled language deps, cosign/SLSA, and GitHub Actions hardening. |
| [harden-build](harden-build/SKILL.md) | Production ELF mitigations (`PIE`, Full `RELRO`, `FORTIFY=3`, `CET`/`PAC+BTI`, LTO `CFI`), `scripts/check-elf.sh`, fuzzing, MC/DC, mutation, and formal proofs. |
| [web-hardening](web-hardening/SKILL.md) | Centralized HTTP security headers, session-bound CSRF with explicit exemption tables, hash-allowlisted CSP + Trusted Types, XSSI, BREACH scoping, object-level authorization sweeps, SSRF-safe clients, and session lifecycle. |

### 7. Technical Writing & Domain Reference Tools (5 Skills)

| Skill | Role & Scope |
| --- | --- |
| [writing-tech-docs](writing-tech-docs/SKILL.md) | 32 numbered rules (`R1`–`R32`) for decision docs (specs, ADRs, RFCs) and developer/operator docs (READMEs, runbooks, references), scoped structural restructuring, native Google Docs code blocks, plus `scripts/doc_lint.py`. |
| [tech-docs-diagrams](tech-docs-diagrams/SKILL.md) | 11 numbered rules (`D1`–`D11`) for source-backed Mermaid and Graphviz DOT diagrams (spatial value, cognitive-load limits, parent-child decomposition, ID-free labels, Okabe-Ito red-green-safe palette), plus `scripts/diagram_lint.py`. |
| [tech-docs-comments](tech-docs-comments/SKILL.md) | 14 numbered rules (`C1`–`C14`) for Google Docs margin comments and Suggesting-mode triage (`282 px` sidebar geometry, anchor safety, selective resolution), plus `scripts/comment_lint.py`. |
| [tech-docs-review-round](tech-docs-review-round/SKILL.md) | 10 numbered rules (`RR1`–`RR10`) for daily or iterative Google Docs review rounds (watchlist + 3-day Drive discovery, cumulative `ack` diffs, staleness radar, 3-axis action queues), plus `scripts/review_round_collect.py`. |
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

Several skills include CLI tools for deterministic verification. They use only the Python standard library or POSIX shell, except `build_drawings_pdf.py`, which also needs Graphviz, `pdflatex`, Ghostscript, and Poppler:

| Script | Purpose |
| --- | --- |
| [writing-tech-docs/scripts/doc_lint.py](writing-tech-docs/scripts/doc_lint.py) | Lints Markdown against measurable `R1`–`R32` prose/table/code/link rules and `--compare ORIG REVISED` (`--allow-restructure`) preservation limits. |
| [tech-docs-diagrams/scripts/diagram_lint.py](tech-docs-diagrams/scripts/diagram_lint.py) | Lints Markdown, `.mmd`, and `.dot` files against `D1`–`D11` source-backed diagram, capacity, label, and colorblind-safe palette rules. |
| [tech-docs-comments/scripts/comment_lint.py](tech-docs-comments/scripts/comment_lint.py) | Lints staged JSON or Markdown Google Docs comments and Triage replies against `C1`–`C14` payload, folding, prefix, anchor, emoji, and mention rules. |
| [tech-docs-review-round/scripts/review_round_collect.py](tech-docs-review-round/scripts/review_round_collect.py) | Read-only Google Drive/Docs/Calendar collector computing cumulative `ack` diffs, reply sentiment, business-day/OOO staleness warnings, and bundled lint runs. |
| [ui-colors/scripts/oklch_palette.py](ui-colors/scripts/oklch_palette.py) | Generates perceptual OKLCh ramps, verifies WCAG 2.2 + APCA contrast & sRGB gamut clamping, and emits Rust/C++/Go/CSS constants. |
| [harden-audit/scripts/audit.sh](harden-audit/scripts/audit.sh) | Read-only Linux host, listener, firewall, sshd, sysctl, SUID, ELF mitigation, and Docker security evidence collector (`--deep` optional). |
| [harden-build/scripts/check-elf.sh](harden-build/scripts/check-elf.sh) | Audits ELF binaries and shared libraries for `PIE`, Full `RELRO`, `NX`, `FORTIFY`, `CET`/`PAC+BTI`, `CFI`, and leaked sanitizer runtimes. |
| [formal-verification/scripts/proof_gate.py](formal-verification/scripts/proof_gate.py) | Audits formal specs, proofs, solver scripts, and prover run commands (`.lean`, `.dfy`, `.rs`, `.tla`/`.cfg`, `.qnt`, `.als`, `.c`/`.h`, `.py`, `.sh`, Makefiles, CI YAML) for `FV000`–`FV014`: `sorry`/`sorryAx`/`admit`/`axiom`/`assume`/`OMITTED` loopholes, bodyless Dafny axioms, disabled CBMC/Kani unwinding checks, vacuous checks, and `--freeze` / `--check-frozen` spec tampering (fails closed; lists every waiver). |
| [discovering-inventions/scripts/mine_signals.py](discovering-inventions/scripts/mine_signals.py) | Scans repositories, design docs, and git history for constraint collisions, workarounds, and architectural deltas to produce Mode A reading lead sheets. |
| [discovering-inventions/scripts/portfolio_lint.py](discovering-inventions/scripts/portfolio_lint.py) | Lints invention portfolios and 1-page Invention Briefs for required sections, human-conception records (`90 FR 54636`), premise labels, bar dates, and search-scope firewalls. |
| [writing-patents/scripts/patent_lint.py](writing-patents/scripts/patent_lint.py) | Lints Stage 1 disclosures/working notes and Stage 2 claims, specifications, provisionals, and Office-action replies against USPTO drafting and claim rules. |
| [writing-patents/scripts/export_uspto_docx.py](writing-patents/scripts/export_uspto_docx.py) | Exports Patent Center-compliant `.docx` packages (and `--amendment` replies) using allowlisted fonts and clean OpenXML with offline fidelity validation. |
| [writing-patents/scripts/build_drawings_pdf.py](writing-patents/scripts/build_drawings_pdf.py) | Compiles Mermaid/DOT figures into monochrome `37 CFR 1.84` PDF sheets with margin, font-embedding, text-height, and numeral cross-check validation. |
| [writing-patents/scripts/patent_docket.py](writing-patents/scripts/patent_docket.py) | Computes US and PCT patent prosecution, priority, maintenance, and response deadlines with weekend/federal-holiday rollover (`35 U.S.C. § 21(b)`). |
| [writing-patents/scripts/law_currency_check.py](writing-patents/scripts/law_currency_check.py) | Audits `law_currency.md` and `law_currency_post_filing.md` for malformed entries, stale volatile rules, unverified citations, and unlogged legal references. |

## License

MIT — see [LICENSE](LICENSE).

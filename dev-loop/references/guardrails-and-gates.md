# Development Guardrails & Domain Gates (`dev-loop` — Brake Stage)

Bridges **approved specifications and decisions** (`GLOSSARY.md`, `SPEC-NNNN`,
`DEC-NNNN`) into a **repeatable, fast-feedback development harness**
(`docs/gates.json` + structural checks + `docs/agents/gates/`) before code
generation accelerates.

> **Core engineering principle:** Accelerators without brakes produce a slop
> cannon. Implementation agents run at maximum context pressure, so prose
> reminders in `AGENTS.md` decay rapidly. Push mechanical rules down into
> **zero-token deterministic checks** (`< 5 s`), formula verification into
> **independent golden fixture tables**, and non-mechanical domain judgment into
> **cold-diff specialist review gates** (`docs/agents/gates/<role>.md`).

See [gate-templates.md](gate-templates.md) for drop-in domain gate definitions,
AST rule examples, and `AGENTS.md` pointer blocks.

---

## The 5-Tier Guardrail Pyramid (Classify Bottom-Up)

Never write an LLM prose rule when a lower tier can enforce the invariant
deterministically (Table 1):

| Tier | Mechanism (Purpose First) | Cost per Turn | What Belongs Here |
| --- | --- | --- | --- |
| **1. Type, Compiler & Visibility** | Distinct domain/unit newtypes, fixed-point types, closed sum types, native visibility | `0` tokens (`< 2 s`) | Preventing invalid states or private access from compiling (`Cents` vs float, `VerifiedToken` vs raw `str`). |
| **2. Structural, Security, License & DDL Checks** | Module-import boundaries, banned AST/API patterns, SAST/secret/VEX-SCA scans, SPDX allowlists, lock-free DDL | `0` tokens (`< 3 s`) | Enforcing `DEC-NNNN` module seams, banning floats in money/tax, unscoped tenant queries, leaked secrets, vulnerable deps, or locking `ALTER TABLE`. |
| **3. Golden, Property & Formal Oracles** | Immutable `tests/golden/` vectors, `INV-*` property generators, formal MBT traces, `DEMO_SEED=store` UI smoke | `0` tokens (`< 5 s`) | Statutory worksheets, RFC wire frames, conservation/idempotency properties, and reproducible non-PII store states. |
| **4. Cold-Diff Domain Specialist Gates** | Path-triggered reviewer specs in `docs/agents/gates/<role>.md` | Paid **only** on matching diffs | High-EV judgment no linter encodes: CPA tax review, double-entry ledger audit, GDPR/HIPAA drift, SLO operability, store review. |
| **5. Lean Context Pointers** | `<= 12`-line `## Verification & gates` block in `AGENTS.md` / `CLAUDE.md` | Minimal always-loaded cost | Exact `docs/gates.json` fast and full gate commands plus pointers to `GLOSSARY.md`, `specctl.py brief` (active decisions and contracts), and `docs/agents/gates/`. |

*Table 1: Push every invariant to the lowest deterministic tier that catches it.*

---

## Workflow (`brake` Node Execution)

### 1. Inspect Repo & Spec Surface (Read-Only First)

1. Read `GLOSSARY.md`, `docs/DECISIONS.md`, and target `SPEC-NNNN` (`REQ-*`,
   `INV-*`, failure tables, worked examples) + `design.md`.
2. Inspect existing build manifests, linters, coverage runners, CI workflows,
   `AGENTS.md` / `CLAUDE.md`, and `docs/agents/gates/` (update existing scripts
   idempotently — never duplicate).

### 2. Map Domain Failure Modes to Structural Brakes

**Respect project-specific policy first:** Derive mechanisms from `DEC-0001`,
`SPEC-0000`, and the product's actual security, privacy, supply-chain, and
maintenance constraints — never impose one-size-fits-all tooling. When external
packages and dev-tools are approved, reach for proven ecosystem linters/SAST/SCA
(`ruff`, `golangci-lint`, `semgrep`, `ast-grep`, `cargo-deny`, `syft`); when
security, privacy, or minimal-maintenance policy restricts dependencies, enforce
the same invariants with **Tier 1 domain newtypes** and **Tier 2 zero-dependency
stdlib AST tests** (Go `go/ast`, Python `ast`, Rust `clippy.toml`).

* **Invariant & Trust-Boundary -> Brake Matrix:** Walk every `INV-*` in
  `spec.md` and every row of `design.md`'s Trust-Boundary table and map each one
  to a Tier 1 (newtype/visibility) or Tier 2 (AST/banned-sink/script) check.
  Explicitly note any row that genuinely requires Tier 4 (cold-diff specialist
  review) instead of silently dropping it to prose.
* **Single vetted security-primitive seams:** For recurring trust-boundary
  operations (confined file reads, strict untrusted JSON/wire decoding, secret
  redaction, NFC normalization), define **one vetted helper or taint newtype**
  (e.g., `ReadRegularBounded`, `StrictDecodeJSON`, `RedactedText`, `NFCText`)
  and ban raw stdlib calls (`os.Open`, `json.Unmarshal`, raw `bufio.Scanner`)
  outside it via a Tier 2 AST/linter rule.
* **Module seam drift:** Enforce `DEC-NNNN` / `design.md` boundaries so callers
  and tests import only public module entry points (Go `internal/`, Rust/Kotlin/
  Swift visibility, C/C++ header split, or import linters like `tach` /
  `dependency-cruiser` / `depguard`).
* **Banned domain, telemetry & GTM footguns:** Ban binary float in `tax/` or
  `ledger/`, direct wall-clock calls in pure cores, unscoped tenant queries,
  raw PII/secret dumps (telemetry design guidance), denied SPDX/ML-weight
  licenses, locking SQL migrations, or unaligned mobile `.so` binaries
  (go-to-market engineering requirements).
* **Fast self-consistency & anti-tautology checks (`commands.fast`, `< 1 s`):**
  Run structural AST tests on **every slice** (not only at closeout): banned
  unsafe sinks, `GLOSSARY.md` `Avoid:` term scans on exported APIs, CLI help vs
  subcommand parity, doc-comment prefixes, and fuzz/property anti-tautology
  (flagging `Fuzz*` functions that discard return values or assert zero
  round-trip invariants).
* **Coverage & anti-tautology floor (`commands.coverage`):** Wire branch/line
  coverage enforcement in `docs/gates.json` (e.g., `>= 80–90%` on domain
  modules, via native coverage flags or a small stdlib wrapper script) paired
  with immutable `tests/golden/` vectors citing external sources.
* **Baseline SAST, secret & VEX-SCA gates + structured evidence:** Wire fast
  secret detection, targeted AST/SAST security rules, and lockfile/SBOM
  vulnerability checks (honoring only non-expired CI-checked OpenVEX waivers)
  into `docs/gates.json`, and emit **structured JSON or SARIF gate-evidence
  files** alongside concise terminal output so CI provenance and release gates
  verify execution deterministically.
* **Unmodified shipped-default smoke test:** Include an integration check in
  `docs/gates.json` that boots and exercises the binary/service under its
  **unmodified shipped default configuration** (zero test-harness auth bypasses
  or custom bind overrides), verifying loopback-only admin listeners, active
  authn/authz/TLS defaults, security/config-change audit events, and loud
  startup warnings or fail-closed exit when an insecure override is passed.
* **Cold-diff domain gates (`1–3` max, high EV only):** Propose specialist gates
  (`security-boundary-reviewer`, `cpa-tax-reviewer`, `ledger-auditor`,
  `privacy-compliance-reviewer`, `slo-operability-reviewer`,
  `store-readiness-reviewer`, `protocol-state-reviewer`) **only** where domain
  judgment materially reduces escaped bugs — never generic `"clean-code-bot"`
  filler.

### 3. Confirm Gate Proposal & Prove Every Brake Bites

Present a compact proposal table (`Risk | Tier | Mechanism | Speed`) and confirm
any new dev-tool installs with the user before mutating files, then execute:

1. **Create project scripts & populate `docs/gates.json`:** Abstract common
   build, test, smoke, deploy, and hardware command sequences into
   self-contained `scripts/` entrypoints (protecting privileged deploy/flash
   wrappers in `escalate.paths` and keeping secrets/devices outside the agent
   sandbox), then wire `docs/gates.json` (`"enforce_on_done": true`,
   `"verify_specs": true`, `"slice_gate_profile": "fast"` so `code` slices run
   `fast` + `lint` + `typecheck` while `review` `R-NNN` runs the full suite,
   `"worktree_setup"` — adding decision-desk hooks per the outer loop's
   helmdesk decision-desk adapter guidance if active — and `fast`, `lint`,
   `typecheck`, `test`, `coverage`, `proof_gate` commands; verify
   `docs/gates.json` stays untouched by slice PRs via Git diff).
2. **Prove custom checks bite (mandatory):**
   * Run `gates.json` checks on the clean tree -> **must exit `0`**.
   * For each check you wrote or configured yourself (AST or boundary rule,
     license allowlist, golden vector, banned-construct pattern), plant a
     temporary synthetic violation (e.g., forbidden cross-module import or
     banned `float` in a guarded path) -> **verify non-zero exit with a clear
     diagnostic**, then revert immediately and re-verify exit `0`. Stock
     linters, formatters, and type checkers running their default rules need
     no such proof. Apply this
     same **3-step Variant Class Eradication loop** (*red seam test + fuzz seed
     -> repo-wide AST variant sweep -> permanent `gates.json` brake*) whenever a
     security bug or escaped defect is remediated.
3. **Seed `tests/golden/`** with source citations, write approved
   `docs/agents/gates/<role>.md` files (plus thin `.claude/agents/<role>.md`
   wrappers when `.claude/` is used), write `docs/agents/implementer.md` from
   [assets/implementer-rules.md](../assets/implementer-rules.md), update the
   `<= 12`-line pointer block in `AGENTS.md`, and verify readiness:

```bash
<specs-dir>/scripts/specctl.py repo-check --stage brake --root . --json
```

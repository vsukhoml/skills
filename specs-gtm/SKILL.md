---
name: specs-gtm
description: >-
  Go-to-market engineering requirements: privacy and AI-data policy,
  licensing, SLOs, compliance, App Store and Google Play submission. Use when
  scoping commercial requirements or store listings.
last_updated: 2026-12-08
---

# SPECS Go-To-Market, Compliance & Marketplace Synthesis (`specs-gtm`)

Prevents the two classic GTM engineering failures:

1. **Late discovery of one-way architectural doors** — finding out at launch
   that GDPR erasure breaks immutable event logs, an `AGPLv3` or `CC-BY-NC`
   dependency poisons commercial distribution, `99.95%` SLA forbids table-locking
   migrations, or Apple/Google reject the app for missing full account deletion,
   16 KB native page alignment, or a reviewer demo-account bypass.
2. **Policy-to-code & store-disclosure drift** — shipping boilerplate Privacy
   Policies, App Store Nutrition Labels, Play Data Safety forms, or screenshots
   that contradict what the codebase, SDKs, and UI actually do.

> **Legal boundary (mandatory):** Frame all generated legal, privacy, terms, and
> regulatory mappings explicitly as **engineering-verified factual inputs and
> structural drafts for review by qualified legal/compliance counsel**, never as
> standalone legal advice.
>
> **Language & tool neutrality (mandatory):** Applications span every language,
> UI toolkit, and runtime. Express every requirement (`REQ-*`), invariant
> (`INV-*`), and publishing workflow by its **purpose and observable contract**,
> never by mandating a specific third-party tool; mention concrete tools strictly
> as optional stack-matched examples (`e.g., ...`).

---

## Choose the Operating Mode (Load Only Its Reference)

Pick the mode that fits the project stage; a product usually runs A-Lite at
milestone 0, then A-Full or B later. Table 1 lists what each mode loads.

| Mode | When to Run | Primary Output | Load |
| --- | --- | --- | --- |
| **A-Lite: Day-0 seams *(Track 1)*** | Greenfield or milestone 0; takes `< 5 min` | The 1–3 applicable one-way seams in `SPEC-0000` / `DEC-0001`; the rest deferred to `m1` | This file only |
| **A-Full: Commercial & compliance spec *(Track 2)*** | Pre-beta, before schemas, auth, and store rules lock | `docs/specs/gtm-constraints/spec.md`, `DEC-NNNN` entries, gate handoff to the spec-driven development inner loop | [references/gtm-pillars.md](references/gtm-pillars.md) |
| **B: Launch & store pack** | Pre-release, certification prep, or store submission | Policy-vs-code gap table, `docs/gtm/*`, versioned `store/*` listings and disclosures | [references/launch-and-store-pack.md](references/launch-and-store-pack.md) + [references/marketplace-and-compliance.md](references/marketplace-and-compliance.md) |

*Table 1: Day-0 work needs only this file; full GTM packs load their own
reference.*

Specs, decisions, runbooks, and policy inputs from this skill are technical
documents: run `doc_lint` per the Document Quality standard of the spec-driven
development outer loop and load the technical-writing guidance (plain English,
doc lint rules) only to fix its findings.

---

## Ground Reality First (Every Mode)

Read `GLOSSARY.md`, run `specctl.py status --root . --json` and `specctl.py
brief SPEC-0000 --root .` (active decisions and the product spine), and read the
project's dependency, build, and platform manifests plus any existing
`docs/gtm/` or `store/` directories. Skip channels that do not apply: never ask
mobile in-app purchase questions on a CLI or backend tool, or multi-tenant RLS
questions on an offline single-user app.

---

## Mode A-Lite: Lock the Day-0 One-Way Seams

Settle only the seams that apply, each led by a grounded `(Recommended)` default
(routing via the helmdesk decision-desk adapter of the outer loop if an external
decision desk is active). Record every other pillar in `SPEC-0000`'s Deferred
Scope table:

1. **Inbound license policy (`gate:spdx`):** An SPDX allow/deny list matched to
   the outbound model — e.g., deny `AGPL-3.0*` in networked SaaS; deny `GPL*`
   and static `LGPL*` in proprietary mobile/desktop binaries; deny `CC-BY-NC*`
   and non-commercial model weights, fonts, or datasets in commercial products.
2. **PII erasure seam:** A retention TTL on every PII store, and an erasure path
   that survives immutable logs and backups: per-subject or per-tenant keys
   (crypto-shredding) or a strict PII pointer table.
3. **Account deletion & billing seam (accounts or mobile apps only):** Full
   in-app account + data deletion (Apple `5.1.1(v)`, Google Play), a public web
   deletion URL (Google Play), Sign in with Apple when offering third-party
   login on iOS (`4.8`), and a billing adapter for the store's in-app purchase
   API with server-side entitlement checks and purchase restore.
4. **Regulatory & certification one-way doors (when applicable):** Identify
   early any binding regime that locks architecture — e.g., `FIPS 140-3`
   validated crypto, `EU CRA` / `NIST SSDF` (SBOM + signed updates + zero
   default passwords), `EU AI Act` (risk tier, human oversight, disclosure),
   `FCC`/`CE`/`EU RED (EN 18031)` hardware/RF locks & secure boot, safety
   standards (`IEC 62304`, `ISO 26262`, `IEC 62443`), or accessibility law
   (`WCAG 2.2 AA`/`EAA`) — and link target certifications to SDLC evidence
   artifacts (SBOM/VEX, signed provenance, `REQ -> test -> coverage`
   traceability, and `DECISIONS.md` approvals).

Write each seam as a `REQ`/`INV` in `SPEC-0000`, with declarative `Enforcement:
gate:<name> | config:<path> | ci-gate` where no code enforces it, and record the
stack-level choice in `DEC-0001`. Edit them in place only while `SPEC-0000` is
still a draft and `DEC-0001` still `proposed`. Once `SPEC-0000` is approved or
`DEC-0001` accepted, add the seam through the outer loop's decision log
instead: a new DEC that supersedes or amends the old one.

---

## Mode A-Full: Commercial & Compliance Spec

1. Walk the unresolved pillars in [references/gtm-pillars.md](references/gtm-pillars.md):
   distribution channels, privacy and AI-data use, security certifications,
   licensing, SLOs and recovery, and supportability.
2. Write `docs/specs/gtm-constraints/spec.md` (`specctl.py spec-new
   gtm-constraints`) with concrete, falsifiable `REQ-gtm-NNNN` and
   `INV-gtm-NNNN` items. Use declarative `Enforcement: gate:<name> |
   config:<path> | ci-gate` for CI, license, and manifest rules so `specctl.py
   verify` (`SP008`) passes without dummy source comments, and add new terms to
   `GLOSSARY.md`.
3. Keep the constraints themselves in the spec. Log a DEC via the outer loop's
   **decision log and re-alignment playbook** only for a choice that passes all
   3 gates (Tier 2) or one that changes an approved contract (Tier 1).
4. Hand off to the inner loop's **guardrail and domain-gate (brake) stage** to
   enforce them structurally: SPDX license gate, migration/PII/tenant linters,
   16 KB ELF and manifest checks, a screenshot smoke runner, and cold-diff
   `privacy-compliance-reviewer`, `slo-operability-reviewer`, or
   `store-readiness-reviewer` gates.

---

## Mode B: Code-Grounded Launch & Store Pack

Follow [references/launch-and-store-pack.md](references/launch-and-store-pack.md):

1. **Audit code reality first:** data and SDK inventory, dependency and asset
   licenses, permissions and binary traits, auth, deletion, and billing flows,
   and every claim in listings and public pages.
2. **Report gaps:** a Go / No-Go table with `BLOCKING` store or regulatory
   rejections first, then `DRIFT` where claims exceed shipped behavior.
3. **Generate artifacts:** after the user confirms target paths, only the
   `docs/gtm/` and `store/` files this product's channels need, within the store
   character limits in
   [references/marketplace-and-compliance.md](references/marketplace-and-compliance.md).

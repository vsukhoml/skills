# The Six High-Reversal-Cost GTM Pillars (`specs-gtm` Mode A-Full)

Walk only the pillars that are still unresolved, concisely, leading each
question with a grounded `(Recommended)` default (routing via the helmdesk
decision-desk adapter of the spec-driven development outer loop if an
external decision desk is active). Each pillar lists the question to settle
and its **architectural impact**: the seam that becomes expensive to add
after launch.

---

## 1. Distribution & Marketplace Channels

* Where does this ship? *(Web SaaS, Apple App Store, Google Play, desktop
  stores/notarized installers, OS package repos, browser extension stores,
  cloud/B2B app marketplaces, Self-Hosted/BYOC/SDK/CLI)*.
* **Marketplace architectural hooks:**
  * *Account lifecycle:* If users can create accounts, Apple (`5.1.1(v)`) and
    Google Play mandate **full in-app account + data deletion** (not soft
    deactivation), and Google Play additionally mandates a **public web
    deletion URL** usable after uninstall. Third-party social login on iOS
    requires **Sign in with Apple** (`4.8`) including token revocation.
  * *Monetization seam:* Digital goods/subscriptions inside mobile store apps
    must route through a clean billing adapter supporting the store's native
    in-app purchase API, server-side entitlement verification, and purchase
    restoration (e.g., StoreKit on Apple platforms, Play Billing on Android),
    unless an explicit reader/B2B/multi-platform exemption holds.
  * *Target locales & lightweight i18n tier:* Lock launch markets, scripts
    (`LTR` only vs. `RTL` / CJK), currencies, and store-listing locales
    upfront — selecting the **lightest i18n tier** on the spec-driven
    development outer loop's Unicode & i18n tier ladder (`Tier 0`
    Unicode-clean single-locale, `Tier 1` compile-time static catalogs,
    `Tier 2` data-sliced multi-script/RTL, or `Tier 3` OTA bundles) to avoid
    both one-way schema debt and heavyweight runtime bloat.
  * *Deterministic Screenshot Seed & Reviewer Sandbox:* Build a non-PII
    **demo/fixture seed mode** (for reproducible localized store screenshots)
    and an isolated **Reviewer Sandbox Account** (with scoped OTP/MFA/hardware
    bypass so human store reviewers can log in and test every gated screen).

## 2. Privacy, Residency & Data/AI-Use Policy

* What data classes enter the system (`PII`, `PHI`, `PCI`, customer source/IP,
  telemetry)? Which jurisdictions apply (`GDPR`, `UK GDPR`, `CCPA/CPRA`,
  sector rules)?
* **Architectural impact:** Retention TTLs on every PII store; erasure
  strategy when using immutable logs/backups (**crypto-shredding** via
  per-subject/per-tenant keys vs. strict PII pointer table); regional data
  residency (`EU` vs `US` cells); customer data & AI policy (**zero-data-
  retention** LLM endpoints, opt-out from model training/analytics, explicit
  sub-processor inventory).
* *Public web & paywall AI-crawler posture (when shipping public, editorial,
  or catalog web surfaces):* Decide **AI model-training opt-out** (`robots.txt`
  crawler tokens, e.g., `Google-Extended` and vendor training bots) separately
  from **Search RAG / snippet grounding** (`nosnippet` / `max-snippet` /
  `data-nosnippet` + paywall structured data, or out-of-band Search generative
  AI controls; see the search-metadata rules in the HTML coding standards) — and choose
  **subdomain vs. subdirectory** hosting (`blog.example.com` vs.
  `example.com/blog`) knowing Search Console generative-AI settings inherit
  parent-to-child while Google Search Favorites eligibility applies only to
  domains and subdomains.

## 3. Security Posture, Regulations & Target Certifications

* Target bar & applicable regimes (skip those that do not apply):
  * **Enterprise / cloud / payments / health:** *Baseline / Enterprise Security
    Questionnaire / SOC 2 Type II / ISO 27001 / HIPAA / PCI-DSS / FedRAMP /
    FIPS 140-3* (validated crypto modules only — a Day-0 library one-way door).
  * **Connected products, software supply chain & AI:** *EU Cyber Resilience
    Act (CRA)* (SBOM, signed updates, vulnerability-handling window, zero default
    credentials), *NIST SSDF*, *EU AI Act* (risk-tier classification,
    human-oversight hooks, provenance/disclosure, evaluation evidence).
  * **Hardware, RF, OT & safety-critical:** *FCC / CE / EU RED (EN 18031
    wireless cybersecurity) / UL / RoHS* (regulatory TX-power/domain locks,
    secure boot, hardware root of trust), *IEC 62443* (industrial/OT), *IEC
    62304 / FDA* (medical), *ISO 26262* (automotive) — driving formal modeling
    and `branch` / `MC/DC` coverage levels.
  * **Accessibility law (user-facing apps/web):** *WCAG 2.2 AA / ADA / EU
    Accessibility Act (EAA)*.
* **Architectural & evidence impact:**
  * **Scope isolation first** (tokenize/offload PCI, PHI, or high-risk
    subsystems at the edge so core services stay out of scope); mandatory
    `TenantContext` / RLS isolation; enterprise SSO (OIDC/SAML), SCIM, MFA;
    FIPS-validated crypto seams when required; hardware/RF regulatory-domain
    locks and signed boot/OTA on devices.
  * **Tamper-evident runtime audit log** (distinct from debug logs) capturing
    actor, tenant, target, reason, and before/after state.
  * **SDLC & release-evidence artifacts:** Map required certifications to
    repeatable build/audit outputs — CycloneDX/SPDX SBOM + OpenVEX, signed
    build provenance (SLSA), `specctl.py` `REQ/INV -> test -> coverage`
    traceability matrices, and human-approved `DECISIONS.md` change records.

## 4. IP Protection, Trade Secrets & Licensing

* Outbound model: *Proprietary SaaS, Proprietary Distributed Binary/SDK/App,
  Open-Core, or Permissive OSS*?
* **Architectural impact:** Explicit inbound **SPDX license allow/deny policy**
  (e.g., banning `AGPL-3.0*` in networked SaaS; banning `GPL*` and static
  `LGPL*` in proprietary mobile/desktop binaries; banning `CC-BY-NC*` or
  non-commercial model weights/fonts/datasets in commercial products). If
  shipping client/on-prem binaries, keep crown-jewel algorithms, keys, and
  proprietary weights behind a server boundary or signed entitlement check.

## 5. SLOs, SLAs, Disaster Recovery & Blast Radius

* Target availability (`99.0%` vs `99.9%` vs `99.99%`), latency (`p95`/`p99`),
  and `RPO` / `RTO`?
* **Architectural impact:** Zero-downtime **expand-contract** schema
  migrations; idempotency keys + bounded retries/timeouts; **per-tenant rate
  limits & bulkheads** (preventing one tenant from burning shared error
  budgets); user-journey SLI metrics at public module seams.

## 6. Supportability, Break-Glass & Offboarding

* How does support debug a customer failure without raw production DB/SSH
  access?
* **Architectural impact:** Customer-visible correlation/`trace_id` on errors;
  redacted diagnostic read views and flight-recorder/trace bundles
  (telemetry design guidance, keeping opt-in client/CLI telemetry and zero-PII
  logs aligned with GDPR erasure); dual-logged, time-boxed **support
  impersonation / break-glass** tokens; idempotent usage/seat metering; full
  tenant **data export & offboarding** path.

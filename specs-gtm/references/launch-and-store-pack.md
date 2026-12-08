# Code-Grounded Policy, Certification & Store Publishing Pack (`specs-gtm` Mode B)

Run the three steps in order. Character limits, store rejection traps, and the
screenshot pipeline layout are in
[marketplace-and-compliance.md](marketplace-and-compliance.md).

---

## 1. Audit Code Reality First (Zero Unverified Claims)

Before drafting any external policy, disclosure form, or store listing, inspect
the repository to extract **ground truth**:

* **Data & SDK inventory:** All DB schemas/migrations, analytics/crash/ads/AI
  SDKs, outbound network domains, cookie/storage keys, and retention/deletion
  code paths.
* **Dependency & asset licenses:** Lockfiles, vendored code, fonts, icons, and
  ML weights/datasets.
* **Permissions & binary traits:** Requested OS/runtime permissions, privacy
  manifests, native binary alignment/signing traits, extension host permissions,
  and OAuth scopes across target platforms (e.g., iOS `Info.plist` /
  `PrivacyInfo.xcprivacy`, Android `AndroidManifest.xml` / 16 KB `.so` page
  alignment, browser `manifest.json`).
* **Auth, deletion & billing flows:** Sign-in providers, in-app + web deletion
  endpoints, store/web billing adapters, and demo/seed fixtures.
* **Listing & marketing claims:** Every feature claim, customer name, logo,
  quote, number, award, and competitor comparison in the listing copy,
  screenshots, and public pages, each traced to shipped behavior or to a
  written record (a permission, a source with a date).

## 2. Report Blocking Readiness Gaps First

Present a **Go / No-Go Gap Table** separating:

* **`BLOCKING` store/regulatory rejections** (e.g., soft-delete instead of real
  account purge, missing web deletion URL for Play Store, undeclared SDK tracking
  in platform privacy disclosures, copyleft library linked into a proprietary app
  binary, unaligned native shared libraries, or missing reviewer demo bypass).
* **`DRIFT` warnings** where desired GTM claims exceed current code behavior
  (Table 1).

| Claim in listing, screenshots, or public pages | Evidence required | Otherwise |
| --- | --- | --- |
| A feature or capability | The behavior ships in this build, on this platform and tier | Remove it, or reword to what ships; never present a roadmap item as available |
| A customer name, logo, quote, or result | A written permission record covering public use of that exact item | Remove it; one approval (a quote) does not cover another (the logo) |
| A number (users, uptime, speed, savings, rating) | Its period, sample, and who measured it, reproducible from telemetry or a cited source | Remove it or state the basis beside it |
| A competitor comparison or "best / first / only" | A source and a date for each compared fact | Remove it; store metadata policies commonly forbid unverifiable superlatives and other products' names (check the current policy of each target store) |

*Table 1: Every public claim needs evidence that exists before launch.*

A claim that a store's metadata policy forbids outright is `BLOCKING`, not
`DRIFT`. For launch and sales assets beyond the listing, the claims readiness
review in the product-management guidance (customer proof ledger) applies the
same checks.

## 3. Generate Version-Controlled Governance & Store Artifacts

After confirming target paths with the user, generate only the artifacts needed
for this product's channels (default `docs/gtm/` and `store/`, adapting to any
existing store-sync layout the repo already uses):

1. **Governance & Enterprise Trust Pack (`docs/gtm/`):**
   * `data-inventory-and-subprocessors.md`: Table of every personal/customer data
     element, purpose, storage location, encryption, TTL, deletion path, and
     third-party sub-processor (verified in code).
   * `privacy-and-data-use-inputs.md`: Engineering-accurate inputs for Privacy
     Policy, Cookie/SDK disclosure, Customer Data & AI-Training/ZDR Policy,
     public web AI-crawler / Search-grounding posture (if applicable), and DPA
     Annexes *(marked as factual engineering draft for legal review)*.
   * `security-and-compliance-matrix.md`: Control mapping (SOC 2 TSC / ISO 27001
     Annex A / GDPR Art. 25 & 32 / HIPAA) pointing each control to concrete repo
     files, CI checks, and operational runbooks.
   * `slo-and-support-playbook.md`: User-journey SLIs/SLOs, error-budget policy,
     RPO/RTO backup-restore verification, customer support tiers, and audited
     break-glass procedure.
   * `NOTICE` / `third-party-licenses.md`: Complete attribution & SPDX summary.
2. **Marketplace Listing & Asset Pack (`store/`):**
   * **Character-verified listing copy** (obeying exact store byte/char caps in
     [marketplace-and-compliance.md](marketplace-and-compliance.md)):
     App Name/Title, Subtitle / Short Description, Promotional Text, Keywords,
     Full Description, Release Notes, Category, Age/Content Rating inputs, and
     required public URLs (Privacy Policy, Support, Marketing, Web Account
     Deletion).
   * **Code-matched store privacy & permission disclosures:**
     Platform privacy questionnaires and manifests mapped from actual code/SDKs
     (e.g., Apple Nutrition Labels + `PrivacyInfo.xcprivacy`, Google Play Data
     Safety answers) plus per-permission reviewer justifications.
   * **Screenshot & Preview Video Production Spec (`store/screenshots-plan.md`):**
     Ordered 5–8 frame narrative per required device/viewport class, specifying
     for each frame:
     1. Exact value proposition headline (`<= 6` words, localized);
     2. Real in-app route/screen + deterministic `demo-seed` fixture state (clean
        normalized system status bar, realistic synthetic data, zero third-party
        trademarks or PII);
     3. Automated UI-capture target driving the app's presentation layer across
        required viewports and locales (using whatever UI automation harness fits
        the stack, e.g., native UI test runners, headless browser runners like
        Playwright, desktop framebuffer scripts, or mobile wrappers like Fastlane).
   * **App Review Packet (`store/review-notes.md`):** Non-expiring demo account
     credentials, reviewer sandbox trigger steps, hardware/geofence/MFA test
     instructions, and concise justification for any sensitive entitlement or
     background mode.

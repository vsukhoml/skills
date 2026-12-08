---
name: api-design
description: >-
  Designs and reviews APIs: REST, gRPC/Protobuf, SDKs, webhooks, agent tool
  schemas. Use when adding or changing an endpoint, RPC, public signature,
  tool schema, or error contract.
last_updated: 2026-12-06
---

# First-Principles API Design (`api-design`)

Designs and reviews **HTTP/REST, gRPC/Protobuf, streaming, webhook, and library/tool
APIs** so they are **effortless to use correctly** (for developers, and for
LLM/agent callers when those are an intended use case), **fast and cheap at scale**,
**hardened against abuse and reconnaissance**, and **minimal in surface area**.

**Start from the problem:** list the typical caller workflows and their volume, then
count round-trips, payload bytes, and billed or metered calls per workflow. Shape
the API so the common workflow is one or two cheap calls; the rules below serve that.

Consult [references/errors-batching-and-security.md](references/errors-batching-and-security.md)
for the two-horizon error schema (`RFC 9457` / gRPC `BadRequest`), safe vs. leaky
error translations, typed batch/partial-failure contracts, and JWT/webhook/rate-
limit checklists.

---

## 1. Surface & Entity Minimalism ("We Do Not Break Userspace")

Every public endpoint, parameter, entity, enum variant, or dependency is a
long-term maintenance and security liability:

1. **Earn every entity and endpoint:** Introduce a new resource, service, or field
   **only** when existing primitives cannot express the domain requirement cleanly.
   Everything that can be omitted *must* be omitted to keep cognitive load, operational
   cost, and attack surface small.
2. **Predictable, self-describing resource grammar (`google.aip.dev`):**
   * Use consistent plural resource nouns + standard methods (`GET /v1/orders`,
     `POST /v1/orders`, `GET /v1/orders/{id}`, `PATCH /v1/orders/{id}`,
     `DELETE /v1/orders/{id}`), reserving custom `:verb` actions (`POST
     /v1/orders/{id}:cancel`) strictly for state transitions that do not map cleanly
     to CRUD.
   * **Encode units & scales directly in field names:** Write `timeout_ms`,
     `amount_minor`, `max_bytes`, `expires_at` (`RFC 3339` UTC) — never ambiguous
     `timeout`, `amount`, or `size` that force callers or LLMs to guess!
   * Keep schemas **flat, orthogonal, and non-polymorphic** wherever possible: avoid
     deeply nested envelopes or "magic" string DSLs when typed fields work.
   * **Opaque resource IDs, immutable identity & `/v1/me` principal scoping:** Use
     `>= 128-bit` CSPRNG IDs or `UUIDv4` (prefixed, e.g., `ord_...`) on user/tenant
     resources — ban sequential or guessable IDs, and `UUIDv7`/`ULID` (they leak
     creation time and volume) unless creation time is already public. Internal
     primary keys may still be `BIGINT`/`UUIDv7` for index locality behind a
     separate random public ID (see the data-modeling and storage guidance on
     primary keys). Separate immutable server-assigned `id` from untrusted
     mutable `display_name`, and derive caller scope from the verified token
     (`/v1/me/...`) rather than trusting `user_id`/`tenant_id` in URLs or bodies.
   * **Explicit `optional` field presence (`proto3` / Go zero-values):** Require
     explicit field presence (`optional` / `has_*` / pointer types) whenever `0`,
     `""`, or `false` differs semantically from "omitted" (especially in `PATCH`
     inputs, numeric limits, and boolean security toggles).
3. **Additive evolution & disciplined `Sunset` lifecycle:**
   * Evolve APIs additively (new optional request fields with safe defaults, new
     response fields that clients ignore when unknown). Bump major versions (`/v2`,
     `package foo.v2`) only when an invariant fundamentally changes.
   * **No zombie `/v1` routes:** When retiring fields or `/v1` endpoints, emit
     `Deprecation` and `RFC 8594` `Sunset` headers, monitor caller-drain telemetry,
     and enforce scheduled removal dates so legacy routes never linger outside current
     auth and validation controls.
4. **When LLM agents are intended callers (tool or function-calling surface):**
   Apply this item only then; it is protocol-neutral.
   * **Keep descriptions dry — never repeat the schema in prose:** Tool and
     parameter descriptions state *what* it does and *when* to call it; declare
     types, `enum` values, defaults, and bounds in the input schema (saves
     prompt tokens and prevents doc/schema drift).
   * **Atomic, composable tools & raw inputs:** Accept raw user inputs instead of
     forcing the agent to do arithmetic/formatting, avoid hardcoding flow-control
     rules (`"don't call B after A"`) in descriptions, and return consistent
     post-update state.
   * **Count tokens as cost:** Every tool definition and every response is paid
     for on each turn. Keep the tool count small, return only the fields the task
     needs, and declare an output schema only where the caller chains on the
     result. If errors come back as structured values, the output schema must
     admit the error shape, or validation swallows the self-correction hints.
   * **Safety metadata is never enforcement:** Mark read-only, destructive or
     irreversible, and untrusted-content tools with whatever annotations the
     protocol offers, and still enforce authorization and user confirmation
     server-side, outside the agent's control.
   * **Delegated user tokens & cross-call business-logic invariants:** Authenticate
     user-triggered agent calls with **short-lived, task-scoped delegated tokens**
     (`RFC 8693` Token Exchange `act` claim + narrow per-service `aud`) — **never** a
     broad agent service token. Enforce **server-side cross-call state invariants**
     (atomic redemption locks, mutually exclusive transitions, cumulative velocity
     caps) so agents cannot chain individually valid calls into business-logic abuse
     (e.g., voucher stacking or split-threshold transfers).

---

## 2. Two-Horizon Errors: LLM/Client Self-Correction Without Internal Leakage

Vague `"400 Invalid input"` responses trap LLM agents and client integrators in
blind retry loops — while dumping raw DB/exception strings hands attackers schema
names, file paths, and enumeration oracles. Solve both with a **strict Two-Horizon
Error Contract** (`RFC 9457` Problem Details / `google.rpc.Status`):

| Error Horizon | HTTP / RPC Class | What to Return (High-Signal for Agents) | What to Strip / Mask (Zero Recon Leakage) |
| --- | --- | --- | --- |
| **Horizon A: Caller Contract Violations** | `400`, `409`, `413`, `415`, `422`, `429` (`INVALID_ARGUMENT`, `ALREADY_EXISTS`, `ABORTED`, `RESOURCE_EXHAUSTED`) | Machine `code` enum, **all** failing field `pointer`s (`"/items/1/qty"`), violated public rule (`min`, `max`, `allowed_values`, `expected_type`, `did_you_mean` for unknown fields), `retryable`, `retry_after_ms`, concrete `remediation` referencing **only public parameters**, and `trace_id`. | Raw regex source if proprietary, internal SQL constraint names (`idx_users_email_uniq`), parser stack frames, or values of *other* tenants' conflicting records. |
| **Horizon B: Auth, Tenancy, Existence & Server Faults** | `401`, `403`, `404`, `500`, `502`, `503`, `504` (`UNAUTHENTICATED`, `PERMISSION_DENIED`, `NOT_FOUND`, `INTERNAL`, `UNAVAILABLE`) | Generic stable `code` (`INVALID_CREDENTIALS`, `NOT_FOUND`, `INTERNAL_ERROR`), `retryable` (`bool`), `retry_after_ms` (on `503`), and `trace_id` for support correlation. | **Zero** stack traces, SQL/ORM errors, table/column names, OS paths, internal service hostnames/IPs, SDK versions, or **existence/timing oracles**! |

* **Gate Horizon A strictly behind Authn & Route/Scope Authz:** Never emit Horizon A
  field pointers, `did_you_mean` hints, or `409`/`422` conflict diagnostics before
  `401` Authentication and `403` Route/Scope Authorization pass — unauthenticated or
  unauthorized callers must never probe schema shapes or record existence.
* **Anti-enumeration rule:** When an authenticated caller queries `/v1/projects/{id}`
  belonging to another tenant (or lacks read visibility), return **`404 Not Found`**
  identical in shape and timing to a nonexistent ID — never `403 Forbidden` when
  resource existence itself is confidential! Likewise, login/reset endpoints must
  never reveal whether an email/username exists.

---

## 3. Two-Stage Validation, Outbound DTOs & Safe Dry-Runs

Separate cheap pre-auth wire caps from post-auth rich validation so unauthenticated
or unauthorized callers get zero schema or conflict oracles:

1. **Stage 1 — Pre-auth stateless wire & rate caps:** Enforce strict `Content-Type`
   (`415`), maximum request body (`413`) and header bytes, URI length (`<= ~2–8 KiB`,
   `414`), JSON/Protobuf nesting depth, and coarse IP/token-hash rate limits *before*
   full deserialization or auth lookups so malformed floods cannot exhaust RAM/CPU.
2. **Stage 2 — Post-`Authn (401) -> Route/Scope Authz (403)` rich schema & `dry_run`
   validation:** Run schema validation, uniqueness/conflict checks, and first-class
   `validate_only` / `dry_run: true` (returning the planned diff/cost on mutating,
   billing, or bulk endpoints without committing state) **only after** `401` Authn and
   `403` route/scope Authz succeed.
   * **Reject unknown fields on write requests (`additionalProperties: false`):** If
     an LLM or client sends `{"dryRun": true}` instead of `{"dry_run": true}`,
     silently ignoring unknown fields executes a **live production mutation**! Reject
     unknown fields with `400` + `"unknown field 'dryRun'; did you mean 'dry_run'?"`,
     and collect **all** field errors in a single pass rather than failing one field
     at a time across `6` round-trips.
3. **Duplicate-key/param rejection, path hygiene & closed scalar domains:**
   * Reject duplicate query parameters (`?from=a&from=b`) and **duplicate JSON object
     keys** (`{"role":"user","role":"admin"}` — closes first-wins vs. last-wins
     parser-differential bypasses), and reject raw or percent-encoded `CRLF`, NUL, or
     dot-segments (`..`, `..%2f`) in path parameters.
   * Bound every string (`min`/`max` bytes + `UTF-8` `NFC` validity + control-char
     rejection), number (integer or finite range — **reject `NaN`/`Infinity`**; use
     integer minor units or decimal strings for money), enum, ID prefix (`ord_...`),
     array length (`1 <= len <= max_batch`), and `proto3`/Go `optional` field presence
     (`has_*` / pointer) whenever `0`, `""`, or `false` differs from "omitted".
4. **Explicit outbound response DTOs & field redaction:** Project responses through
   dedicated public DTOs/Protobuf messages — **never** serialize raw DB/ORM structs
   directly to the wire (`API3` excessive data exposure). Keep internal
   `google.rpc.Status` details separate from public error payloads, and annotate
   secrets/PII (`debug_redact = true` in Protobuf, `x-sensitive: true` in OpenAPI) so
   loggers and trace exporters redact them automatically.

---

## 4. High-Performance Operations: Batching, Pagination, Masks & Async

Design APIs so callers never have to issue `1,000` serial requests in a loop:

1. **Typed Resource Batch Endpoints (`BatchGet`, `BatchCreate`, `BatchUpdate`):**
   * Prefer typed per-resource batch operations (`POST /v1/orders:batchGet`, `POST
     /v1/orders:batchCreate`) over untyped `"HTTP-in-HTTP"` sub-request multiplexers
     (which bypass route-level rate limits, authz, and schema validation!).
   * **Hard batch bounds:** Enforce `max_items` (`e.g., <= 100` or `<= 500`) and
     total byte ceiling on every batch call, advertising `max_batch_size` in schema
     descriptions and `400`/`413` errors.
   * **Explicit batch atomicity & partial-failure contract:**
     * Choose **Atomic (`all-or-nothing`)** when items form one logical unit, OR
     * **Ordered Per-Item Results (`results[0..N-1]` matching request index 1:1)**
       with per-item `{ status, data | error }` + **per-item `idempotency_key`** so
       clients retry *only* transient failed indices without duplicating successes!
2. **Cursor / Keyset Pagination (`O(log N)`) & Bounded Query Windows:**
   * Every collection endpoint bounds `limit` (`default 50`, `max <= 200–1000`) and
     paginates via an opaque `cursor` / `page_token` (`next_cursor`, `has_more`) —
     avoiding `offset` scans and expensive `COUNT(*)` totals on large tables.
   * **Bound time-range spans & indexed filter/sort fields:** Cap list/analytics
     query time windows (e.g., `<= 31d`) and restrict `filter`/`order_by` to indexed
     allowlisted columns — `limit=50` over an unindexed multi-year range still runs a
     500M-row "Query of Death"!
3. **Payload & Round-Trip Efficiency:**
   * **Sparse field masks (`fields` / `FieldMask`):** Let callers request only
     needed fields (or exclude expensive computed/joined sub-resources by default).
   * **Conditional requests & optimistic concurrency:** Emit `ETag` headers; honor
     `If-None-Match` (`304 Not Modified`) on reads and `If-Match` (`412 Precondition
     Failed`) on concurrent updates.
   * **Idempotency on every retriable write:** Require `Idempotency-Key` on
     non-idempotent `POST`/`PATCH` mutations — returning **`422
     IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`** (`retryable: false`) when a key is
     reused with a different request-body hash, and **`409
     IDEMPOTENCY_KEY_IN_FLIGHT`** (`retryable: true`, with `retry_after_ms`)
     when a concurrent request with the same key is still executing!
   * **Async Operations (`202 Accepted`) & Streaming (`NDJSON`/SSE/gRPC):** Return
     an `Operation` handle (`GET /v1/operations/{id}`) for work `> 1–2 s`, and use
     framed streaming with backpressure for large exports or token streams.
4. **Protocol & Facade Bounds (gRPC & GraphQL):**
   * **gRPC message & deadline caps:** Configure explicit `MaxRecvMsgSize` and
     `MaxSendMsgSize` on servers and clients, and require `SLA + margin` deadlines so
     stalled upstreams cannot pin workers indefinitely.
   * **GraphQL & aggregation-facade fan-out caps:** Require persisted/allowlisted
     queries in production (or enforce strict depth, alias, and static cost caps
     pre-execution, with public introspection disabled) **plus** a hard per-request
     ceiling on outbound backend fan-out RPCs.

---

## 5. Zero-Trust Security, Rate Limiting & Resilience

* **Opaque edge tokens, sender-constrained bearers & strict JWT verification:**
  Prefer **opaque external tokens** exchanged at the edge gateway for short-lived
  internal tokens. Bind high-value tokens via **RFC 8705 mTLS** or **RFC 9449 DPoP**
  to prevent replay. When verifying JWTs, pin allowed signing algorithms (`alg`
  allowlist — reject `none` and symmetric/asymmetric confusion!), require `iss`,
  **narrow per-service `aud`**, and short `exp`, forbid arbitrary `jku`/`x5u` fetches
  or unvalidated `kid` path/SQL characters, support revocation, and never pass bearer
  tokens in URL query strings (leaks via referrers and access logs!).
* **Dual identity & RFC 8693 Token Exchange on east-west calls:** Authenticate and
  authorize **both** calling workload (`SPIFFE` mTLS SVID) **and** end-user or NPE
  service account on every internal hop (never add `skipUserAuthz` bypasses for batch
  jobs!). Exchange tokens per hop via **RFC 8693 (`act` claim + target `aud`)** —
  especially for AI-agent callers — instead of forwarding broad upstream tokens.
* **Service-discovery registry security:** Require workload mTLS/`SPIFFE` attestation
  to register endpoints, use separate read-only credentials with namespace-scoped
  visibility for lookups, and evict unhealthy instances via active health checks.
* **`Quota != Rate Limit` & metered cost circuit breakers:** Separate short-window
  (`10s–5m`) per-caller rate/concurrency limits (`RateLimit-Limit`,
  `RateLimit-Remaining`, `RateLimit-Reset`, `Retry-After`) from daily/monthly billing
  quotas so callers cannot exhaust capacity or budgets in a single burst. Enforce hard
  spend/cooldown circuit breakers and kill-switches on **SMS/OTP**, **payment**, and
  **metered GenAI/LLM** endpoints — plus output DLP/redaction on unstructured GenAI
  responses before returning or chaining them.
* **Signed, replay-safe webhooks:** Sign outbound webhook payloads with `timestamp +
  HMAC-SHA256` (`v1=...`), rotate secrets with dual-key overlap, enforce short
  timestamp tolerance (`<= 5 min`), and include a unique `event_id` for receiver
  deduplication.

---

## Before You Finish (`api-design` Checklist)

| Smell / Anti-Pattern | Fix |
| --- | --- |
| `400` returns only `"Invalid input"` (agents guess blindly) OR `500` leaks SQL/stack trace | Use Two-Horizon `RFC 9457` errors: expanded field/constraint hints on `4xx`, opaque + `trace_id` on `5xx`/auth |
| Rich `400`/`409`/`422` validation runs before Authn/Authz, or duplicate JSON keys/params accepted | Gate Stage 2 validation behind `401` Authn -> `403` Authz; reject duplicate query params and duplicate JSON keys |
| Write endpoint silently ignores unknown fields (`dryRun` typo executes live delete!) | Reject unknown request fields (`400 UNKNOWN_FIELD` + edit-distance `"did you mean 'dry_run'?"`) |
| `403` vs `404` or sequential IDs / URL `user_id` enable cross-tenant enumeration | Use `>= 128-bit` CSPRNG/`UUIDv4` IDs, `/v1/me` token scoping, uniform `404` on foreign IDs, uniform auth errors |
| Raw DB/ORM struct serialized directly to JSON, or unmonitored `/v1` routes left running forever | Project explicit public response DTOs (`debug_redact`/`x-sensitive`); emit `Deprecation` + `RFC 8594` `Sunset` headers |
| Callers forced into `N` serial `GET`/`POST` calls with no batch endpoint | Add typed `:batchGet` / `:batchCreate` with hard `max_items` cap + per-item idempotency |
| Unbounded list time window, `page=5000` `OFFSET` pagination, or `100k/day` quota with no burst cap | Cap query time-range spans + keyset `cursor`; pair daily quotas with `10s–5m` rate limits + SMS/payment/GenAI breakers |
| Upstream JWT or broad agent service token forwarded across internal hops (`A -> B -> C`) | Enforce dual identity (`SPIFFE` mTLS + user/NPE) and `RFC 8693` Token Exchange (`act` + narrow `aud`) |
| Retrying a timed-out `POST /payments` charges customer twice | Require `Idempotency-Key` persisted atomically with request-body hash check |
| Speculative endpoints/entities added "just in case" | Delete until a concrete caller workflow requires them |

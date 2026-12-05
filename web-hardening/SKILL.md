---
name: web-hardening
description: >-
  Web app security: headers, CSP, CSRF, cookies, sessions, object
  authorization, SSRF, uploads, safe compression and caching. Use when adding
  or changing routes, handlers, headers, cookies, or static assets.
last_updated: 2026-12-05
---

# Web hardening (security × performance)

A transferable method for security-hardening an HTTP backend's surface while keeping request
latency and CPU cost low — structuring headers, request gates, typed response writers, CSP,
and compression so safety holds by construction and is enforced by conformance tests.

## The four principles everything else follows from

1. **One owner per security concern.** Security headers, request gates, and response-shape
   rules each live in exactly ONE file. A property enforced in one place is a property a
   reviewer can verify in one place — and one a new handler cannot forget or weaken.
   Anything set per-handler will eventually be set wrong or not at all.

2. **Default-on protection; exemptions are data, not absent code.** Protection applies to
   every route that exists or will ever exist; opting OUT is an explicit, commented entry in
   a table (`routeGuards`), each stating *why* the route has no attack surface of that kind.
   The failure mode this kills: a new state-changing handler shipping unprotected because
   its author didn't know to add a check. With a table, the unlisted default is the safe one.

3. **Safe by construction, not by review.** Handlers never hand-set Content-Type or build
   responses ad hoc — they call typed writers (`writeJSON`/`writeHTML`/`writeDownload`)
   that bundle the safety properties (XSSI prefix, charset, attachment disposition) with the
   media type. An unsafe response becomes hard to *express*, not merely against the rules.

4. **Conformance tests, not promises.** Every "we always/never do X" claim gets a test that
   would fail if it stopped being true. The five patterns that carry the design:
   - **Source scan**: no file outside the owner file names a security header.
   - **Exemption honesty**: every route exempted as "bearer-only" provably rejects a request
     authenticated only by a cookie.
   - **Emission crawl**: crawl every HTML route, extract each inline script/style, assert its
     hash is in the CSP — an unregistered inline block fails the build, not the browser.
   - **Uniform-rule sweep**: hit every JSON endpoint, assert the prefix/headers. A rule with
     carve-outs can't be tested; make the rule uniform so it can be.
   - **Cross-tenant sweep**: every route with an object ID, called as another user, returns
     404 (see "Beyond the HTTP surface").

## Request-gate order (middleware wraps the whole mux)

Host validation → Fetch-Metadata isolation → CSRF gate → cache discipline → handler.
Blocked requests still get the security headers (an error response is still a response) and
still get metered (wrap security *inside* observability).

- **Host validation**: allowlist derived from deploy config (TLS domain + www + operator
  extras); off when nothing is configured (dev). Exempt the health endpoint — an IP-addressed
  LB probe must not take the site down to protect the word "ok".
- **Fetch Metadata**: FAIL OPEN when `Sec-Fetch-*` is absent — those headers come only from
  browsers, so native clients, webhooks, and crawlers sail through; the policy only ever
  tightens a real cross-site browser request. Refuse cross-site subresource/fetch loads AND
  cross-site framing destinations **before** authentication/authorization checks (preventing
  timing/existence leaks), and emit `Vary: Sec-Fetch-Dest, Sec-Fetch-Mode, Sec-Fetch-Site` so
  CDNs never serve a cached same-origin response cross-site. Allow `same-site` only if every
  subdomain under your eTLD+1 is equally trusted (otherwise restrict to `same-origin` and
  `none`). Don't rely on this for CSRF — it's depth, not the defense.
- **CSRF**: see the taxonomy below. Cap the form body (`MaxBytesReader`) *before* parsing.
- **Cache discipline (`no-store` vs. `bfcache`):** Any request carrying a credential
  (cookie, Authorization) or under `/api/` defaults to `Cache-Control: no-store`; public
  handlers set their own and win. Keep `no-store` strictly for sensitive/credentialed pages
  (it disables the browser **Back-Forward Cache / `bfcache`**); for non-sensitive public
  pages that simply require freshness, use `Cache-Control: no-cache` so revalidation happens
  without sacrificing instant Back/Forward restores.

## Guard taxonomy (why a route is exempt from CSRF)

CSRF exists because browsers attach ambient credentials to requests the user never intended.
A route's guard names which credential model it uses — and therefore whether CSRF applies:

| guard | credential | CSRF surface |
|---|---|---|
| `guardXSRF` (default) | session cookie | yes — same-origin signal + signed double-submit token |
| `guardBearer` | Authorization header only | none — no ambient credential (test enforces it) |
| `guardSigned` | signature over the body (webhooks) | none — the sender is a server |
| `guardCapability` | high-entropy URL is the whole capability | none — nothing ambient to abuse |

CSRF token lessons:
- Token = `nonce.HMAC(server_key, "csrf|" + origin + "|" + session_id + "|" + nonce)` (using a
  random pre-login anti-fixation cookie ID as `session_id` before authentication, then rotating
  both the session and CSRF cookies at login): origin-bound (worthless at another deployment),
  key-rotatable, and **session-bound**. Session-unbound tokens (`HMAC(key, origin | nonce)`)
  allow **cookie tossing** whenever `__Host-` is unavailable (plain HTTP dev/LAN, or sibling
  subdomains), because an attacker on a sibling subdomain or MITM path can mint or harvest a
  valid token for their own browser and plant a `Domain=`/path-scoped CSRF cookie on the victim.
- **Keep the token stable within a session (rotate at login/privilege change, never per render).**
  Per-render rotation breaks multi-tab and back-button forms with spurious 403s. Pair `__Host-`
  (on HTTPS) + `SameSite=Strict` with session binding so the cookie is both unpinnable and
  useless to any other session.
- Reject a *repeated* token parameter outright — duplicate-parameter resolution is where
  parser-differential attacks live. There is no legitimate request with two tokens.
- On failure, distinguish intent: a declared foreign Origin is an attack → hard 403; a
  same-origin miss is a stale form → 303 back to the GET, which re-issues a matching token
  (self-heal, no dead end). Portal pages that embed the token are `no-store`.
- A missing token field must fail, not skip the check ("validate only if present" is a bypass).

## Response shapes

- **JSON**: `application/json; charset=utf-8` + `)]}'\n` XSSI parser-breaker + `Content-
  Disposition: attachment` — on EVERY JSON response, no carve-outs (uniformity is what makes
  it testable). Clients strip the prefix tolerantly (optional), so rollout order doesn't matter.
  Error bodies carry fixed generic copy — never internal error strings, paths, or stacks.
- **HTML**: compile-time literals or a contextually auto-escaping template engine. No handler
  concatenates request data into markup. Error pages: fixed copy per status, no request echo.
- **Bytes you don't vouch for** (client-uploaded blobs, relayed upstream bodies, downloads):
  `application/octet-stream` + attachment with a server-chosen filename. A proxy/relay PINS
  the response Content-Type rather than echoing upstream's — otherwise a compromised upstream
  chooses how a browser interprets bytes served from YOUR origin.
- Account-enumeration discipline: one generic failure message for unknown-user and
  bad-password; spend a dummy hash for unknown users so timing doesn't tell them apart;
  constant-time comparison for every secret (tokens, codes, webhook signatures).

## CSP & staged policy rollout

Hash-allowlist inline content; compute the policy ONCE at startup. The trick that makes it
maintainable: every inline block the binary can emit is a *named constant/function*
(`inlineThemeScript()`, `oauthBridgeScript`) that both the page template and the policy
hash — so markup and policy cannot drift, and the emission-crawl test catches a new block.
`script-src` = hashes only when you serve no script files (stronger than `'self'`); when
dynamic or third-party loaders prevent hashes-only, use **per-request nonces + `'strict-dynamic'`**
— **never** URL/domain allowlists (`https://cdn.example.com`), which are bypassable via open
redirects, JSONP, and supply-chain paths on that origin. Set `object-src 'none'`,
`base-uri 'none'`, and `frame-ancestors 'none'` (or `'self'`); pair
`require-trusted-types-for 'script'` with `trusted-types 'none'` (when zero dynamic DOM sink
policies are needed) or an explicit `trusted-types <policy-name>` allowlist (without
`trusted-types`, scripts can still call `trustedTypes.createPolicy(...)` arbitrarily) to close
DOM sinks at runtime. Concede narrowly and visibly (e.g. `style-src-attr 'unsafe-inline'` for
legacy inline style= attributes — attribute styles can't execute script).

- **Staged rollout & reporting (`Reporting-Endpoints`):** On existing apps, deploy
  `Content-Security-Policy-Report-Only` (and `COOP-Report-Only` / `COEP-Report-Only`) first
  with `Reporting-Endpoints` (including a `default` endpoint for deprecation/crash reports) and
  `'report-sample'` in `script-src`; run across real traffic before enforcing, keep `report-to`
  wired after enforcement to catch regressions, filter extension/crawler noise, and scrub PII,
  tokens, or secret query strings before persisting reports.

## Browser isolation, companion headers & session lifecycle

- **HSTS (staged rollout):** Emit `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload`
  over HTTPS — start with a short `max-age` (e.g. `300`) during initial rollout before raising to
  one year / `preload`, so a TLS misconfiguration cannot lock users out until cache expiry.
- **Companion headers (low-risk, deploy in parallel):** Set `X-Content-Type-Options: nosniff`
  (paired with exact `Content-Type`), `Referrer-Policy: strict-origin-when-cross-origin`,
  `X-Frame-Options: DENY` (or `SAMEORIGIN`) alongside CSP `frame-ancestors`, and
  `Permissions-Policy: camera=(), geolocation=(), microphone=()` disabling unused features
  (audit third-party embeds before blocking).
- **Cookies:** Prefer `__Host-` (`Secure; HttpOnly; Path=/`, no `Domain`) for single-origin
  cookies and `__Secure-` only when cross-subdomain scope is required; default to
  `SameSite=Strict` or `Lax`. When legitimately embedded in third-party iframes, require
  `SameSite=None; Secure; Partitioned` (CHIPS) — never unpartitioned `SameSite=None`.
- **COOP & CORP (XS-leak & cross-origin read defense):** Default to
  `Cross-Origin-Opener-Policy: same-origin-allow-popups` (blocks hostile openers without
  breaking app-initiated OAuth/payment popups) and `Cross-Origin-Resource-Policy: same-origin`
  for app-internal/authenticated responses (`same-site` for trusted subdomains; `cross-origin`
  only for intentionally public embeddable assets).
- **Cross-Origin Isolation (opt-in only when `SharedArrayBuffer` / Wasm threads are needed):**
  Use `COOP: same-origin` + `COEP: require-corp` cross-browser (every subresource must send an
  explicit CORP header), or Chromium's `Document-Isolation-Policy: isolate-and-credentialless`.
  Skip if the app does not need `SharedArrayBuffer`.
- **CORS (permission grant, not a defense):** Validate `Origin` against an explicit allowlist
  and echo the matched origin with `Vary: Origin`; never combine `*` with
  `Access-Control-Allow-Credentials: true`.
- **Logout termination:** Send `Clear-Site-Data: "cookies", "storage", "cache"` on logout
  endpoints.
- **WebAuthn / Passkeys (backend verification):** Use a vetted language-native FIDO2 library
  (`go-webauthn`, `py_webauthn`, `webauthn4j`, etc. — never hand-rolled cryptography) over
  Secure Contexts with strict RP ID domain suffix matching; treat **AAGUID as an unverified UX
  hint only**, never for cryptographic or access-control decisions.

## Beyond the HTTP surface — what an attacker with an account does next

Everything above stops a hostile *page* from abusing the user's browser. None of it stops a
hostile *user* with a valid login and curl, or a request the server itself is tricked into
making. These follow the same four principles: one owner, default-on, safe by construction,
and a conformance test per claim.

### Object-level authorization (the most common real web vulnerability)

- **Make the unscoped fetch inexpressible.** Handlers never load an object by ID alone. They
  go through an accessor already bound to the caller (`store.For(session).Invoice(id)`) whose
  query carries the owner/tenant predicate. A raw `GetByID` is not exported to handlers, so a
  new handler cannot forget the check — the same move as the typed response writers.
- **Deny by default at the route table.** Each route declares who may call it (anonymous,
  any user, owner of `:id`, role). An undeclared route fails closed and fails the build.
  Admin routes live on their own mux behind one guard, not sprinkled `if isAdmin`.
- **One status for "not yours" and "not there"**: 404 for both, so IDs can't be enumerated by
  the 403/404 difference. Unauthenticated is 401.
- **No mass assignment.** Decode request bodies into explicit request structs with only the
  client-settable fields; never bind JSON straight onto the stored model (`role`, `owner_id`,
  `verified`, `balance` arrive in the body the day someone does).
- **Conformance test — cross-tenant sweep:** enumerate every route with an ID parameter *from
  the router* (so new routes are covered without anyone remembering), create the object as
  user A, then call the route as user B and as nobody: expect 404 and 401 on every method.
  A second sweep posts forbidden fields (`role`, `owner_id`) and asserts they did not change.

### SSRF — every server-side fetch of a user-influenced URL

Webhooks, link previews, import-from-URL, image proxies, PDF/screenshot renderers, and
OIDC/metadata discovery all make the server a client the attacker aims. The targets are the
cloud metadata service, loopback admin ports, and the private network.

- **One outbound client owns these fetches** (source-scan test: no other file builds an HTTP
  client for user-supplied URLs).
- **Check the address you connect to, not the string you parsed.** Resolve, then validate the
  *resolved IP* inside the dialer (Go: `net.Dialer.Control`; elsewhere a custom
  connector/resolver) so DNS rebinding and alternate IP spellings (`2130706433`, `0177.0.0.1`,
  `[::ffff:127.0.0.1]`) cannot slip past a string check. Deny loopback, RFC 1918,
  link-local (`169.254.0.0/16`, `fe80::/10`), CGNAT `100.64.0.0/10`, ULA `fc00::/7`,
  IPv4-mapped and NAT64 forms of all of those, `0.0.0.0/8`, and multicast.
- **Redirects re-enter the check** on every hop (or are disabled). `http`/`https` only, port
  allowlist, connect and total timeouts, response size cap, no ambient credentials or
  internal headers forwarded.
- **Don't echo what you fetched.** Return a status, not the upstream body or error text, where
  the feature allows it; a blind SSRF is far less useful than a reading one.
- **Backstop in the network**, because the app check will someday have a bug: egress tier E1
  and the metadata block (`harden` `references/firewall.md` §2.8), or route these fetches through an
  allow-listing proxy such as Smokescreen.
- **Conformance test:** a table of hostile URLs — loopback, metadata, `[::1]`, decimal and
  octal IPs, a hostname that resolves to a private address, a public URL that redirects to a
  private one — each must be refused by the owner client.

### WebSockets and other long-lived channels

- The CSRF gate does not run on a WebSocket upgrade (it is a GET), CORS does not apply, and
  the browser attaches cookies to the handshake. **Check `Origin` against the exact allowlist
  in the upgrade handler** — cross-site WebSocket hijacking is CSRF with a read channel.
  Add the upgrade route to `routeGuards` with its own guard so it is not silently exempt.
- Authorize each subscription and message, not just the connection: a socket opened before a
  role change or logout must lose access. Re-check on a timer or close sockets on session
  revocation.
- Cap message size, messages per second, and connections per session; idle-timeout.
- **Conformance test:** an upgrade with a foreign `Origin` is refused; a socket whose session
  is revoked stops receiving.

### Session lifecycle

- Session IDs: ≥128 bits from the CSPRNG, opaque, **stored hashed** server-side (a database
  leak is then not a session-hijack kit). Rotate at login and privilege change (above).
- **Idle and absolute timeouts**, enforced server-side. **Logout and password change revoke
  the server record** — clearing the cookie alone leaves a stolen copy valid. Offer "sign out
  everywhere".
- Self-contained tokens (JWT) used as sessions cannot be revoked: keep them minutes-short
  with a server-side refresh you can revoke, pin the algorithm, and verify `aud`/`iss`.
- **Recovery is an authentication path.** Reset tokens: single-use, short-lived, stored
  hashed, bound to the account; build the link from configured origin, never the request's
  `Host`; on use, revoke all sessions. Same generic response for known and unknown accounts.
- Step-up (re-auth or passkey) for the actions that end an account: email/password change,
  MFA removal, API-key creation, payout details.

### Uploads, redirects, injection

- **Uploads:** server-chosen storage name, outside any served directory; never the client's
  filename or Content-Type. Serve via the "bytes you don't vouch for" writer, ideally from a
  separate origin with no cookies. SVG and HTML are script. Re-encode images; extract archives
  with entry-count, total-size and path checks (zip-slip, bombs — fuzz them, `harden-build`).
- **Redirect targets** (`next=`, `return_to=`): accept only a path starting with one `/` and
  not `//` or `/\`, or an allowlisted origin. OAuth: exact `redirect_uri` match, `state`, PKCE.
- **Injection:** parameterized queries only; processes started with argument arrays, never a
  shell string; templates are code and never come from users; no native deserialization of
  request data. Source-scan test: no string-built SQL and no `sh -c` outside an allowlist.
- **Paths from requests:** resolve, then verify the result is inside the intended root.

### Security events worth logging

Login success/failure, authorization denials (the 404s from the sweep above, tagged), CSRF
and Origin rejections, rate-limit hits, SSRF-client refusals, recovery and MFA changes, admin
actions — with actor, object ID and request ID, never secrets, tokens or bodies. A burst of
authorization denials for sequential IDs is the signature of enumeration; alert on it
(`harden` `references/host.md` §9).

## Compression — a security decision first

Compressing a response that mixes a **secret** with **attacker-influenced content** is the
BREACH side channel: the compression ratio leaks the secret. Therefore:
- gzip is **opt-in per route**, applied at the registration site (visible in the router),
  never as a global middleware. Public, token-free routes only — never login/portal pages
  (CSRF token in body), never `/api/` (session tokens in JSON).
- Compress at **build time** where content is static: emit `asset.gz` beside the identity
  file (deterministic — `mtime=0` — so the committed bytes are diff-stable), embed both,
  serve the pre-gzipped bytes directly. Zero per-request CPU for the hottest assets.
- Runtime gzip (articles, generated pages): pooled writers; pass Range requests and non-200s
  through uncompressed; `Vary: Accept-Encoding`.

## Asset pipeline & caching

- **Minify at build time with machine-checked preconditions.** A safe minifier is only safe
  under stated source constraints (no `calc()`, no descendant-combinator-before-pseudo, no
  structural chars in strings…). Encode each constraint as a check that FAILS THE BUILD with
  instructions — the constraint outlives the person who knew about it.
- **One shared bundle across surfaces**; scope collision-prone vocabulary structurally
  (e.g. every marketing rule under `body.site`, a class only marketing pages set) instead of
  relying on "these files are never loaded together" — that claim rots the day it's false.
- **Embedded content gets a build-time Last-Modified.** Inject a build stamp (`-ldflags`);
  fall back to the executable's mtime. Embedded FS files have zero mtime — without this,
  every response is uncacheable-by-date; with it, returning visitors get 304s until the next
  deploy. Embedding itself is a defense: zero filesystem reads → no traversal surface.
- Modest `max-age` + Last-Modified revalidation beats aggressive caching you can't bust.

## Performance discipline that touches security

- **Rate-limit BEFORE expensive work.** The KDF that protects passwords (Argon2id, 64 MiB) is
  a memory-DoS amplifier on any unauthenticated route that reaches it. The limiter is the
  first gate, ahead of CSRF and parsing. (This was a real found bug: the browser signup form
  bypassed the limit its JSON twin enforced.)
- **Bound every input before parsing it**: request body caps per shape (a JSON API body is
  KBs, not MBs), form-body cap before `ParseForm`, `MaxHeaderBytes`, server read/write/idle
  timeouts. Unbounded parse cost is free amplification for an unauthenticated caller.
- **Precompute what is per-request-constant**: CSP string, error pages, page templates, docs
  pages — build once at startup. The 404 path is the most-hammered junk route on a public
  server; it should allocate nothing.
- **One filesystem/directory listing per request** — resolve metadata once and pass it down;
  a handler that re-lists to find what it already knows is the common accidental O(2n).
- Hoist duplicated auth-resolution into helpers (`requireSession`, `householdOf`) — dedup is
  a security property here: five copies of a fallback is five places for one bug.
- Durability: whole-file atomic writes (temp → fsync → rename) for small JSON state; hash
  content *while* streaming to temp when the name depends on the digest.

## When adding a new route — the 60-second checklist

1. Which guard? If not cookie-authenticated, add the exemption row WITH its reason.
   Who may call it, and whose objects may it touch? Declare it in the route table and load
   objects only through the caller-scoped accessor. WebSocket upgrade? `Origin` check.
2. Responses through the typed writers only, with baseline headers (HSTS, `nosniff`, CORP, COOP,
   `Referrer-Policy`, `Permissions-Policy`, `Vary` on `Sec-Fetch-*`/`Origin`). New inline
   script/style? Register its hash (or nonce + `'strict-dynamic'`) and keep `report-to` wired.
3. Any secret in the response body? Then it must not be on a compressed route. Logout route?
   Emit `Clear-Site-Data: "cookies", "storage", "cache"`.
4. Input caps: body size, parameter validation to typed values, reject repeated params.
5. Expensive work (KDF, upstream calls, big parse)? Rate-limit or entitle-gate in front.
   Fetches a URL the user influenced? Only through the SSRF-safe client. Redirects to a
   request-supplied target? Relative path or allowlist only.
6. Static/embeddable output? Cache headers + build-time Last-Modified; precompute if constant.
7. Run the conformance tests — they exist to catch what this checklist missed.

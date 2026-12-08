# Beyond the HTTP surface — what an attacker with an account does next

Headers, CSP, CSRF and cookies (`SKILL.md`) stop a hostile *page* from abusing the user's
browser. None of it stops a hostile *user* with a valid login and curl, or a request the
server itself is tricked into making. These follow the same four principles: one owner,
default-on, safe by construction, and a conformance test per claim.

## Object-level authorization (the most common real web vulnerability)

- **Make the unscoped fetch inexpressible.** Handlers never load an object by ID alone. They
  go through an accessor already bound to the caller (`store.For(session).Invoice(id)`) whose
  query carries the owner/tenant predicate. A raw `GetByID` is not exported to handlers, so a
  new handler cannot forget the check — the same move as the typed response writers.
- **Deny by default at the route table.** Each route declares who may call it (anonymous,
  any user, owner of `:id`, role). An undeclared route fails closed and fails the build.
  Admin routes live on their own mux behind one guard, not sprinkled `if isAdmin`.
- **One status for "not yours" and "not there"**: 404 for both, so IDs can't be enumerated by
  the 403/404 difference. Unauthenticated is 401.
- **No mass assignment on input; no raw model serialization on output.** Decode request bodies
  into explicit request structs with only the client-settable fields (never bind JSON straight
  onto the stored model where `role`, `owner_id`, `verified`, `balance` live), and project
  responses only through explicit public response DTOs so internal DB columns (`password_hash`,
  `mfa_secret`, internal billing flags) cannot leak onto the wire (`API3`).
- **Conformance test — cross-tenant & DTO sweep:** enumerate every route with an ID parameter
  *from the router* (so new routes are covered without anyone remembering), create the object as
  user A, then call the route as user B and as nobody: expect 404 and 401 on every method.
  A second sweep posts forbidden fields (`role`, `owner_id`), asserts they did not change, and
  validates outbound JSON against the public response DTO schema.

## SSRF — every server-side fetch of a user-influenced URL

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
  and the metadata block (see the firewall egress rules in the Linux server hardening
  guidance), or route these fetches through an allow-listing proxy such as Smokescreen.
- **Conformance test:** a table of hostile URLs — loopback, metadata, `[::1]`, decimal and
  octal IPs, a hostname that resolves to a private address, a public URL that redirects to a
  private one — each must be refused by the owner client.

## WebSockets and other long-lived channels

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

## Session lifecycle

- Session IDs: ≥128 bits from the CSPRNG, opaque, **stored hashed** server-side (a database
  leak is then not a session-hijack kit). Rotate at login and privilege change (`SKILL.md`
  CSRF token lessons).
- **Idle and absolute timeouts**, enforced server-side. **Logout and password change revoke
  the server record** — clearing the cookie alone leaves a stolen copy valid. Offer "sign out
  everywhere".
- Self-contained tokens (JWT) used as sessions cannot be revoked: keep them minutes-short
  with a server-side refresh you can revoke, pin the algorithm, and verify `aud`/`iss`.
- **Opaque edge tokens, sender binding & internal hops:** Prefer opaque tokens at the public
  edge (exchanged at the gateway for short-lived, narrowly `aud`-scoped internal tokens), bind
  high-privilege bearer APIs to client keys via **RFC 8705 mTLS** or **RFC 9449 DPoP**,
  **never** forward raw upstream bearer tokens across services (use RFC 8693 Token Exchange),
  and **never** trust `X-User-*` / `X-Tenant-*` / `X-Forwarded-Client-Cert` headers unless an
  mTLS-authenticated edge proxy stripped client copies first.
- **Recovery is an authentication path.** Reset tokens: single-use, short-lived, stored
  hashed, bound to the account; build the link from configured origin, never the request's
  `Host`; on use, revoke all sessions. Same generic response for known and unknown accounts.
- Step-up (re-auth or passkey) for the actions that end an account: email/password change,
  MFA removal, API-key creation, payout details.

## Uploads, redirects, injection

- **Uploads:** server-chosen storage name, outside any served directory; never the client's
  filename or Content-Type. Serve via the "bytes you don't vouch for" writer, ideally from a
  separate origin with no cookies. SVG and HTML are script. Re-encode images; extract archives
  with entry-count, total-size and path checks (zip-slip, bombs — fuzz them per the release
  binary hardening guidance on fuzzing).
- **Redirect targets** (`next=`, `return_to=`): accept only a path starting with one `/` and
  not `//` or `/\`, or an allowlisted origin. OAuth: exact `redirect_uri` match, `state`, PKCE.
- **Injection:** parameterized queries only; processes started with argument arrays, never a
  shell string; templates are code and never come from users; no native deserialization of
  request data. Source-scan test: no string-built SQL and no `sh -c` outside an allowlist.
- **Paths from requests:** resolve, then verify the result is inside the intended root.

## Security events & per-gate telemetry

- **Structured security audit events:** Login success/failure, authorization denials (the 404s
  from the sweep above, tagged), CSRF and Origin rejections, rate-limit hits, SSRF-client
  refusals, recovery and MFA changes, admin actions — with actor, object ID and request ID,
  never secrets, tokens or bodies. A burst of authorization denials for sequential IDs is the
  signature of enumeration; alert on it (see the Linux server hardening guidance on host
  logging and detection).
- **Per-gate allow/deny counters:** Emit `allow`/`deny` counters for each gate (`authn`,
  `authz`, `csrf`, `rate_limit`, `schema`) tagged by **low-cardinality route template**
  (`GET /v1/orders/{id}`, never raw paths) so a bypassed or fail-open gate shows up immediately
  as a zero-deny or missing-gate anomaly.

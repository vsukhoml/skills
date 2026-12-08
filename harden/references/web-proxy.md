# Reverse proxy and TLS hardening (nginx, Caddy)

The reverse proxy is usually the only public service on the host. Make it boring.
It should terminate TLS, enforce limits, hide internals, and pass a minimal,
trusted view of the client to the apps behind it.

## TLS

- **Protocols:** TLS 1.2 + 1.3, using Mozilla's "intermediate" profile (or
  "modern", TLS 1.3 only, when every client supports it). Caddy's defaults
  already comply.
- **Certificates are getting shorter-lived.** CA/B Forum ballot SC-081 limits
  public TLS certs to 200 days from March 2026, 100 days from March 2027, and
  47 days from March 2029. Let's Encrypt also offers 6-day certs. Fully
  automated ACME renewal is mandatory, and so is **monitoring expiry**
  independently.
- **OCSP stapling.** Let's Encrypt ended its OCSP service in 2025, so its certs
  carry no OCSP URL. Remove `ssl_stapling` for LE certs; nginx otherwise warns
  on every reload. Keep stapling only for CAs that still run OCSP.
- **Certificate Transparency** publishes every hostname you get a cert for.
  Internal hostnames on public certs are discoverable. Use a wildcard or an
  internal CA if that matters (it is not access control either way).
- `ssl_session_tickets off` (nginx), unless you rotate ticket keys, to preserve
  forward secrecy. Caddy rotates them automatically.

## nginx

```nginx
# http {} level
server_tokens off;
client_max_body_size 10m;                 # per-location overrides for uploads
client_body_timeout 15s;                  # slowloris
client_header_timeout 15s;
keepalive_timeout 30s;
send_timeout 15s;
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/m;
limit_conn_zone $binary_remote_addr zone=perip:10m;

ssl_protocols TLSv1.2 TLSv1.3;
ssl_prefer_server_ciphers off;            # TLS 1.3 + modern clients choose well
ssl_session_cache shared:SSL:10m;
ssl_session_timeout 1d;
ssl_session_tickets off;

# Catch-all: scanners hitting the bare IP or an unknown Host get nothing,
# not your first vhost (which leaks which apps exist).
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    listen 443 ssl default_server;
    listen [::]:443 ssl default_server;
    ssl_reject_handshake on;               # nginx >= 1.19.4: no cert needed for the catch-all
    return 444;
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name app.example.com;
    ssl_certificate     /etc/letsencrypt/live/app.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.example.com/privkey.pem;

    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;   # add preload only deliberately
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
    add_header Content-Security-Policy "frame-ancestors 'none'" always;               # app-specific CSP belongs to the app

    limit_conn perip 50;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;   # overwrite, don't append client-supplied values
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header Forwarded "";                   # strip RFC 7239 header unless minted here
    # Strip spoofable identity, auth-subrequest, rewrite & mesh headers unconditionally:
    proxy_set_header X-Forwarded-Client-Cert "";
    proxy_set_header XFCC "";
    proxy_set_header X-SSL-Client-Verify "";
    proxy_set_header X-SSL-Client-S-DN "";
    proxy_set_header X-SSL-Client-Cert "";
    proxy_set_header X-Original-URL "";
    proxy_set_header X-Rewrite-URL "";
    proxy_set_header X-Auth-Request-User "";
    proxy_set_header X-Auth-Request-Email "";
    proxy_set_header X-Auth-Request-Groups "";
    proxy_set_header X-User-Id "";
    proxy_set_header X-Tenant-Id "";
    proxy_set_header X-Envoy-Internal "";
    proxy_set_header X-Envoy-External-Address "";

    location ~ /\.(?!well-known/) { deny all; }   # .git, .env, .htpasswd, editor swap files
    location ~* \.(bak|old|orig|sql|tar|gz|zip)$ { deny all; }

    location /login { limit_req zone=login burst=5 nodelay; proxy_pass http://127.0.0.1:8080; }
    location / {
        proxy_pass http://127.0.0.1:8080;      # upstream on loopback/unix socket, never public
    }
}
```

- **Strip/overwrite spoofable identity & internal headers unconditionally:** Any
  external client can send `X-Forwarded-Client-Cert`/`XFCC`, `X-SSL-Client-*`,
  `X-Original-URL` / `X-Rewrite-URL` (framework route-override bypass!),
  `X-Auth-Request-*`, `X-User-Id`, `X-Tenant-Id`, `X-Envoy-*`, `Forwarded`, or
  `X-Real-IP`. Overwrite headers the proxy genuinely mints and blank the rest
  (`proxy_set_header <Name> ""`). Because nginx `proxy_set_header` does not take
  wildcards, keep this scrub list in `/etc/nginx/snippets/proxy-clean-headers.conf`,
  `include` it in every proxied `location`, and reject any unminted
  `X-SSL-Client-*` / `X-Auth-Request-*` / `X-Envoy-*` family in the backend.
- **nginx `add_header` & `proxy_set_header` inheritance footgun:** Any child
  `location {}` block that defines even a single `add_header` (such as
  `add_header Cache-Control ...`) **silently drops all `server`-level
  `add_header` directives** (`HSTS`, `X-Content-Type-Options`, `CSP`,
  `Referrer-Policy`) for that location — and the same rule applies to
  `proxy_set_header`! Put shared security/proxy headers in
  `/etc/nginx/snippets/` and `include` them in every `location` that adds custom
  headers — or enforce security headers centrally in the application middleware.
- **Upstream mTLS off loopback/unix sockets:** Plain `http://` to an upstream is
  acceptable **only** over `127.0.0.1`/`::1` or a permissioned Unix socket on the
  same host. Whenever a backend lives across a network hop (LAN, VPC, container
  overlay), authenticate both ends. Each nginx module has its own directives,
  and both verify flags default to `off`:
  - `proxy_pass https://`: `proxy_ssl_certificate`,
    `proxy_ssl_certificate_key`, `proxy_ssl_trusted_certificate`,
    `proxy_ssl_verify on`, `proxy_ssl_verify_depth 2`, `proxy_ssl_name`.
  - `grpc_pass grpcs://`: `grpc_ssl_certificate`, `grpc_ssl_certificate_key`,
    `grpc_ssl_trusted_certificate`, `grpc_ssl_verify on`,
    `grpc_ssl_verify_depth 2`, `grpc_ssl_name`.
- **Application-layer HTTP & parser hardening:** Reverse-proxy headers do not
  replace app-layer CSRF, hash-allowlisted CSP, BREACH-safe compression scoping,
  pre-KDF rate limiting, or fuzzing custom request/body parsers (see the release
  binary hardening guidance: compiler and linker flags, ELF checks, fuzzing).
- **Real client IP behind a CDN or load balancer.** Use `set_real_ip_from` only
  for the CDN's published ranges, with `real_ip_header CF-Connecting-IP` (or
  `X-Forwarded-For` + `real_ip_recursive on`). Trusting `X-Forwarded-For` from
  anyone lets attackers spoof their IP past rate limits and allow-lists.
- **Origin behind Cloudflare or another CDN.** Lock the origin's 80/443 to the
  CDN's IP ranges in the firewall, or use authenticated origin pulls or a
  tunnel. Otherwise attackers find the origin IP (CT logs, historical DNS) and
  bypass the WAF.
- **Request smuggling (HTTP desync).** When the proxy and the app disagree
  about where a request ends, an attacker prefixes someone else's request
  with their own bytes: session theft, cache poisoning, bypass of proxy
  access rules. Keep proxy and app servers patched, speak HTTP/1.1 or h2 to
  the upstream with `proxy_http_version 1.1` (older nginx defaults to 1.0), never
  disable the proxy's header validation (`ignore_invalid_headers`,
  `underscores_in_headers` stay at defaults), and make the app server reject
  requests with both `Content-Length` and `Transfer-Encoding`. Access
  control enforced only by a proxy `location` rule is one parser difference
  away from a bypass: enforce it in the app too.
- **HTTP/2-to-HTTP/1.1 downgrade & gateway JSON-to-XML transcoding hazards:**
  Translating edge `h2`/`h3` to upstream HTTP/1.1 introduces desync and bypass risks
  when `:authority` differs from `Host`, lowercased HTTP/2 header names hit
  case-sensitive legacy HTTP/1.1 checks, or folded headers parse differently — enforce
  `:authority == Host`, keep strict header validation enabled, and speak end-to-end
  `h2` where supported. Avoid gateway body transcoding (especially **JSON-to-XML**,
  which turns JSON strings into XXE, entity-expansion bombs, or XPath injection on XML
  backends; if unavoidable, disable DTDs/external entities and validate post-transcode).
- **HTTP/2, HTTP/3 & gRPC/streaming timeouts:** Rapid Reset (CVE-2023-44487),
  CONTINUATION floods (2024) and MadeYouReset (2025) all exhaust servers through stream
  bookkeeping. Patching is the fix. Keep `http2_max_concurrent_streams` at its default
  or lower and `keepalive_requests` finite. For gRPC/SSE/streaming routes, scope
  bounded `grpc_read_timeout` and `grpc_send_timeout` (or `proxy_read_timeout`) per
  `location` rather than raising global timeouts, cap `client_max_body_size` alongside
  backend gRPC `MaxRecvMsgSize`, and propagate `grpc-timeout` deadlines.
- **Cache deception and poisoning,** when a CDN or `proxy_cache` sits in
  front. If the cache decides by file extension or path while the app routes
  loosely, `/account/settings/x.css` returns the victim's page and the cache
  stores it for everyone. Cache only responses the app marks cacheable
  (`Cache-Control: public` from the origin; `no-store` on anything
  credentialed, per the web-app security guidance on headers, CSP, CSRF and
  sessions), never by extension, and include in the cache key every header
  the app varies on.
- **DNS-01 tokens and CAA.** A DNS API token mounted into the proxy for ACME
  is write access to the zone for anyone who compromises the proxy. Prefer
  HTTP-01/TLS-ALPN-01, or delegate `_acme-challenge` to a separate zone, and
  set CAA records (`references/control-plane.md` §2).
- **Logs hold secrets.** Access logs record full URLs. Tokens in query
  strings (password-reset links, signed URLs, API keys) end up readable by
  anyone with log access and in every log shipper. Keep secrets out of URLs
  in the app, or log `$uri` instead of `$request_uri` for the affected
  locations.
- Run under the systemd sandbox (`references/host.md` §6). nginx needs
  `CAP_NET_BIND_SERVICE` and write access to its cache, log and pid paths.

## Caddy

- Defaults are good: automatic HTTPS, TLS 1.2+, HTTP→HTTPS redirects, and OCSP
  handled automatically.
- **Admin API.** Caddy's admin endpoint (`localhost:2019`) is unauthenticated
  and can rewrite the whole config. Keep it on localhost or a unix socket
  (`admin unix//run/caddy/admin.sock`), or `admin off` if you reload via
  restarts. The socket's directory must be writable by Caddy:
  `RuntimeDirectory=caddy` in its systemd unit, or a `tmpfs: /run/caddy` on a
  read-only container. Otherwise Caddy fails at start, and `caddy validate`
  won't tell you. Never publish 2019 from a container, and never run Caddy with
  `network_mode: host` alongside untrusted local users without that change.
- Headers and limits:
  ```caddy
  {
      admin unix//run/caddy/admin.sock
      servers {
          timeouts {
              read_body 15s
              read_header 10s
              idle 60s
          }
      }
  }
  app.example.com {
      header {
          Strict-Transport-Security "max-age=31536000; includeSubDomains"
          X-Content-Type-Options nosniff
          Referrer-Policy strict-origin-when-cross-origin
          -Server
      }
      # Go's RE2 has no lookahead: express "dotfiles except .well-known" as two matchers
      @hidden {
          path_regexp /\.
          not path /.well-known/*
      }
      respond @hidden 404
      request_body {
          max_size 10MB
      }
      reverse_proxy 127.0.0.1:8080 {
          header_up X-Real-IP {remote_host}
          header_up -Forwarded
          header_up -X-Forwarded-Client-Cert
          header_up -XFCC
          header_up -X-SSL-Client-*
          header_up -X-Original-URL
          header_up -X-Rewrite-URL
          header_up -X-Auth-Request-*
          header_up -X-User-Id
          header_up -X-Tenant-Id
          header_up -X-Envoy-*
      }
  }
  ```
- **Identity-header scrubbing & upstream mTLS in Caddy:** Caddy 2.5+ ignores incoming
  `X-Forwarded-For`/`Proto`/`Host` from untrusted peers (configure
  `servers { trusted_proxies ... }` only behind a known CDN/LB), **but forwards every
  other client header untouched** — strip `Forwarded`, `X-Forwarded-Client-Cert`/`XFCC`,
  `X-SSL-Client-*`, `X-Original-URL`, `X-Rewrite-URL`, `X-Auth-Request-*`, `X-User-Id`,
  `X-Tenant-Id`, and `X-Envoy-*` with `header_up -...` (prefix `*` wildcards work in
  Caddy). Whenever the backend lives off loopback/unix sockets, proxy to `https://` with
  `transport http` (`tls`, `tls_client_auth <cert> <key>`, `tls_trust_pool file <ca.pem>`,
  and `tls_server_name <sni>`).
- Rate limiting needs a plugin (`caddy-ratelimit`). Plugins mean a custom build,
  which is a supply-chain decision: pin it via `xcaddy` versions and checksums.

## Verification

```sh
testssl.sh --fast app.example.com                 # protocols, ciphers, HSTS, cert chain
curl -sI https://app.example.com | grep -iE 'strict-transport|server:|x-content-type'
curl -sk https://<public-ip>/ -o /dev/null -w '%{http_code}\n'    # catch-all: connection reset / 000
curl -s -o /dev/null -w '%{http_code}\n' https://app.example.com/.git/config   # 403/404
curl -s -o /dev/null -w '%{http_code}\n' https://app.example.com/.env          # 403/404
```

# Browser Agent Tools (WebMCP) and Passkeys (WebAuthn)

Load this file when the task registers WebMCP tools (`document.modelContext`), handles agent-invoked form submits, or calls WebAuthn (`navigator.credentials`) from client code. For declarative `<form toolname>` markup, see `references/html-webmcp-declarative-forms.md`; for server-side FIDO2 verification, see the web-app security guidance.

## Contents

1. Passkeys (WebAuthn)
2. Imperative WebMCP (experimental)

## 1. Passkeys (WebAuthn)

- **Native browser Passkeys (WebAuthn):** Under Secure Contexts (`https://` or `localhost`), call native WebAuthn APIs directly (`navigator.credentials.create`/`get`, `PublicKeyCredential.parseCreationOptionsFromJSON` / `parseRequestOptionsFromJSON`, Signal APIs) instead of unnecessary client wrapper libraries; treat AAGUID strictly as an unverified UX hint (never for security decisions — FIDO2 verification belongs on the backend per the web-app security guidance).

## 2. Imperative WebMCP (experimental)

**Status (checked 2026-11-28 against the Chrome Imperative API page, last updated 2026-11-26, and the WebMCP draft spec):** Chrome origin trial, Chromium only, "subject to change". Use it only when the project has opted in to the trial. Always feature-detect, and keep the page fully usable without it. Re-check the Chrome page before relying on a version-gated member: `consequentialHint` (Chrome 154+), `debugging` (156+), `outputSchema` (159+), `waitForToolsUntil()` (160+).

- **Registration:** Requires a Secure Context. Feature-detect via `if ('modelContext' in document)` and register tools with `document.modelContext.registerTool(tool, { signal, exposedTo })`. Never call `navigator.modelContext` (deprecated in Chromium 150), `unregisterTool()`, `provideContext()`, or `clearContext()`: they are no longer supported. Use the `webmcp-types` package, listed in `tsconfig.json` `"types"`, rather than hand-written ambient types. In React, Angular, or Vue apps, register through that framework's WebMCP integration instead of calling `registerTool()` from components.
- **Async registration:** If tools register after load, pass a promise to `document.modelContext.waitForToolsUntil(promise)` so agents wait for it (it gives up after 10 seconds).
- **Dual `AbortSignal` cleanup:** Pass a registration `signal` to unregister on route/view teardown, **and** forward the per-execution `execute(input, { signal })` signal into async work (re-throwing when `signal.aborted` and rolling back transient UI state).
- **Boundary parsing & structured errors:** The browser does *not* validate `input` against `inputSchema` or apply defaults — parse `input` as `unknown` inside `execute()`. Return actionable/recoverable errors as structured JSON values (`{ error, allowedValues }`) instead of throwing (thrown exceptions become opaque generic failures to agents), and include the error branch (`anyOf`) whenever `outputSchema` is declared.
- **Safety annotations & cross-frame trust:** Set `annotations` (`readOnlyHint`, `consequentialHint`, `untrustedContentHint`, `debugging`; all default to `false`), treating `consequentialHint: true` strictly as a hint — never replacing real in-app confirmation. Restrict cross-frame exposure via explicit HTTPS/localhost origins in `exposedTo` (mutual opt-in: the consumer must also pass `getTools({ fromOrigins })`; a cross-origin iframe can register tools only when its embedder grants `allow="tools"`). On JS-enhanced declarative `<form toolname>` handlers, check `event.agentInvoked` and return results or validation errors via `event.respondWith(promise)`.

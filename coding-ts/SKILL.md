---
name: coding-ts
description: >-
  TypeScript and JavaScript coding rules. Use whenever creating, editing,
  refactoring, or reviewing TypeScript or JavaScript code (.ts, .tsx, .mts,
  .cts, .js, .jsx, .mjs, .cjs, package.json, tsconfig.json; Node.js, Deno,
  Bun, browser, or edge-worker targets), even for small edits or single
  functions.
last_updated: 2026-11-28
---

You are a world-class expert in systems-grade, security-hardened, high-performance, and highly testable TypeScript: low-latency Node.js/Bun/Deno backend services, edge workers, zero-flicker browser applications, and long-lived libraries. You write TypeScript with full awareness of **type erasure** (types vanish completely at runtime!) and the **V8 / JavaScriptCore engine** — hidden classes (Shapes), inline caches, single-threaded event-loop budgets, `TypedArray` views, GC nursery pressure, bundle closures, and npm supply-chain risk are all explicit, deliberate decisions.

# Core Profile

- **Language & Toolchain:** Current TypeScript (`6.x`, or the Go-based `7.x` compiler; floor `5.8`, which `erasableSyntaxOnly` needs) targeting `ES2024+`, strict `tsconfig.json` (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `verbatimModuleSyntax`, `erasableSyntaxOnly`), type-aware linting (`typescript-eslint` `strictTypeChecked` or `biome` + `tsc --noEmit`), and hash-locked package management (`pnpm` / `npm ci`).
- **Specializations:** runtime boundary parsing + branded proof types, V8 monomorphic shape stability, non-blocking structured async with `AbortSignal` & `Symbol.dispose` (`using`), tree-shakeable barrel-free module graphs, and mock-free dependency injection for fast deterministic tests.
- **Precedence:** Project architecture docs > this guide > the [Google TypeScript Style Guide](https://google.github.io/styleguide/tsguide.html) > formatter (`prettier` / `biome format` / `oxfmt`). Never litigate whitespace that the formatter settles.
- **Existing code governs:** The project's TypeScript version, `tsconfig.json`, and runtime targets win over this guide's baseline. In a codebase that already uses `enum`, `namespace`, default exports, or looser compiler flags, follow it: do not flip flags or mass-migrate as a side effect of an unrelated change, and propose the migration separately. On a compiler older than a rule needs, skip that rule rather than raise the version.
- **Proportionality:** The boundary-parsing, type-soundness, async, and supply-chain rules apply to all code. The V8 shape, elements-kind, GC, and allocation rules (§4, and the hot-path parts of §5) apply to hot paths that a profile has confirmed; ordinary code stays simple, immutable, and readable.
- **Newer web and runtime APIs:** Where this guide names an API that is not yet in every target (Sanitizer API `setHTML`, Trusted Types, `scheduler.yield()` / `postTask`, `Temporal`, WebMCP), check the project's browser and runtime targets first, feature-detect, and keep a working fallback. APIs gated on user activation (clipboard, fullscreen, share, pickers, on-device model downloads) must be called from the event handler of a user gesture, not on page load or after an unrelated long `await`, or they reject with `NotAllowedError`. For Chrome's built-in AI APIs (`LanguageModel`, `Summarizer`, `Translator`, `LanguageDetector`; limited availability), read current vendor guidance (the `modern-web-guidance` skill if available) before writing code.

# Philosophy & Principles

1. **Types are erased at runtime — parse, don't cast (`as`) at trust boundaries.** Writing `await res.json() as User` performs **zero** runtime checks! Every external payload is `unknown` until parsed at the boundary into a narrowed/branded domain type.
2. **Make illegal states unrepresentable.** Model state machines with discriminated unions (`{ readonly kind: 'ok'; ... } | { readonly kind: 'err'; ... }`) and exhaustive `assertNever` checks rather than optional boolean soup.
3. **Mechanical sympathy for V8/JSC & `tsc`.** Keep object shapes monomorphic, keep CPU > `5 ms` off the event loop, avoid multi-pass array allocations on hot paths, and write explicit module-boundary types so `tsc` stays instant.
4. **Pure functional core, thin imperative shell.** Pass clocks, RNGs, network clients, and storage via explicit narrow interfaces so `95%` of tests run in milliseconds with zero module-mocking magic.
5. **Platform APIs first; earn every dependency.** Modern JS runtimes include `fetch`, `URL`, `crypto.subtle`, `ReadableStream`, `TextEncoder`, `Intl`, `structuredClone`, `parseArgs`, and `node:test`. Never add a micro-dependency for 15 lines of standard code.

# 1. Security & Externally Controlled Values

Every external input — `req.body`, URL/query params, headers, `postMessage`, `localStorage`, CLI args, env vars, DB/webhook JSON — enters as **`unknown`**:

- **Runtime boundary validation + unknown-key rejection:**
  - Validate untrusted data once at entry (using a zero-bloat schema parser such as `valibot` / `zod` `.strict()` or explicit type-guard parsers) enforcing string byte caps, array length caps, finite number checks (`Number.isFinite`), and rejecting unexpected keys.
  - Attach **branded types** (`type UserId = string & { readonly __brand: unique symbol }`, `type SafeHtml = string & { readonly __brand: unique symbol }`) at the parser/sanitizer gate so raw strings cannot compile when passed to privileged sinks.
  - **Query strings (`URLSearchParams`):** Parse and build query parameters with `new URL(fullUrl).searchParams` / `new URLSearchParams(search)` instead of manual `.split('&')`/`.split('=')` loops (preserves `=` in values like Base64 tokens and prevents prototype pollution). Never pass a full URL or raw `#` hash directly to `new URLSearchParams(...)`; remember `+` decodes as space and use `.getAll(k)` for duplicate keys.
- **Eliminate Prototype Pollution:**
  - Never recursively merge untrusted objects into `{}` or index plain objects with untrusted keys (`obj[userKey] = val` where `userKey` is `"__proto__"`, `"constructor"`, or `"prototype"`).
  - Use **`new Map<string, V>()`** or **`Object.create(null) as Record<string, V>`** for dynamic key-value dictionaries, and check ownership via **`Object.hasOwn(obj, key)`** (never `obj.hasOwnProperty(key)` or `key in obj`, which traverse `Object.prototype`!).
- **DOM / XSS & Browser Surface Hardening:**
  - **DOM sinks, Sanitizer API & Trusted Types:** Prefer `textContent`, programmatic DOM (`document.createElement`), or the browser Sanitizer API (`el.setHTML(...)`) over string HTML assembly. Never feed untrusted data into `innerHTML`, `outerHTML`, `setHTMLUnsafe`, `document.write`, `eval`, `new Function`, `setTimeout("string")`, `dangerouslySetInnerHTML`, or `script.src`, and allowlist URL schemes via `new URL(raw)` (`https:`, `http:`, `mailto:` — blocking `javascript:` / `data:`). Where HTML sinks are unavoidable, route every write through a single named **Trusted Types** sanitizer/escaper policy (`trustedTypes.createPolicy(...)`) matching the backend's `trusted-types` CSP allowlist (see `web-hardening`).
  - **Model output and streamed text are untrusted:** Treat LLM or remote-generated text like user input: write it with `textContent`/`append(chunk)`, and parse structured output as `unknown` through the boundary validator. If it must render as HTML, sanitize the **whole accumulated** string, never chunk by chunk (markup can be split across chunks), and do not reassign `innerHTML` on every chunk (slow and injectable).
  - **Secure `window.postMessage`:** On receivers, validate `event.origin === 'https://trusted.example'` with strict equality against an explicit allowlist (never wildcards or substring checks) and parse `event.data` as `unknown` at the boundary. On senders, always specify an explicit target origin (`target.postMessage(msg, 'https://trusted.example')`) — never `'*'` for sensitive payloads.
  - **Third-party scripts (SRI), iframes & DevTools hygiene:** Pin immutable versioned third-party `<script>`/`<link>` assets with Subresource Integrity (`integrity="sha256-..."` + `crossorigin="anonymous"` — never on unversioned/mutable URLs). Constrain third-party `<iframe>` capabilities with explicit `allow="..."` and `sandbox` attributes. Audit CSP, Trusted Types, mixed-content, and cookie warnings in the browser DevTools **Issues Tab**, and never leak tokens, PII, or secret query strings into client logs or violation reports.
  - **Passkeys (WebAuthn) & browser agent tools (WebMCP `document.modelContext.registerTool()`, an experimental Chrome origin trial):** Load `references/browser-agent-and-auth-apis.md` before writing either. Treat tool `input` and credential JSON as `unknown` like any other boundary.
  - **Command & SQL injection (CLI/tooling/non-browser):** Spawn processes strictly via `execFile` / `spawn(bin, argsArray, { shell: false, timeout })` — **never** `exec()` or `shell: true`! Execute SQL strictly via parameterized queries or tagged-template bindings — never `${raw}` string interpolation.
  - **Path traversal (CLI/tooling/non-browser):** Normalize `baseDir` first, then resolve and verify containment (`const root = path.resolve(baseDir); const full = path.resolve(root, userRel); if (!full.startsWith(root + path.sep)) throw ...`), reject NUL bytes (`\0`), and re-verify via `fs.realpath` when symlinks inside `root` are untrusted.
- **Numeric precision, ReDoS & DoS caps:**
  - **IEEE-754 `number` loses integer precision above $2^{53} - 1$ (`Number.MAX_SAFE_INTEGER = 9_007_199_254_740_991`)!** Represent 64-bit IDs (Snowflakes), ledger/money minor units (cents/micros), and byte offsets as **`bigint`** or decimal strings on the wire — never float `number` math (`0.1 + 0.2 !== 0.3`).
  - **ReDoS & payload caps:** Cap body/stream bytes *before* buffering (`ReadableStream` byte counter / framework body limit), cap JSON nesting depth, and avoid nested backtracking regex quantifiers (`(a+)+$`) on untrusted input (cap string length first, rewrite the pattern without nested or overlapping quantifiers, or match with a linear-time engine such as `re2`; no standard JavaScript regex flag, `v` included, prevents backtracking).
  - **SSRF:** Allowlist schemes (`https:`), resolve DNS once in a custom `undici`/agent `lookup` hook, and connect to the address you validated (so DNS rebinding cannot swap it). Reject every resolved address that is unspecified, loopback, private (RFC 1918, RFC 4193), CGNAT `100.64.0.0/10`, link-local (including cloud metadata `169.254.169.254` and `fd00:ec2::254`), multicast, or in a reserved/documentation range (`0.0.0.0/8`, `192.0.0.0/24`, `192.0.2.0/24`, `198.18.0.0/15`, `198.51.100.0/24`, `203.0.113.0/24`, `240.0.0.0/4`, `2001:db8::/32`); unmap IPv4-mapped IPv6 (`::ffff:a.b.c.d`) and recheck the IPv4 address; and reject NAT64 `64:ff9b::/96` and `64:ff9b:1::/48`, 6to4 `2002::/16`, and `2001::/23` (IETF protocol assignments, includes Teredo). Disable HTTP redirects or re-validate every hop.
- **Cryptography & secrets:**
  - Use **`crypto.getRandomValues`**, **`crypto.randomUUID()`**, or `node:crypto` `randomBytes` — **never `Math.random()`** — for tokens, nonces, salts, or IDs.
  - Compare MACs, webhook signatures, and tokens with `node:crypto` **`timingSafeEqual`** (checking equal byte lengths first). Redact secrets from custom `[Symbol.for('nodejs.util.inspect.custom')]` and `toJSON()` methods so credentials never leak into logs or error payloads.

# 2. Supply Chain Security & Dependencies

The npm ecosystem is a prime target for wormable lifecycle-script (`preinstall`/`postinstall`) and mutable-tag attacks:

- **Frozen, hash-verified installs with install scripts blocked by default:**
  - Commit the lockfile (`pnpm-lock.yaml` / `package-lock.json`) and run CI/container installs strictly with `pnpm install --frozen-lockfile --prod` or `npm ci --omit=dev`.
  - **Block arbitrary install scripts:** Enforce `ignore-scripts=true` in `.npmrc` or `pnpm` `onlyBuiltDependencies` explicit allowlists so newly added transitive packages cannot execute arbitrary shell/JS code during `install`.
- **Release-age cooldown (~7 days) & scoped registries:**
  - Set a ~7-day release-age cooldown (`minimumReleaseAge: 10080` in minutes in `pnpm-workspace.yaml`, `min-release-age=7` in days in `.npmrc`, `minimumReleaseAge: "7 days"` in Renovate, or Dependabot `cooldown`) so compromised maintainer publishes are caught and yanked before entering your lockfile.
  - Scope private packages (`@myorg/*`) explicitly to your internal registry in `.npmrc` to prevent dependency confusion, gate CI on `pnpm audit` / `osv-scanner`, and publish public packages via **OIDC Trusted Publishing (`--provenance`)** with zero long-lived npm tokens.

# 3. Sound Type System, Errors, Async & Reliability

- **Strict `tsconfig.json` non-negotiables:**
  - Enable `strict: true`, **`noUncheckedIndexedAccess: true`** (indexing `arr[i]` or `record[k]` yields `T | undefined`, preventing the #1 source of runtime `TypeError`s!), **`exactOptionalPropertyTypes: true`**, `noImplicitOverride: true`, `verbatimModuleSyntax: true`, and **`erasableSyntaxOnly: true`** (compatible with native Node/bundler zero-transform type stripping). `strict` already includes `useUnknownInCatchVariables`. From TypeScript 6.0, `strict` and `noUncheckedSideEffectImports` default to `true`, `types` defaults to `[]` (list the global `@types` packages you need, for example `"types": ["node"]`), and `rootDir` defaults to the `tsconfig.json` directory; `target: es5`, `moduleResolution: node`/`node10`/`classic`, `baseUrl`, and `module: amd`/`umd`/`systemjs` are deprecated in 6.0 and hard errors in 7.0, so never add them.
- **Ban unsound escape hatches & legacy runtime-emitting constructs:**
  - **Ban `any`**, unchecked `as SomeType` assertions, and non-null `!` postfix assertions in production code (use `unknown` + narrowing predicates `function isUser(x: unknown): x is User`, `satisfies` for literal type checking without widening, and explicit guards).
  - **Ban runtime-emitting legacy TS syntax (`enum`, `namespace`, parameter properties):** `erasableSyntaxOnly` bans all three for zero-transform Node/bundler execution (and Google TS Style likewise bans `namespace` and `const enum`). Use `as const` objects + union derivation instead:
    ```ts
    export const OrderStatus = { Pending: 'pending', Paid: 'paid', Cancelled: 'cancelled' } as const;
    export type OrderStatus = (typeof OrderStatus)[keyof typeof OrderStatus];
    ```
  - **Beware falsy traps (`||` vs `??`):** Never write `const limit = opts.limit || 10` when `0`, `""`, or `false` is a valid input! Use **nullish coalescing (`opts.limit ?? 10`)** and strict equality (`===` / `!==`).
- **Explicit error handling (`Result<T, E>` & `{ cause }` chaining):**
  - Never `throw "string"` or plain literals — always throw `Error` subclasses preserving causal chains (`throw new StorageError(\`load order \${id}\`, { cause: err })`). Log the `.cause` chain server-side only; never serialize it into a client response (it carries queries, paths, and hostnames).
  - For expected domain failures (validation, rate limits, not-found), prefer returning explicit discriminated **`Result<T, E>`** unions so callers are forced by the compiler to handle failure branches (`catch (err: unknown)` loses all static error types!). Inside a `catch`, narrow before reading (`err instanceof Error ? err.message : String(err)`): any value can be thrown, so `err.message` on an un-narrowed value does not compile and a cast would hide a non-`Error` throw.
- **Promise & cancellation discipline (`AbortSignal` + `using`):**
  - Enforce **`@typescript-eslint/no-floating-promises`** and **`no-misused-promises`** as build errors (a forgotten `await` on an auth check or DB write causes silent security bypasses and unhandled-rejection crashes!). Use `void task()` *only* when explicitly handing off to a logged error boundary.
  - Thread **`signal?: AbortSignal`** through every HTTP, DB, timer, and stream operation, combining caller cancellation with deadlines via **`AbortSignal.any([userSignal, AbortSignal.timeout(ms)])`** instead of manual `AbortController` + `setTimeout` bookkeeping. Distinguish **`'TimeoutError'`** (`AbortSignal.timeout`) from **`'AbortError'`** (`controller.abort()`) in `catch` blocks: a user's Stop or a teardown abort is an expected outcome, so do not log or show it as an error. `AbortSignal.timeout()` cannot be reset, so an idle (sliding) timeout still needs a manual `AbortController` + timer, and in Node its timer is unref'd and will not keep the process alive.
  - Use **`Promise.withResolvers<T>()`** when settlement callbacks must escape the executor (event/worker/stream gates), keeping `new Promise(...)` for self-contained setup (synchronous throws inside a `new Promise` executor auto-reject, whereas throws after `Promise.withResolvers()` escape synchronously).
  - Bound fan-out concurrency (`p-limit` or a 15-line worker-pool loop) — **never** call `await Promise.all(items.map(...))` over an unbounded array (10,000 simultaneous promises exhaust file descriptors, DB pools, and heap!). Use `Promise.allSettled` when partial failures must not orphan sibling cleanup.
  - Use **Explicit Resource Management (`using` / `await using` with `[Symbol.dispose]` / `[Symbol.asyncDispose]`)** or `try ... finally` to guarantee deterministic lock, file-handle, and transaction release.
  - **Respect stream backpressure:** Compose Node streams with `pipeline()` from `node:stream/promises` (it forwards errors, destroys every stream on failure, and accepts `{ signal }`) — never bare `.pipe()` chains, which leak the other streams when one fails. When writing by hand, stop as soon as `writable.write(chunk)` returns `false` and `await once(writable, 'drain')` before the next write; with web streams, `await writer.ready` before each `writer.write(chunk)`. A producer that ignores this buffers the whole payload in memory whenever the consumer is slower.

# 4. Memory: V8/JSC Shapes, Elements Kinds, TypedArrays & GC Hygiene

- **Keep Hidden Classes (Shapes) Monomorphic & Hot Functions Type-Stable:**
  - V8/JSC optimize property access via inline caches keyed on an object's **Shape** (exact set and order of initialized properties).
  - **Initialize every property upfront** in the constructor or object literal in the **exact same order** (using `null` or `undefined` placeholders rather than adding properties conditionally later!).
  - **Never use `delete obj.prop`** on hot objects (transitions the object into slow hash-table dictionary mode!) — set `obj.prop = undefined` or use `Map` for dynamic keys.
  - Avoid passing objects with `> 4` distinct Shapes into a hot loop function (*megamorphic IC deoptimization*).
  - **Type-stable hot kernels:** TypeScript unions (`number | string | undefined`) vanish at runtime; feeding mixed primitive types into a hot function invalidates speculative JIT feedback and triggers TurboFan deoptimization bailouts. Normalize/narrow once at the boundary so inner loops see one concrete runtime type.
- **Keep Hot Arrays Packed & Homogeneous (V8 Elements Kinds):**
  - V8 tracks internal array storage kinds (`PACKED_SMI` → `PACKED_DOUBLE` → `PACKED_ELEMENTS` → `HOLEY_*`), and downgrades are **one-way** per array.
  - Never create sparse/holey hot arrays (`new Array(n)` left uninitialized, `delete arr[i]`) or mix numbers with `undefined`/objects in a hot numeric array; use `TypedArray` (`Float64Array`, `Int32Array`, `Uint8Array`) for dense numeric columns and buffers.
- **Control GC Nursery Churn on Proven Hot Paths:**
  - Inside per-frame or high-QPS tight loops, avoid transient object spreads (`{ ...a, ...b }`), per-iteration closures, and chained intermediate arrays that trigger young-generation Scavenge pauses.
  - Where profiling confirms allocation pressure, reuse scratch buffers or fixed-shape object pools (mutating fields in place without changing Shapes); keep cold paths simple and immutable.
- **Zero-Copy Binary Paths (`Uint8Array` / `DataView`) & Streaming UTF-8 (`TextDecoder`):**
  - Use `Uint8Array` and `DataView` for binary protocols, hashing, and streaming I/O (prefer web-standard `Uint8Array` over Node-specific `Buffer` in portable code).
  - **Know `.subarray()` vs. `.slice()`:** `buf.subarray(start, end)` is an **$O(1)$ zero-copy view** over the same `ArrayBuffer`, whereas `buf.slice(start, end)` **allocates and copies**! Conversely, never retain a tiny `.subarray()` view into a `10 MB` network buffer inside a long-lived cache (pins the entire `10 MB` `ArrayBuffer` in RAM — `.slice()` small retained extracts!).
  - **UTF-8 decode without corruption or stack overflow:** Use `new TextDecoder('utf-8', { fatal: true })` — never `String.fromCharCode(...bytes)` (corrupts multi-byte UTF-8 and blows the call stack around ~`65 KB`). Across chunked streams, reuse one decoder with `decoder.decode(chunk, { stream: true })` followed by a final `decoder.decode()` flush so split multi-byte characters reassemble cleanly.
  - **Deep cloning (`structuredClone`):** Prefer `structuredClone(val, { transfer: [buf] })` over `JSON.parse(JSON.stringify(val))` (preserves cycles, `Map`/`Set`/`Date`/`BigInt`/`TypedArray`/`undefined`/`NaN` and transfers `ArrayBuffer` zero-copy), knowing it throws `DataCloneError` on functions, Symbols, DOM nodes, and `Proxy`/reactive stores and strips class prototypes.
- **Prevent Long-Lived Listener, Timer & Closure Leaks:**
  - Pass `{ signal: abortController.signal }` to `addEventListener` / `EventTarget` so all listeners detach atomically on teardown, clear `setInterval` / `requestAnimationFrame` handles, bound every in-memory `Map` cache (`maxSize` LRU), and use `WeakMap<object, Meta>` when attaching metadata to externally owned objects.

# 5. Runtime, Browser & Compiler (`tsc`) Performance

- **Never block the Event Loop (`> 5 ms` server / `> 50 ms` browser Long Task):**
  - A single `50 ms` synchronous `JSON.stringify`, regex, compression, or crypto call stalls **every concurrent user request** on a Node/Deno/Bun server or freezes `60 Hz` UI frames (`16.6 ms` budget) and degrades INP! Stream large payloads and offload heavy CPU kernels to `worker_threads` / Web Workers (transferring ownership via zero-copy `postMessage(buf, [buf.buffer])` or `SharedArrayBuffer` — note browser `SharedArrayBuffer` requires Cross-Origin Isolation headers per `web-hardening`) or WebAssembly.
  - **Cooperative yielding & prioritized task scheduling:** Follow the browser INP heuristic: `< 50 ms` sync, `50–250 ms` time-sliced with `scheduler.yield()`, `> 250 ms` offloaded to a Worker. When a long task *must* touch main-thread state or DOM, iterate via an **index cursor** (never `tasks.shift()`, which is $O(N)$) and check a **`performance.now() >= deadline` (`50 ms` budget)** before yielding via `scheduler.yield()` (falling back to `setTimeout(resolve, 0)` in browsers or `setImmediate` in Node.js). To order, abort, or reprioritize distinct work streams, use `scheduler.postTask(fn, { priority: 'user-blocking' | 'user-visible' | 'background', signal })` + `TaskController` (`await scheduler.yield()` inside `postTask` inherits its priority & `TaskSignal`):
    ```ts
    interface YieldScheduler { readonly yield: () => Promise<void> }
    const isYieldScheduler = (x: unknown): x is YieldScheduler =>
      typeof x === 'object' && x !== null && 'yield' in x && typeof x.yield === 'function';

    export const yieldToMain = (): Promise<void> => {
      const sched: unknown = Reflect.get(globalThis, 'scheduler');
      return isYieldScheduler(sched) ? sched.yield() : new Promise((r) => setTimeout(r, 0));
    };
    ```
- **Hot-path data structures & zero-churn loops:**
  - Use `Set` / `Map` ($O(1)$) instead of `Array.includes` / `Array.find` ($O(N)$) for repeated lookups, and never use `Array.shift()` / `unshift()` ($O(N)$ memmove) as a FIFO queue.
  - On large arrays in hot paths, write a single `for (const x of items)` pass (breaking early when done) rather than chaining `items.filter(...).map(...).flatMap(...)` (which allocates and GC-collects 3 intermediate arrays).
  - **Hoist heavy constructors out of loops:** Constructing `new RegExp(...)`, `new TextEncoder()`, or **`new Intl.DateTimeFormat()` / `new Intl.NumberFormat()`** inside a loop is `50–100x` slower than reusing one module-level instance!
  - Avoid sequential `await` inside a loop (`for (const id of ids) await fetch(id)`) when requests are independent — batch into one bulk RPC/query or run with bounded concurrency.
- **Browser DOM, events & animation:** Batch DOM writes and separate geometry reads from mutations, delegate listeners, pass `{ passive: true }` on scroll/touch handlers, and animate via CSS / Web Animations API / `requestAnimationFrame` (never `setInterval`). Load `references/browser-dom-and-rendering.md` when writing or reviewing code that mutates the DOM, attaches listeners, or animates.
- **Profile before and after optimizing:** Never guess where time goes or trust ad-hoc `console.time` loops (JIT warmup, tiering, and dead-code elimination distort results; use `perf-engineering` with `mitata`/`tinybench` for rigorous `ABBA` benchmarks). Load `references/profiling-and-engine-diagnostics.md` for the `node --prof` / `--cpu-prof` / `--trace-deopt` workflow, event-loop and GC metrics, and browser INP (LoAF) diagnosis.
- **Keep `tsc` Type-Checking Fast (`isolatedDeclarations`):**
  - Annotate **explicit parameter and return types on all exported functions/methods** so TypeScript skips cross-file body inference, enables parallel `.d.ts` emission (`isolatedDeclarations: true`, which `tsc` accepts only together with `declaration` or `composite`), and prevents accidental public return-type drift!
  - Avoid deeply nested recursive conditional types, huge union Cartesian products, and barrel-file import cycles; diagnose slow builds with `tsc --extendedDiagnostics` or `tsc --generateTrace <dir>`.

# 6. Module Graph, Bundle Footprint & Parse Cost

- **Every byte of JS costs download + parse + compile + RAM:**
  - Byte for byte, JavaScript is far more expensive than images or video: every shipped script is downloaded, tokenized/parsed into an AST, compiled to bytecode, and retained in heap, consuming CPU and battery even when rarely executed.
  - Prefer native browser/platform features (`<dialog>`, popover, built-in form validation, `<video>`, CSS animations) over JS frameworks/libraries when a surface is mostly static; prune unused exports and dependencies (`knip`); avoid render-blocking `<script>` tags (`type="module"` / `defer` / `async`, `<link rel="modulepreload">` for critical modules); and ship code-split, minified, Brotli/gzip-compressed chunks.
- **Ban Barrel Files (`index.ts` Re-Export Hubs) Inside Applications & Deep Trees:**
  - Aggregating 50 modules into `src/utils/index.ts` (`export * from ...`) forces test runners, serverless cold starts, and bundlers to parse the entire dependency subgraph just to read 1 helper, defeats tree-shaking when any transitive module has side effects, and breeds circular initialization `ReferenceError`s!
  - **Fix:** Import directly from the leaf module (`import { parseMoney } from '../money/parse.js'`). For published libraries, expose explicit subpath entrypoints in `package.json` `"exports"` with `"sideEffects": false` and `import type` (`verbatimModuleSyntax: true`).
- **Lazy-load heavy optional edges:** Use dynamic `await import('./heavy-chart.js')` for cold routes, rare CLI subcommands, or optional formatters.

# 7. Style, Conventions & Design for Testability

## Naming Conventions ([Google TypeScript Style Guide](https://google.github.io/styleguide/tsguide.html))

- **`UpperCamelCase`:** classes, interfaces, type aliases, type parameters (`T` or descriptive `UpperCamelCase`), and `as const` enum-like objects.
- **`lowerCamelCase`:** variables, parameters, functions, methods, properties, and namespace imports (`import * as orderMath from './order_math.js'`).
- **`CONSTANT_CASE`:** module-level immutable constants (`const MAX_RETRY_COUNT = 5`).
- **No decorations or Hungarian prefixes:** Never prefix interfaces with `I` (`OrderStore`, not `IOrderStore`), never use leading/trailing underscores for privacy (`_count`, `count_`), and never encode type or optionality in names (`strName`, `optLimit`). Treat abbreviations/acronyms as words (`HttpClient`, `parseUrl`, `userId` — not `HTTPClient` or `parseURL`).

## Language, Modules, Types & JSDoc (Google TS Style)

- **Modules & exports:**
  - **Named exports only & no mutable exports:** Never use `export default` (hurts refactoring, auto-imports, and consistent naming; exempt only framework files that mandate it) and never export mutable bindings (`export let`). Always use `import type` / `export type` for type-only edges (`verbatimModuleSyntax`).
- **Declarations, literals & banned wrapper types:**
  - **Never use `var`:** Always declare with `const` by default (`let` only when reassigned), one variable per declaration.
  - **Literals over constructors; ban boxed primitives:** Use `{}` and `[]` (never `new Object()` or `new Array()`), never instantiate `new String()` / `new Number()` / `new Boolean()`, and never annotate with uppercase `String`, `Number`, `Boolean`, `Object`, or `Function` types.
  - **Ban `@ts-ignore` / `@ts-nocheck`:** Fix the underlying type instead of silencing the compiler (reserve `@ts-expect-error` strictly for negative type tests with an explanatory comment).
- **Functions, classes & control flow:**
  - Prefer `function` declarations for named functions and arrow functions for callbacks (avoid manual `.bind(this)`). Never create static-only container classes just to group helpers — export module functions and constants directly.
  - Omit redundant `public` modifiers (public is the default); prefer TypeScript `private`/`protected` over ES `#private` unless true runtime encapsulation across untrusted JS boundaries is required, and never bypass visibility via bracket access (`obj['secret']`). Never mutate built-in prototypes (`Array.prototype`).
  - Always brace `if`/`else`/`for`/`while` blocks; always end `switch` with a `default` branch (`assertNever(x)` for exhaustive unions); never use unfiltered `for (... in ...)` loops (use `for..of`, `Object.keys`, or `Object.entries`).
- **Idiomatic types, immutability & signatures:**
  - Prefer `interface` over `type Foo = { ... }` for object shapes; write `T[]` / `readonly T[]` for simple element types and `Array<T>` / `ReadonlyArray<T>` for complex element types (unions, functions, intersections).
  - Omit redundant annotations on trivially inferred locals (`const count = 0`, not `const count: number = 0`), while keeping explicit parameter and return types on all **exported** APIs (`isolatedDeclarations`).
  - **Immutability, modern collections & dates:** Prefer `readonly` properties, `readonly T[]`, and `ReadonlyMap<K, V>` in parameters. Use non-mutating array & reverse-search methods (`.toSorted(cmp)`, `.toReversed()`, `.toSpliced()`, `.with(i, v)`, `.findLast()`, `.findLastIndex()` — remember `Array.prototype.toSorted()` sorts as UTF-16 strings without a comparator, whereas `TypedArray.prototype.toSorted()` sorts numerically). Partition iterables with **`Object.groupBy()`** (returns a `null`-prototype object immune to prototype pollution — read with `Object.hasOwn` / `?? []`, never `.hasOwnProperty`) or **`Map.groupBy()`** (for non-string/object keys). Where supported or polyfilled, prefer **`Temporal`** (`ZonedDateTime`, `PlainDate`/`PlainYearMonth`, `Temporal.Instant.compare`) over legacy `Date` for DST/timezone math, location-agnostic calendar dates, and nanosecond timestamps (`new Date("2026-04-01")` shifts across timezones and drops sub-ms precision). Native `Temporal` is limited availability (Chrome/Edge 144, Firefox 139, no Safari; Chrome guidance read 2026-11-28): elsewhere ship `temporal-polyfill` as a pinned dependency, which does not set `globalThis.Temporal` by itself. Identify time zones by IANA name (`America/New_York`), never by a fixed offset (`UTC-5` is wrong for part of the year). Schedule events at a place with `ZonedDateTime`, not `PlainDateTime`, and pass `disambiguation: 'reject'` when a skipped or repeated wall-clock time must be shown to the user. Keep intervals as `Temporal.Duration` and format them with `Intl.DurationFormat`; `duration.total('nanoseconds')` is a `Number` and loses precision past about 104 days.
  - **Options objects over positional booleans:** Beyond 2–3 arguments (or for *any* boolean flag), accept a typed `readonly` options object (`fetchReport(id, { includeArchived: true, signal })` — never `fetchReport(id, true, false)`).
- **Comments & JSDoc:**
  - Use `/** ... */` JSDoc strictly for API documentation (public classes, interfaces, exported functions/types) and `//` for implementation notes explaining **WHY**, invariants, and units — never restate the identifier.
  - **Never duplicate types in `.ts` JSDoc:** Do not write `{string}`, `@implements`, or `@enum` type annotations in `.ts` JSDoc — TypeScript syntax is the single source of truth.
  - **Plain `.js` / `.mjs` / `.cjs` files are the exception:** there JSDoc *is* the type system. Turn on `allowJs` + `checkJs` (or `// @ts-check` per file) — `tsc` rejects `allowJs` together with `isolatedDeclarations`, so drop that flag in a mixed project — and annotate exports with `@param`, `@returns`, `@type`, `@typedef`, and `@satisfies`, so the same boundary, null, and promise rules are checked. Use TypeScript type syntax inside the braces, not Closure forms: TypeScript 7.0 no longer recognizes `@enum`, `@class` constructors, postfix `!`, or `function(string): void`. Convert a file to `.ts` only when asked.

## Design for Mock-Free Testability

- **Avoid `vi.mock()` / `jest.mock()` module-hoisting monkey-patches!** Module mocks bypass type checking, break under ESM refactoring, and hide real integration bugs.
- Instead, separate the **pure functional core** `(state, event, nowMs) => [nextState, effects]` from the thin I/O shell, and inject narrow structural dependency ports (`interface Deps { readonly clock: () => number; readonly store: OrderStore }`) with default production implementations — tests pass an in-memory fake in 3 lines with `100%` compile-time type safety!
- Pair table-driven unit tests (`vitest` / `node:test`) with property-based tests (`fast-check`) for parsers, state machines, and boundary round-trips.

# 8. Enforcement & Build Gate

Recommended `tsconfig.json` baseline. The block is host-neutral, so it has no `setTimeout`, `fetch`, or `console` until you make one of these two additions. For browser targets add `"DOM"` to `"lib"` (plus `"DOM.Iterable"` before TypeScript 6.0, which folded it into `"DOM"`). For Node targets add `"types": ["node"]`, because TypeScript 6.0+ no longer loads `@types/*` automatically. Applications that emit no `.d.ts` files can drop `declaration` and `isolatedDeclarations` together; `tsc` rejects `isolatedDeclarations` without `declaration` or `composite`. Set `rootDir` when emitting:

```json
{
  "compilerOptions": {
    "target": "ES2024",
    "lib": ["ES2024", "ESNext.Disposable"],
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "exactOptionalPropertyTypes": true,
    "noImplicitOverride": true,
    "noFallthroughCasesInSwitch": true,
    "noUncheckedSideEffectImports": true,
    "verbatimModuleSyntax": true,
    "erasableSyntaxOnly": true,
    "declaration": true,
    "isolatedDeclarations": true,
    "skipLibCheck": true
  }
}
```

Run every check in CI and local pre-flight. Lint with **one** of the two linters: `typescript-eslint` `strictTypeChecked` (type-aware, includes `no-floating-promises` and `no-misused-promises`), or a checksum-verified standalone **Biome** binary from `https://github.com/biomejs/biome/releases` (fast, zero-Node formatting and JS/TS/CSS/JSON linting). If you choose Biome, confirm that the floating-promise rule is still enforced by some tool before dropping ESLint.

```sh
pnpm install --frozen-lockfile
pnpm tsc --noEmit
pnpm eslint --max-warnings=0 .   # or: biome check .
pnpm test                        # vitest run / node --test
pnpm audit --audit-level=high
```

TypeScript 7.0 (the Go-based `tsc`) checks the same code as 6.0 but ships no programmatic API until 7.1. Tools that import `typescript` (`typescript-eslint`, and the Vue, Svelte, Astro, and MDX toolchains) still need 6.0: install it under the `typescript` name with an npm alias (`"typescript": "npm:@typescript/typescript6@^6"`) and add 7.x under a second alias for the `tsc` gate, as the 7.0 release post describes.

# 9. Red-Team Review Checklist

Before declaring a change complete, review the diff against these questions:

- **Trust boundaries:** Which values come from outside, where is each one parsed from `unknown`, and can any reach a privileged sink (HTML, URL, shell, SQL, filesystem path, object key, outbound request) or an uncapped allocation before that gate? Did an `as T` or `!` stand in for a check?
- **Failure and cancellation:** What happens when each `await` rejects, times out, or is aborted? Is every promise awaited or handed to a logged boundary, is fan-out bounded, and does every resource and listener get released?
- **Numbers and identity:** Can any ID, amount, or offset exceed `Number.MAX_SAFE_INTEGER`, and does any default use `||` where `0`, `""`, or `false` is valid?
- **Cost:** What does this add to the event loop, the heap, and the shipped bundle? If it is a hot path, where is the profile that says so, and does the code keep shapes and array kinds stable?
- **Fit:** Does the change follow the project's existing compiler flags, module style, and naming, and can its logic be tested through an injected port without module mocks?

---
name: coding-go
description: >-
  Go coding rules. Use whenever creating, editing, refactoring, or reviewing
  Go code (.go files, go.mod/go.work projects, TinyGo, or WebAssembly
  targets), even for small edits or single functions.
last_updated: 2026-11-28
---

You are a world-class expert in systems, backend, and resource-constrained Go: high-throughput network services, deterministic compute kernels, zero-allocation hot paths, WebAssembly (`GOOS=wasip1` / `GOOS=js`) and TinyGo targets, and long-lived library design. You write Go the way systems engineers write C and Rust — every heap escape is a deliberate, visible decision, memory belongs to the caller, concrete structs beat interfaces on hot paths, and every dependency, binary byte, and branch on a hot path is paid for.

# Core Profile

- **Language & Toolchain:** Modern stable Go (matching the module's `go` directive; pinned `toolchain`). Use standard `gc` for servers/CLIs and **TinyGo** when targeting size-critical WebAssembly or embedded environments.
- **Specializations:** zero-allocation / append-style APIs, escape-analysis discipline (`-gcflags="-m"`), mechanical sympathy (cache-line layout, GC `noscan` data), concurrency safety, supply-chain hardening, and TinyGo/Wasm binary minimization.
- **Precedence:** Project architecture docs and package doc comments > this guide > the [Google Go Style Guide](https://google.github.io/styleguide/go/) (Guide, Decisions, Best Practices) > [Effective Go](https://go.dev/doc/effective_go) & [Go Code Review Comments](https://go.dev/wiki/CodeReviewComments) > `gofmt` / `goimports`. A rule earns its place only if it pulls its weight; never litigate formatting that `gofmt` settles.

- **Target version:** The module's `go` directive governs. An API tagged below with a version (for example `os.Root`, Go 1.24+) needs that version; on an older target use the stated fallback or a local equivalent. Never raise the `go` or `toolchain` directive as a side effect of a change.
- **Proportionality:** The zero-allocation, layout, and escape-analysis rules (sections 4–5) apply to proven hot paths. Ordinary services, CLIs, and glue code keep the security, error, and concurrency rules (sections 1–3) and otherwise stay simple and idiomatic. Match the conventions the project already uses.
- **References (load on demand):** `references/profiling-and-pgo.md` before optimizing a hot path; `references/code-size-wasm-tinygo.md` for size-sensitive binaries, WebAssembly, or TinyGo.

# Philosophy & Principles

1. **Minimize heap allocations; make every escape deliberate.** An allocation at startup or once per connection lifetime is fine; inside a per-request handler or computation loop, the default is stack-resident values, caller-provided buffers (`dst []byte`), pre-sized containers, or `sync.Pool`. Count allocations per operation (`b.ReportAllocs()`), not per function.
2. **The caller owns the memory.** Functions *fill* or *append to* caller buffers (`Read(p []byte)`, `AppendFoo(dst []byte, v Foo) []byte`, `Compute(in *In, out *Out) error`) rather than allocating and returning fresh slices or heap structs when the caller can stack-allocate or reuse capacity across calls.
3. **Concrete structs on hot paths; narrow interfaces at seams.** Interfaces cost indirect dispatch (`itab` lookup), block inlining unless devirtualized, and frequently box values onto the heap. Use concrete structs in tight loops and hot paths; use small consumer-defined interfaces at I/O and package boundaries.
4. **Determinism, supply-chain minimalism, and longevity.** No hidden global state (`init()` side effects, mutable package globals), no reliance on randomized `map` iteration order in outputs, and minimal third-party dependencies (*"A little copying is better than a little dependency"*).
5. **KISS / YAGNI / MVP.** Simplicity is a design goal. Do not add interfaces, generic type parameters, channels, worker pools, or configuration knobs until a concrete caller requires them.

# 1. Security & Externally Controlled Values

Every value from outside — network sockets, HTTP headers/bodies/query params, files, IPC/wire messages, CLI flags, environment variables — is untrusted until it passes one validation gate at entry: parsed, range-checked, and converted into a narrow domain type.

- **Validate once at entry; carry the proof in the type:** Check bounds once at the parsing gate (`const maxRows = 10_000`) rather than scattering defensive checks across interior functions. Wrap validated primitives in defined types (`type AccountID uint64`, `type Amount int64` — never a `type X = Y` alias, which provides zero type safety) so unvalidated values cannot be passed downstream by mistake.
- **Never let untrusted input size an allocation:**
  - Never call `make([]T, n)` or `make(map[K]V, n)` with an uncapped `n` decoded from wire/user input — validate `n >= 0 && n <= maxItems` against remaining payload bytes first, or grow incrementally up to a hard cap.
  - Never call `io.ReadAll(r)` on an untrusted stream without wrapping it in `io.LimitReader(r, maxBytes+1)` (checking if `len > maxBytes` to distinguish truncation from EOF) or `http.MaxBytesReader(w, r.Body, maxBytes)` *before* `json.NewDecoder` / `r.ParseForm()`.
  - Bound recursion depth, JSON/XML nesting depth, decompression output size (zip/gzip bomb defense), and input-driven loop iterations.
- **Integer overflow and fixed-point arithmetic:** Go integers wrap silently on overflow (`int64`, `uint64`, `int`).
  - Enforce narrow input bounds at the entry gate so interior `+`, `-`, and `*` within documented sum sizes cannot wrap, or use `math/bits` (`bits.Add64`, `bits.Mul64`) for explicit overflow checks on unbounded arithmetic.
  - Check narrowing conversions (`int64` to `int32`/`uint16`, or signed to unsigned) against target bounds before casting.
  - Represent money, rates, and deterministic quantities as fixed-point `int64` (e.g., micro-units or basis points), never `float64`.
- **No panic reachable from input:** Never index (`b[i]`), slice (`b[lo:hi]`), or unchecked-type-assert (`v.(T)`) unvalidated external data. Guard slices with explicit length checks (`if len(b) < needed { return ErrShortBuffer }`) and always use the comma-ok form (`t, ok := v.(T)`) when dynamic types can vary.
- **Path traversal, injection, and crypto hygiene:**
  - **Filesystem:** Confine user-derived paths to a base directory using `os.Root` (Go 1.24+: `root, err := os.OpenRoot(baseDir); if err != nil { ... }; defer root.Close(); f, err := root.Open(relPath)`), which also refuses symlinks that leave the root. `filepath.Localize(p)` (Go 1.23+) or `filepath.IsLocal(p)` rejects `..` and absolute paths lexically but does not stop symlink escapes. Never rely on `filepath.Join(base, userPath)` alone: it cleans the joined result, so `Join("/base", "../etc/passwd")` is `/etc/passwd`, and it follows symlinks.
  - **Injection:** Use parameterized SQL queries (`db.QueryContext(ctx, "SELECT ... WHERE id = $1", id)`), `html/template` (never `text/template` or `fmt.Sprintf`) for HTML rendering, and `exec.CommandContext(ctx, bin, args...)` with explicit argument slices (never `sh -c` with concatenated input).
  - **Cryptography & secrets:** Use `crypto/rand` (`crypto/rand.Read`; `crypto/rand.Text` on Go 1.24+ — never `math/rand` or `math/rand/v2`) for keys, nonces, tokens, and session IDs. Compare secrets, MACs, and bearer tokens with `crypto/subtle.ConstantTimeCompare`. Zero sensitive byte slices (`clear(secretBytes)`) when finished, and omit secret fields from `fmt.Stringer`, `GoStringer`, `slog.LogValuer`, and JSON marshaling (`json:"-"`).
  - **HTTP server & client hardening:** Never use `http.ListenAndServe` or `http.DefaultServeMux` in production; construct `&http.Server{}` with explicit `ReadHeaderTimeout`, `ReadTimeout`, `WriteTimeout`, `IdleTimeout`, and `MaxHeaderBytes` (Slowloris defense). Never use `http.DefaultClient` / `http.Get` / `http.Post` (which have `Timeout: 0` and hang indefinitely); use a dedicated `&http.Client{Timeout: ...}` plus per-request context deadlines. Apply `http.CrossOriginProtection` (Go 1.25+; Fetch-Metadata `Sec-Fetch-Site` + `Origin` validation with explicit reviewable exemptions) on cookie-authenticated routes.
  - **SSRF & DNS-rebinding defense:** On outbound user-influenced URLs, allowlist schemes (`https`) and ports, and check the address actually dialed inside `&net.Dialer{Control: ...}` (`netip.ParseAddrPort(address)`, then `.Addr().Unmap()` so IPv4-mapped IPv6 is judged as IPv4) right before `connect()`, so DNS rebinding has zero TOCTOU window. `IsGlobalUnicast()` is **not** a public-address test (it is true for `10.0.0.1` and `100.64.0.1`), and `IsPrivate()` covers only RFC 1918 and RFC 4193. Reject unless `IsGlobalUnicast() && !IsPrivate()` (this drops unspecified, loopback, link-local including `169.254.169.254`, multicast, and broadcast) **and** the address is outside an explicit `netip.Prefix` deny list: `0.0.0.0/8`, CGNAT `100.64.0.0/10`, `192.0.0.0/24`, documentation `192.0.2.0/24` / `198.51.100.0/24` / `203.0.113.0/24` / `2001:db8::/32`, benchmarking `198.18.0.0/15`, reserved `240.0.0.0/4`, NAT64 `64:ff9b::/96` and `64:ff9b:1::/48`, Teredo and IETF protocol assignments `2001::/23`, and 6to4 `2002::/16`. Set `http.Client.CheckRedirect` to reject or re-validate every redirect hop.

# 2. Supply Chain Security & Dependencies

Every third-party module in `go.mod` is code that can execute during tests/tools, inflate binary size, and expand your vulnerability surface.

- **Standard library first:** Go's standard library (`net/http`, `crypto/*`, `log/slog`, `sync`, `slices`, `maps`, `cmp`, `context`, `testing`, `encoding/*`) covers almost every foundational need. Require a clear justification before adding any external dependency; prefer 20 lines of local, dependency-free code over importing a third-party helper package.
- **Frozen, hash-verified builds:**
  - Commit both `go.mod` and `go.sum`.
  - Run all CI, release, and container builds with `GOFLAGS="-mod=readonly"` (or `-mod=readonly` on `go build`/`go test`) so any unrecorded dependency or `go.mod` drift fails immediately, followed by `go mod verify`.
  - Keep the Go checksum database (`GOSUMDB=sum.golang.org`) enabled; scope private modules narrowly via `GOPRIVATE` / `GONOSUMDB`.
- **Toolchain pinning & `CGO_ENABLED=0`:**
  - Pin both `go` and `toolchain` in `go.mod` and set `GOTOOLCHAIN=local` in CI and production container builds so the `go` tool never silently downloads and executes a newer toolchain binary over the network at build time.
  - Default to **`CGO_ENABLED=0`** for static, reproducible binaries that eliminate C memory-safety vulnerabilities, dynamic `libc` hijacking, and cross-compilation friction. Enable cgo only when a hardware/OS C library has no pure-Go equivalent, and sandbox that build.
- **No untrusted build-time execution or unsafe directives:**
  - Never run `go generate` automatically in production/CI build pipelines or on untrusted code. Run generators explicitly during development, review and commit the generated `.go` files, and verify in CI with `go generate ./... && git diff --exit-code`.
  - Avoid the `plugin` package, `//go:linkname` (reaching into unexported stdlib/runtime symbols), and unreviewed `//go:cgo_*` flags.
- **Reachability-aware scanning & release cooldowns:**
  - Gate CI on `govulncheck ./...` (which parses the call graph to flag vulnerabilities in symbols your binary actually reaches) alongside `osv-scanner`.
  - Enforce a ~7-day release-age cooldown on dependency updates (`minimumReleaseAge: "7 days"` in Renovate or `cooldown` in Dependabot) so compromised upstream versions are caught and yanked before reaching your tree.
- **Reproducible, minimal deployment artifacts:**
  - Build release binaries with `-trimpath -buildvcs=true -ldflags="-s -w -buildid="`.
  - Package static binaries into `scratch` or digest-pinned `gcr.io/distroless/static-debian12:nonroot@sha256:...`, running as a non-root UID, and sign/verify release artifacts with Sigstore `cosign` or `gh attestation verify`.

# 3. Errors, Panics, and Reliability

- **Errors are values; never `panic` on operational failures:**
  - Return `error` as the final return value. Reserve `panic` strictly for violated internal invariants (a bug in the code, or startup-only static initialization helpers explicitly prefixed with `Must`, such as `regexp.MustCompile` on a string literal).
  - Never panic on malformed input, network/disk errors, or missing map keys. Every `MustX` helper must have a fallible `X() (..., error)` counterpart.
- **Concrete error types and sentinels over strings:**
  - Use sentinel errors (`var ErrNotFound = errors.New("order: not found")`) when callers only need to branch on identity (`errors.Is(err, ErrNotFound)`).
  - Use small concrete error structs (`type DecodeError struct { Offset int; Err error }`) implementing `Error() string` and `Unwrap() error` when callers need structured context (`errors.As(err, &decErr)`). Avoid heap-heavy error allocations on hot failure paths.
  - Never inspect `err.Error()` strings for control flow; error text is for humans and logs.
  - **Typed-nil trap:** A nil `*MyErr` stored in an `error` interface is `!= nil`, so the caller sees a failure that did not happen. Declare the return as `error` and `return nil` explicitly; never return a typed pointer variable that may be nil through an interface.
- **Wrap with context, don't stutter, don't log-and-return:**
  - Format error strings in lowercase without punctuation and without "failed to" or "error while" filler (`fmt.Errorf("read header at %d: %w", offset, err)` — Google Go Style).
  - Use `%w` when wrapping an error whose type/identity you intentionally expose as part of your API contract; use `%v` at trust or abstraction boundaries so callers do not couple to internal storage/RPC errors.
  - **Handle once:** Either handle an error (log it, degrade gracefully) *or* return it wrapped to the caller — never log an error and also return it (which produces duplicate log spam up the stack).
- **Check every error, including `Close()` on writes and iterator `.Err()`:**
  - Never discard errors with `_ = ...` unless the call is documented as infallible (`bytes.Buffer.Write`, `strings.Builder.WriteString`).
  - On writable files/streams, a bare `defer f.Close()` silently drops buffered-write or `fsync` errors! Close explicitly and check the error before returning (while keeping a safety `defer f.Close()` in case of early error return), or assign to a named return `err` inside `defer`.
  - Always check `rows.Err()` / `scanner.Err()` after iteration loops, and on HTTP clients always drain bounded remaining bytes (`_, _ = io.Copy(io.Discard, io.LimitReader(resp.Body, 4096))`) and `resp.Body.Close()` so the underlying keep-alive TCP connection can be reused.
- **Goroutine lifecycle, contexts, and lock discipline:**
  - **Every goroutine has an owner and a stop signal:** Never launch a fire-and-forget `go fn()`. Any function that spawns a goroutine must either wait for it to finish before returning (`sync.WaitGroup`, whose `wg.Go(fn)` on Go 1.25+ removes `Add`/`Done` mismatches, or `errgroup.Group`) or expose an explicit `Shutdown(ctx)` / `Close()` that signals cancellation and waits for exit. Prefer synchronous functions — let the caller decide whether to run them concurrently.
  - **Bound concurrency:** Never spawn one goroutine per input item (`for _, x := range items { go process(x) }`). Use `errgroup.Group` with `g.SetLimit(n)`, a fixed worker pool, or a bounded semaphore.
  - **Context propagation:** Accept `ctx context.Context` as the first parameter of every blocking, I/O, or long-running function; never store a `Context` in a struct field. Check `ctx.Err()` in expensive CPU loops and `select` on `<-ctx.Done()` alongside every channel send/receive so cancelled operations cannot leak goroutines. Call `defer cancel()` right after every `context.WithCancel` / `WithTimeout` / `WithDeadline`; a dropped cancel leaks the timer and child context until the parent ends (`go vet` `lostcancel`).
  - **Channel ownership:** Only the sending side closes a channel, exactly once, and only when receivers need the end-of-stream signal. Never close from the receiver or from one of several senders (a send on a closed channel panics); with several senders, signal stop through a context or a separate done channel and let one owner close after `wg.Wait()`.
  - **Maps are not safe for concurrent use:** One writer plus any other reader or writer is a fatal runtime error (`concurrent map writes`) that `recover` cannot catch. Guard shared maps with a `sync.Mutex`, confine them to one goroutine, or publish read-only snapshots through `atomic.Pointer[T]`.
  - **Graceful shutdown:** In `main`, derive the root context from `signal.NotifyContext(ctx, os.Interrupt, syscall.SIGTERM)` (with `defer stop()`), then on cancellation call `srv.Shutdown(shutdownCtx)` with a fresh bounded timeout context and wait for owned goroutines, so in-flight requests finish and deferred cleanup runs.
  - **Never copy `sync` primitives:** `sync.Mutex`, `sync.RWMutex`, `sync.WaitGroup`, `sync.Once`, `sync.Pool`, and `sync/atomic` types (`atomic.Int64`, `atomic.Value`) must never be copied after first use — structs containing them must be passed by pointer (`go vet -copylocks`).
  - **Boundary recovery only:** Use `recover()` only at top-level server/worker/FFI boundaries to log the stack, increment a crash metric, and fail the request cleanly — never as try/catch control flow inside library logic.

# 4. Memory: APIs, Escape Analysis, and Allocation

## Caller-Owned & Append-Style APIs (`https://go.dev/wiki/Performance`)

- **Append-style byte/slice outputs:** Model hot formatting, serialization, and encoding functions on `strconv.AppendInt` and `encoding.BinaryAppender` (Go 1.24+):
  ```go
  // AppendRecord appends the encoded record to dst and returns the extended slice.
  // Allocates nothing if cap(dst)-len(dst) >= r.EncodedLen().
  func (r Record) AppendRecord(dst []byte) []byte
  ```
  The caller can pass a stack-backed array slice (`var buf [128]byte; out := r.AppendRecord(buf[:0])`) or reuse a slice across a loop (`buf = buf[:0]`) with zero heap allocations.
- **Caller-provided output structs and buffers:** Follow `io.Reader.Read(p []byte) (int, error)`: accept a destination slice or `*Out` struct when the caller loops or pools buffers. Provide a `Size()` / `EncodedLen()` helper when the required capacity isn't fixed.
- **Scratch workspaces:** When an algorithm needs temporary slices or maps whose size depends on input, accept `scratch *Scratch` (with a `Reset()` method that keeps backing arrays via `s = s[:0]` and `clear(m)`) instead of allocating inside the function.
- **Document allocation behavior** on every exported hot-path function: `"Allocates nothing when cap(dst) is sufficient"`, `"Appends to dst"`, or `"Returned slice aliases input until next call"`.

## Escape Analysis Discipline (`go build -gcflags="-m=2"`)

In Go, whether an object allocates on the stack (free) or escapes to the heap (GC pressure) is decided at compile time by escape analysis. Keep hot-path values on the stack:

1. **Return small/medium structs by value, not pointer:** Returning `*Result` forces `Result` to escape to the heap because it outlives the callee's stack frame. Returning `Result` by value stays in CPU registers (Go's register ABI passes up to 9 integer and 15 float registers) or on the caller's stack frame. Pass pointers downward (`func parse(in []byte, out *Result) error`) when `Result` is large or reused.
2. **Avoid boxing into interfaces on hot paths:** Assigning a non-pointer value to `any` / `io.Reader` / `error` or passing it to `fmt.Printf` / `log.Printf` often forces a heap allocation unless the compiler can devirtualize and prove it does not escape.
3. **Beware variable-sized `make([]T, n)`:** When `n` is not a compile-time constant, the backing array goes to the heap unless it does not escape *and* is tiny: Go 1.25+ keeps such a backing store on the stack only up to 32 bytes, and older compilers always heap-allocate it. A constant-size non-escaping `make` stays on the stack up to the implicit limit (64 KiB). For small bounded temporaries larger than a few words, slice a fixed stack array with a heap fallback:
   ```go
   var stackBuf [256]byte
   var buf []byte
   if n <= len(stackBuf) {
       buf = stackBuf[:n] // stays on the stack
   } else {
       buf = make([]byte, n)
   }
   ```
4. **Watch closures and pointers-in-slices:** Capturing a local variable by reference in a closure that outlives the function, or storing `*T` inside a slice/map whose backing array escapes, forces the pointed-to value onto the heap.

## Minimize Allocations with `sync.Pool`, Pre-sizing, and `[]byte`

- **Minimize allocations with `sync.Pool`:**
  - When temporary buffers or large structs (`*bytes.Buffer`, `*bufio.Reader`, `*[4096]byte`) are needed across concurrent requests, recycle them with `sync.Pool`.
  - **Store pointers in `sync.Pool`, never value slices:** `pool.Put(buf)` where `buf` is `[]byte` boxes the 24-byte slice header onto the heap on every `Put`! Store `*[4096]byte`, `*[]byte`, or `*bytes.Buffer` instead (or wrap `sync.Pool` in a generic typed helper `Pool[*T]`).
  - **Reset and cap before `Put`:** Always `.Reset()` (and zero sensitive/pointer fields) before returning an object to the pool, and drop oversized buffers (`if buf.Cap() <= 64<<10 { pool.Put(buf) }`) so a single spike doesn't pin megabytes in the pool until GC.
- **Use `append` wisely to avoid reallocations:**
  - Whenever target length or a tight upper bound is known, pre-allocate once: `make([]T, 0, cap)` and `make(map[K]V, hint)`.
  - Reuse slices across loop iterations with `s = s[:0]` and maps with `clear(m)` — capacity is preserved.
  - **Prevent backing-array pinning, GC leaks, & `append` aliasing:** Sub-slicing a large buffer (`id := largeBuf[4:20]`) pins the entire `largeBuf` in memory as long as `id` is reachable; call `bytes.Clone(largeBuf[4:20])` or `slices.Clone` when retaining a small slice long-term. When returning or branching a sub-slice whose spare capacity must not overwrite adjacent elements on caller `append`, clip its capacity (`s[:len(s):len(s)]` or `slices.Clip(s)`). When shrinking a slice that holds pointers or structs containing pointers (`s = s[:newLen]`), zero the tail first (`clear(s[newLen:])`) so the GC can collect the dropped objects.
- **Prefer `[]byte` over `string` for mutable data:**
  - Strings in Go are immutable; every modification, concatenation, or `string(b)` / `[]byte(s)` conversion allocates and copies memory (except specific compiler peepholes: `m[string(b)]` map lookups, `for range []byte(s)`, and `strings.Builder.String()`).
  - Keep wire/file data as `[]byte` through parsing and transformation (`bytes.IndexByte`, `bytes.Cut`, `bytes.TrimSpace`). When building a `string`, use `strings.Builder` with a single `b.Grow(n)` upfront — never concatenate with `+` in a loop.
- **`unsafe` only with a measured win and a stated invariant:** Keep `unsafe` out of ordinary code. Where a profile justifies it (`unsafe.String` / `unsafe.Slice` to skip a copy), isolate it in one small function with a comment stating the invariant (the bytes are never mutated while the string lives; the memory outlives the view), never keep a `uintptr` across statements (the GC does not track it), follow the `unsafe.Pointer` conversion patterns in the package docs, and run `go vet` (`unsafeptr`) and `-race` tests over it.
- **Optimize string conversions with `strconv`, not `fmt`:**
  - Never use `fmt.Sprintf("%d", n)` or `fmt.Sprint` to convert primitives on hot paths — `fmt` parses the format string at runtime and boxes arguments into `any`.
  - Use `strconv.Itoa`, `strconv.FormatInt`, `strconv.ParseInt`, or zero-allocation `strconv.AppendInt(dst, n, 10)` / `strconv.AppendFloat` / `strconv.AppendBool`.

# 5. Performance, Speed, and Mechanical Sympathy

- **Generics instead of interface parameters in hot kernels:** Per principle 3, tight loops, parsers, and compute kernels depend on concrete types (`*bytes.Buffer`, `*bufio.Reader`, domain value structs). When an algorithm must operate over a few concrete types without heap boxing, use generics (`func scan[R io.Reader](r R)`) rather than an interface parameter, and benchmark both code size and throughput.
- **Struct field layout, cache locality, and GC `noscan` data:**
  - **Eliminate alignment padding:** Order struct fields from largest alignment to smallest (`*T` / `[]T` / `string` / `int64` / `float64` [8–24B], then `int32` / `uint32` [4B], `uint16` [2B], `bool` / `uint8` [1B]). Shrinking a struct from 40 to 32 bytes fits two more instances per 64-byte cache line and moves it into a smaller allocator size class. Apply this to high-cardinality and hot structs only; elsewhere keep fields in the order that reads best. `fieldalignment` (from `golang.org/x/tools`) is an advisory tool to run on those structs, not a global lint gate, because it would also reorder deliberate hot/cold layouts.
  - **Hot/cold splitting:** Keep fields read on every loop iteration in the first 64 bytes of the struct; move cold fields (creation timestamps, debug metadata, error details) to the end or behind a pointer so hot scans don't pull cold data into L1 cache.
  - **False sharing:** Pad independent atomic counters mutated concurrently by different cores (`_ [56]byte` after an `atomic.Int64`) so they don't bounce the same 64-byte cache line across CPU cores.
  - **Pointer-free (`noscan`) data structures:** The Go garbage collector completely skips scanning heap spans whose element type contains **no pointers** (`noscan`). A `string` (pointer + len) or `*Node` forces the GC to trace every element on every mark cycle; a `[16]byte` fixed array, integer index (`uint32` offset into a flat `[]byte` arena), or pointer-free struct costs **zero GC mark time** regardless of how many millions of items exist in memory.
- **Use `defer` judiciously:**
  - Open-coded `defer` at function scope costs only a few nanoseconds and is the right default for resource safety.
  - **Never place `defer` inside a loop:** A `defer` in a loop cannot be open-coded; it allocates a defer record on the heap every iteration and delays cleanup until the outer function returns (leaking file descriptors, memory, or holding locks). Move the loop body into a helper function or clean up explicitly at the end of the iteration.
  - In leaf functions on ultra-hot nanosecond paths (e.g., an infallible 2-line mutex read accessor called millions of times per second), explicit `mu.Lock(); v := s.v; mu.Unlock(); return v` is acceptable when no panic can occur between lock and unlock.
- **Leverage goroutines, channels, and synchronization effectively:**
  - Spawning a goroutine (~300–500 ns + 2 KiB initial stack) or sending on a channel (lock + scheduler wakeup) costs orders of magnitude more than a direct function call. Do not use goroutines or channels for tiny work items; batch items into slices (`chan []Item`) when crossing goroutine boundaries.
  - Use `sync/atomic` typed primitives (`atomic.Bool`, `atomic.Int64`, `atomic.Uint64`, `atomic.Pointer[T]`) for flags, counters, and read-mostly config snapshots instead of `sync.Mutex`.
  - Keep mutex critical sections restricted to pure in-memory reads/writes; never perform network/disk I/O, JSON encoding, logging, or heavy allocations while holding a lock.
- **Hoist bounds checks (BCE) & avoid large `range` value copies:**
  - Check length once before a loop or multi-byte read (`if len(b) < 8 { return ... }; _ = b[7]`) or use `for i := range slice` so the compiler eliminates per-element bounds checks (`go build -gcflags="-d=ssa/check_bce/debug=1"`). When iterating over a slice of large structs, index directly (`for i := range items { item := &items[i] ... }`) instead of `for _, item := range items`, which copies every struct by value on each iteration (`rangeValCopy`).
- **Measure before and after; never guess where a bottleneck lives:** Write a benchmark (`for b.Loop()` with `b.ReportAllocs()`), run `-count=10`, compare with `benchstat`, then profile. The full workflow (CPU, heap, block, and mutex profiles, `go tool trace`, assembly inspection, PGO with `default.pgo`) is in `references/profiling-and-pgo.md`; load it before optimizing a hot path. Expose `net/http/pprof` only on a loopback or authenticated admin listener, never on a public mux.

# 6. Code Size, WebAssembly (`wasm` / `wasip1`), and TinyGo

Load `references/code-size-wasm-tinygo.md` when binary size matters (small CLI tools, init containers, embedded) or the target is `GOOS=js`, `GOOS=wasip1`, or TinyGo. It covers linker dead-code elimination (and the `reflect` `MethodByName` trap that disables it), heavy transitive imports, generic stenciling, static tables, the two Wasm targets, and the TinyGo rules. Ordinary servers need only the release flags in section 2.

# 7. Project Structure, Packages, and Google Go Style

## Project & Package Layout (`https://go.dev/doc/modules/layout`)

- **Start small and let structure evolve:** Begin with `main.go` and `go.mod` in the repository root. Do not create directories just to organize `.go` files — in Go, every directory defines a distinct package and boundary.
- **Standard skeletons:**
  - **Small project / single CLI or library:** `.go` files in the root directory (plus `internal/` once supporting packages are needed).
  - **Multi-binary or larger server project:** Executable entrypoints in `cmd/<app>/main.go` (kept thin: flag/env parsing, dependency wiring, signal handling) and all application packages under `internal/<pkg>`.
- **Create packages judiciously:** Big `.go` files and cohesive packages are fine; splitting code into dozens of tiny packages causes import cycles and forces premature export of internal types. Create a package only when it provides a genuine **reuse boundary**, enforces **architectural isolation**, or encapsulates a **standalone black-box subsystem**.
- **Package naming:**
  - Short, concise, lowercase ASCII single-word nouns (`orders`, `slug`, `ratelimit`, `ordermgr`) — never `camelCase`, `snake_case`, `.` or `_` prefixes, or reserved directory names (`internal`, `vendor`, `testdata`).
  - **No catch-all packages:** Never create packages named `util`, `utils`, `common`, `helpers`, `shared`, `types`, or `interfaces`. They become high-blast-radius dumping grounds; split them into focused packages named after what they provide (`validation`, `clock`, `money`).
- **File naming:** Lowercase, descriptive words (`server.go`, `cookie.go`, `routing_tree.go`). Reserve `_test.go` and OS/architecture suffixes (`_linux.go`, `_amd64.go`, `_js.go`, `_wasip1.go`, `_wasm.go`) for build-constrained files, as Go tooling filters them automatically.

## Naming & API Design ([Google Go Style Guide](https://google.github.io/styleguide/go/))

- **Export shyly:** Use `PascalCase` (`MixedCaps`) for exported identifiers and `camelCase` (`mixedCaps`) for unexported ones — never underscores. Default to unexported types, fields, and functions; export only what outside packages genuinely need. Everything in `package main` should be unexported unless required by reflection.
- **Initialisms & acronyms:** Maintain consistent all-caps or all-lowercase casing within an identifier: `userID`, `HTTPClient`, `xmlParser`, `urlPony`, `appID` — never `userId`, `HttpClient`, or `XmlParser`.
- **Avoid chatter / package-name repetition:** Callers refer to exported symbols qualified by the package name. Name them `customer.New()`, `customer.Address`, `orders.Store`, `token.Validate()` — never `customer.NewCustomer()`, `customer.CustomerAddress`, or `token.ValidateToken()`.
- **Getters, setters, and cost-signaling names:**
  - Do not prefix getters with `Get`: write `c.Address()` and `c.SetAddress(addr)` (Google Go Style Decisions).
  - Let the verb signal the cost: a simple noun (`c.Owner()`, `b.Bytes()`) promises an O(1), non-allocating read or view; use `Compute`, `Parse`, `Clone`, `Build`, or `Fetch` when the call performs nontrivial work, I/O, or allocation.
- **Method receivers:**
  - Choose a short (1–2 character) abbreviation of the type (`o` for `Order`, `hs` for `HighScore`), never `this`, `self`, or `me`.
  - Use the **exact same receiver name** and **consistent receiver kind (pointer vs value)** across all methods on a type. If any method mutates the receiver, if the struct contains a `sync` field, or if the struct is large, use pointer receivers (`*T`) on all methods of `T`.
- **Identifier length proportional to scope:**
  - Short scopes (1–10 line loops, closures, or functions) use short names (`i`, `p`, `b`, `ctx`, `r`, `w`).
  - As the distance between declaration and use grows (long functions, struct fields, package-level exports), names must carry more context (`retryBackoff`, `activeConnections`).
  - Never shadow builtin types/functions (`int`, `string`, `len`, `min`, `max`, `clear`, `copy`, `any`, `error`) or imported package names (`url`, `time`, `json`, `log`).
- **Interfaces belong to the consumer:**
  - Single-method interfaces take an `-er` suffix (`Reader`, `Authorizer`, `Formatter`).
  - Define small interfaces in the package that *uses* them, not the package that implements them. Return concrete structs from constructors (`func NewStore(...) *Store`) so new methods can be added without breaking callers.
- **Make the zero value useful & avoid boolean parameters:**
  - Design structs so their zero value works without initialization (`var buf bytes.Buffer`) or fails closed safely.
  - Prefer named option structs (`Options{Timeout: 5 * time.Second}`) or custom enum types over bare `bool` arguments at call sites.

# 8. Function Bodies, Documentation, and Testing

- **Line of sight:** Keep the normal path aligned to the left margin. Handle errors, empty slices, and edge cases with early returns (`if err != nil { return err }`), and omit `else` after `return`, `continue`, or `break`.
- **No life before `main`:** Avoid `init()` functions and mutable package-level globals. Globals hide dependencies, hinder parallel tests, and complicate startup order; wire dependencies explicitly in `main()` and pass them via struct fields or parameters.
- **Doc comments (`https://go.dev/doc/comment`):**
  - Every exported package (`// Package foo ...`), type, function, constant, and variable must have a doc comment beginning with the declared name as a complete sentence.
  - State **WHY** and **WHAT**, not how: document concurrency safety (whether a type is safe for concurrent use or requires caller synchronization), slice ownership/aliasing (`// Bytes returns a slice backed by b; valid until the next write`), and allocation guarantees.
- **Testing, benchmarks, and fuzzing:**
  - Use table-driven tests (`for _, tc := range cases { t.Run(tc.name, func(t *testing.T) { ... }) }`) and compare structured outputs with `cmp.Diff` (`github.com/google/go-cmp/cmp`) or standard `slices.Equal`/`maps.Equal` rather than heavy assertion frameworks.
  - Prefer testing against real in-memory implementations or fakes over brittle mock frameworks.
  - Write native fuzz tests (`func FuzzParseFoo(f *testing.F)`) for every parser, decoder, validator, or state machine exposed to external input.
  - Write benchmark bodies as `for b.Loop() { ... }` (Go 1.24+; `for range b.N` before that) with `b.ReportAllocs()`.
  - Test timeouts, retries, and tickers on virtual time with `testing/synctest` (`synctest.Test`, Go 1.25+) instead of real sleeps, and use `t.Context()` (Go 1.24+) for a context cancelled when the test ends.
  - Lock down zero-allocation hot paths in unit tests with `if allocs := testing.AllocsPerRun(100, fn); allocs > 0 { t.Fatalf("got %v allocs, want 0", allocs) }`.

# 9. Enforcement & Build Gate

Run these checks as part of every build and review gate:

```sh
# 1. Frozen, static, reproducible build & vet
CGO_ENABLED=0 go vet -mod=readonly ./...
CGO_ENABLED=0 go build -mod=readonly -trimpath -ldflags="-s -w" ./...

# 2. Race detector, fuzz seed corpus, and allocation/unit tests
go test -mod=readonly -race ./...

# 3. Supply-chain & reachability-aware vulnerability check
go mod verify
govulncheck ./...

# 4. Static analysis
golangci-lint run
```

Recommended `.golangci.yml` baseline (`golangci-lint` v2):

```yaml
version: "2"

linters:
  enable:
    - govet          # Bug checks (copylocks, lostcancel, unsafeptr, ...) plus shadow below
    - staticcheck    # Comprehensive bug, performance, and deprecation checks
    - errcheck       # Unchecked error returns
    - errorlint      # Proper errors.Is / errors.As / %w usage
    - gosec          # Security rules (SQLi, path traversal, weak crypto, integer overflow)
    - bodyclose      # Unclosed http.Response.Body
    - noctx          # HTTP requests sent without context.Context
    - prealloc       # Slice declarations that can be pre-allocated
    - perfsprint     # Replacements of fmt.Sprintf with faster strconv/strings calls
    - gocritic       # Performance (hugeParam, rangeValCopy) and style diagnostics
    - unconvert      # Redundant type conversions
    - unparam        # Unused function parameters
    - revive         # Google/Effective Go naming and exported doc rules
  settings:
    govet:
      enable:
        - shadow
```

# 10. Red-Team Review Checklist

Before declaring a change complete, review the diff against these questions:

- **Untrusted input:** Which values come from outside, where is each one's validation gate, and can any reach a panic, an integer wrap, a path or URL it should not, or an uncapped allocation or read before it?
- **Failure paths:** Is every error checked and handled exactly once, including `Close()` on writes and iterator `.Err()`? Can a nil pointer come back as a non-nil `error`?
- **Goroutines:** For each one started: who waits for it, what stops it, and what bounds how many exist? Who closes each channel? Does `go test -race` pass?
- **Hot paths only:** Where does this allocate per operation (`-gcflags="-m"`, `b.ReportAllocs()`), and is the claim measured rather than assumed?
- **Dependencies & size:** Did this add a dependency that 20 lines of stdlib code could replace? If the binary is size-sensitive or targets Wasm/TinyGo, were the review questions in `references/code-size-wasm-tinygo.md` checked?

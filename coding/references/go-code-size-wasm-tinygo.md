# Code Size, WebAssembly (`wasm` / `wasip1`), and TinyGo

Load when the binary size matters (small CLI tools, init containers, embedded targets) or when the code targets WebAssembly or TinyGo. Release build flags for ordinary servers are in `references/go.md` section 2.

Contents:

1. Why Go binaries grow and how to shrink standard (`gc`) builds
2. WebAssembly targets and TinyGo
3. Review questions

# 1. Why Go Binaries Grow & How to Shrink Standard (`gc`) Builds

The standard Go compiler (`gc`) bundles a concurrent garbage collector, M:N goroutine scheduler, stack unwinder, DWARF debug sections, symbol tables, and runtime type/reflection metadata for every reachable type.

- **Strip debug & symbol tables in release builds:** Build with `-trimpath -ldflags="-s -w"` (`-s` omits the symbol table; `-w` omits DWARF debug info, cutting binary size by ~25–35% while keeping panic stack traces intact).
- **Never break linker dead-code elimination (`cmd/link`):**
  - The Go linker prunes unreachable functions and methods, **unless** any reachable package calls `reflect.Value.MethodByName`, `reflect.Type.MethodByName`, or `reflect.Type.Method(i)` with a non-constant name. Once dynamic method lookup is reachable, the linker must conservatively retain **every exported method on every reachable type** in the binary!
  - Audit unexpected binary bloat with `go version -m <bin>`, `go tool nm -size <bin> | sort -rn | head -n 40`, or `-ldflags="-dumpdep"`.
- **Avoid heavy transitive imports in size-sensitive binaries:**
  - Importing `net/http`, `fmt`, `encoding/json`, `regexp`, or `reflect` pulls in large runtime and formatting tables. In tiny CLI tools, init containers, or Wasm modules, use `strconv` + `os.Stdout.Write` instead of `fmt`, and zero-reflection parsers instead of `encoding/json`.
- **Keep generic bodies thin:** Go uses GC-shape stenciling with dictionaries, so all pointer types share one instantiation, but distinct value shapes (`int32`, `int64`, structs) instantiate separate machine code. When a generic function has a large body that does not depend on `T`'s layout, extract a non-generic inner helper.
- **Static lookup tables:** Declare large read-only lookup tables as package-level `var` arrays (or `//go:embed` byte slices), not giant `const` expressions materialized at every call site.

# 2. WebAssembly (`https://go.dev/wiki/WebAssembly`) & TinyGo

Go supports two primary WebAssembly targets:
- **Browser / JS Host (`GOOS=js GOARCH=wasm`):** Uses `syscall/js` to interact with browser DOM/JS APIs and requires the `wasm_exec.js` host bridge.
- **Server / Edge / Sandbox WASI (`GOOS=wasip1 GOARCH=wasm`):** Runs in WASI runtimes (Wasmtime, Wazero, Spin, Envoy/proxy-wasm) over standard POSIX-like syscalls without `syscall/js` or `wasm_exec.js`.

## Why Standard Go `.wasm` Is Too Fat for the Web — and How TinyGo Fixes It

- **The problem:** Compiling even a trivial program with standard Go (`GOOS=js GOARCH=wasm go build`) produces a **2 MB to 12+ MB** `.wasm` binary because `gc` links the full goroutine scheduler, concurrent GC, and reflection metadata. For browser applications where users must download, parse, and compile the `.wasm` payload before execution, multi-megabyte binaries severely degrade page load and Time-to-Interactive.
- **The TinyGo fix:** **TinyGo** (`tinygo build -o app.wasm -target=wasm -opt=z -no-debug` or `-target=wasip1`) compiles Go via LLVM with a minimal runtime, configurable GC (`-gc=conservative`, or `-gc=leaking` for short-lived stateless WASI invocations), and LLVM whole-program dead-code elimination — shrinking equivalent `.wasm` binaries from megabytes down to **tens of kilobytes**.
- **Engineering rules for Wasm and TinyGo:**
  1. **Test with `tinygo` in CI from day one:** TinyGo does not support the full Go standard library (`net/http` servers) or unrestricted reflection. Retrofitting a large standard-Go codebase to TinyGo late in development fails on transitive dependencies that rely on `reflect`. Keep core packages reflection-free and run `tinygo build` / `tinygo test` in CI from the start.
  2. **Isolate host bindings behind build tags:** Keep `syscall/js` and `//go:wasmimport` glue in `*_js.go`, `*_wasip1.go`, or `*_wasm.go` files. Keep core computation in pure, platform-independent `.go` files that can be tested natively with `go test -race` and `go test -fuzz`.
  3. **Minimize JS↔Wasm boundary crossings (`syscall/js`):** Every `js.Value.Get` / `Set` / `Call` crosses the Wasm host bridge and allocates wrapper handles. Instead of passing fields element-by-element, batch data in a flat byte buffer and copy once via `js.CopyBytesToGo` / `js.CopyBytesToJS` over a JS `Uint8Array`. Always call `.Release()` on `js.FuncOf` callbacks when unregistered to avoid leaking browser heap objects, and never block the main UI thread in `GOOS=js` (spawn a goroutine for channel waits or async fetches).
  4. **Pair the exact `wasm_exec.js` and optimize the pipeline:** Upstream Go (`$(go env GOROOT)/lib/wasm/wasm_exec.js`) and TinyGo (`$(tinygo env TINYGOROOT)/targets/wasm_exec.js`) ship incompatible `wasm_exec.js` files that must match the exact compiler and version used to build the `.wasm` artifact. Post-process release `.wasm` files with Binaryen (`wasm-opt -Oz`), pre-compress with Brotli (`.wasm.br`) and Gzip (`.wasm.gz`) at build time, serve with `Content-Type: application/wasm`, and load via `WebAssembly.instantiateStreaming(fetch("app.wasm"), go.importObject)`.

# 3. Review Questions

- Did this change add `reflect.Value.MethodByName` / `reflect.Type.Method` with a non-constant name, or import a package that does (`text/template` and `html/template` do), in a size-sensitive binary?
- Did it import `net/http`, `fmt`, `encoding/json`, or `regexp` into a tiny CLI or Wasm module where `strconv` and direct writes would do?
- If the target is WebAssembly or TinyGo, does `tinygo build -target=wasm -opt=z -no-debug` succeed, and are JS↔Wasm bridge crossings batched?

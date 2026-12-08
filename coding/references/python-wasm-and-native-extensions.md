# WebAssembly (Pyodide/WASI) and Native Extensions (PyO3, mypyc, Cython)

Load this before targeting Pyodide or WASI, or before writing or reviewing a native extension boundary.

## WebAssembly

- **Choose the language first:** Even with PEP 776 Tier-3 `wasm32-unknown-emscripten` support in 3.14, Pyodide/WASI bundles ship CPython plus the stdlib (**6–20+ MB**, versus tens of KB for Rust or TinyGo). Use **Rust (`wasm32`)** or **TinyGo (`-target=wasm`)** for size-critical or cold-start-critical browser or edge Wasm.
- **When Pyodide/WASI is required:**
  - Stay 100% pure Python (no C extensions that lack a Wasm build).
  - Compile `.pyc`-only (`python -OO -m compileall -b`).
  - Use memory snapshots (`pyodide` snapshots / `wizer`) to cut cold start.
  - Batch JS↔Python crossings through typed arrays (`memoryview` ↔ `Uint8Array`) instead of per-element calls.
  - Call `pyodide.ffi.JsProxy.destroy()` on proxies you no longer need, so the JS objects can be collected.

## Native extensions (PyO3/maturin, mypyc, Cython)

- Cross the FFI boundary in coarse buffer or slice batches, never per element.
- Detach from the interpreter / release the GIL around long native work (`py.detach(...)` in PyO3 0.26+).
- Enable `strip = true` and `lto = true` in the `Cargo.toml` release profile.

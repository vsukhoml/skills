# Profiling and Engine Diagnostics (V8, Node.js, Browser)

Load this file before optimizing a hot path, when diagnosing a CPU, memory, GC, event-loop, or INP problem, or when a performance claim needs evidence. For benchmark design and statistics, use the performance-engineering guidance.

- Never guess where time goes or trust ad-hoc `console.time` loops (JIT warmup, tiering, and dead-code elimination distort results; use the performance-engineering guidance with `mitata`/`tinybench` for rigorous `ABBA` benchmarks).
- **V8 statistical tick profiling (JS + C++/V8/GC/native stacks):**
  ```sh
  node --prof app.js
  node --prof-process isolate-*.log > profile.txt
  ```
  Inspect `[JavaScript]`, `[C++]`, `[GC]`, `[Shared libraries]`, and `[Bottom up (heavy) profile]`: `*` (`LazyCompile: *fn`) indicates TurboFan-optimized code and `~` indicates unoptimized bytecode. High `[GC]` (`Scavenge`/`SweepSpace`) or `Heap::MigrateObject` points to allocation/shape churn; high `[Shared libraries]` (e.g., `libm` even under `*`-optimized JS) points to an algorithmic fix rather than syntax micro-tweaks.
- **Node.js, Browser & DevTools diagnostics:** Capture JS flamegraphs and allocation profiles via `node --cpu-prof` / `node --heap-prof` (inspect in Chrome DevTools Performance / Allocation Timeline / Heap Snapshots), catch JIT bailouts with `node --trace-deopt`, watch GC pauses with `node --trace-gc`, track heap growth with `v8.getHeapStatistics()` / `process.memoryUsage()`, and measure event-loop saturation with `performance.eventLoopUtilization()` and `monitorEventLoopDelay()` (`node:perf_hooks`). For browser field responsiveness (INP), use the **Long Animation Frames (LoAF)** API / `web-vitals` `onINP()` to distinguish **Input Delay**, script **Processing Duration** (`forcedStyleDuration` / `forcedLayoutDuration` = DOM thrashing), and **Presentation Delay** (`styleDuration` = broad CSS selector/invalidation vs. `layoutDuration` = geometry/DOM complexity).
- **Deep browser V8 tick capture (local repro only — never browse untrusted sites with `--no-sandbox`):**
  ```sh
  chromium --no-sandbox --user-data-dir="$(mktemp -d)" --incognito \
    --js-flags='--prof --logfile=%t.log' 'http://localhost:8080/'
  ```
  Process the per-renderer `%t.log` with `node --prof-process` (note: Web Workers are not captured by this flag).

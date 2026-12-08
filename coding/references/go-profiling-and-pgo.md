# Profiling, Tracing, and PGO (`https://go.dev/wiki/Performance`)

Load before optimizing a hot path, when a latency or allocation target is missed, or when a performance claim needs proof. For benchmark statistics and load-test design, pair with the performance-engineering guidance.

Never guess where a bottleneck lives. Follow the standard Go performance workflow:

1. Write a benchmark (`func BenchmarkX(b *testing.B)` with `b.ReportAllocs()` and a `for b.Loop() { ... }` body on Go 1.24+, which keeps setup out of the timing and stops the compiler from optimizing the call away; `for range b.N` on older targets), run `-count=10`, and verify statistically significant wins with `benchstat old.txt new.txt`.
2. Profile CPU (`go test -cpuprofile=cpu.out`), heap allocations (`-memprofile=mem.out`, inspecting `-alloc_objects` and `-alloc_space` for GC churn, and `-inuse_space` for retention), blocking (`-blockprofile`), and mutex contention (`-mutexprofile`). Expose `net/http/pprof` only on a loopback or authenticated admin listener, never on a public mux.
3. Run `go tool trace` when CPU isn't saturated but latency is high (diagnosing GC pauses/assists, syscall stalls, channel contention, or poor goroutine scheduling).
4. Inspect hot-loop assembly with `go tool pprof -list=FuncName` or `go tool objdump -s FuncName`.
5. Commit a representative production CPU profile as `default.pgo` in the `main` package directory so `go build` automatically enables **Profile-Guided Optimization** (typically 2–14% throughput improvement via aggressive cross-package inlining and interface devirtualization).

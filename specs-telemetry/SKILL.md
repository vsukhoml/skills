---
name: specs-telemetry
description: >-
  Logging, metrics, tracing, and crash-reporting design from firmware to
  cloud, privacy-safe. Use when specifying or auditing telemetry or
  diagnostics.
last_updated: 2026-12-07
---

# First-Principles Telemetry, Privacy & Trace Debugging (`specs-telemetry`)

Designs and audits **telemetry as a bounded physical and architectural contract**
before code is written — from `16 KiB`-SRAM client microcontrollers running in ISR
context over BLE/UART/CAN, up to battery-powered mobile/desktop apps, CLIs, and
high-throughput distributed backends.

> **Purpose-first, substrate-neutral rule:** Specify telemetry by **observer-effect
> budgets (cycles, RAM, flash erase endurance, battery/radio duty cycle, bytes),
> event/span schemas, redaction invariants, and causal correlation contracts** —
> never by assuming infinite bandwidth, wall-clock NTP, JSON strings, or a single
> vendor SDK. Present concrete mechanisms (`e.g., compile-time string tokenizers
> like pw_tokenizer/defmt, CBOR/Protobuf, W3C Trace Context, OpenTelemetry,
> Perfetto .pftrace`) strictly as target-matched examples.

Telemetry budgets, event schemas, and redaction invariants written into `docs/`
are technical documents: run `doc_lint` per the Document Quality standard of the
spec-driven development outer loop and load the technical-writing guidance
(plain English, doc lint rules) only to fix its findings.

---

## Substrate Router (Load Only Your Tier)

Route by runtime substrate before reading further. Table 1 lists what each tier
loads; cloud and CLI work needs no device detail.

| Substrate | Load | Skip |
| --- | --- | --- |
| **Tier C: Cloud services & standard CLIs** | This file. Add [telemetry-patterns-and-schemas.md](references/telemetry-patterns-and-schemas.md) §3 to design the wide-event schema and §5 to wire the brake gates of the spec-driven development inner loop. Reuse the existing OTLP/JSONL collector by default. | [device-intake.md](references/device-intake.md): MCU intake, `.noinit` rings, flash wear, binary tokenization. |
| **Tier B: Mobile / desktop / edge clients** | This file + [device-intake.md](references/device-intake.md) §2–§3 (retrieval and backend) and §4 item 1 (budgets) + [telemetry-patterns-and-schemas.md](references/telemetry-patterns-and-schemas.md) §3 (event schema) and §5 (privacy guardrails). | ISR and XIP flash-stall detail, unless running hard real-time loops. |
| **Tier A: Firmware / bare-metal / RTOS** | This file + all of [device-intake.md](references/device-intake.md) + all of [telemetry-patterns-and-schemas.md](references/telemetry-patterns-and-schemas.md) (§1–§5). | Nothing: lock RAM, XIP flash, `.noinit`, and `Build-ID` contracts first. |

*Table 1: Firmware teams lock physical constraints before choosing a format;
cloud teams skip all device detail.*

*For `specctl.py verify` (`SP008`), declare non-code telemetry invariants with
`Verification: gate:<name> | ci-gate` (and `Enforcement: linker-script |
gate:<name> | config:<path>`, e.g., `.secrets_ram` exclusion or ELF section-size
budget) so verification stays mechanical without dummy tests or source tags.*

---

## 1. Law 1 — Bound the Observer Effect (Never Break What You Measure)

Instrumentation that alters real-time control timing (`printf` over slow UART
causing a race to vanish or a watchdog to trip), blocks a caller when a collector
is unreachable, drains a client battery, or wears out flash sectors is a **system
defect**:

1. **$O(1)$, Allocation-Free, Non-Blocking Hot Path:**
   * Recording a trace point or metric on a hot path (interrupt handler `ISR`,
     real-time control/audio/render loop, or `p99` RPC) **must** execute in bounded
     time with **zero dynamic heap allocation** and **zero blocking I/O**.
   * **Drop, never block:** When a ring buffer or egress queue fills, overwrite the
     oldest low-priority slot (or drop the new event) and atomically increment a
     `dropped_events` counter so telemetry loss is explicitly visible without
     stalling execution.
2. **Budget Physical Resources Explicitly in `SPEC-NNNN`:** CPU cost per event
   (an ISR cycle ceiling, or a `p99` overhead ceiling per RPC), buffer RAM, bytes
   on the wire, and energy. Devices also cap non-volatile write rate and radio
   wake-ups ([device-intake.md](references/device-intake.md) §4).

---

## 2. Law 2 — Match Wire Encoding to the Substrate (Tokenized Binary -> Wide Events)

Never format human ASCII strings on constrained or real-time hot paths:

| Substrate Tier | Hot-Path Encoding Contract | Why |
| --- | --- | --- |
| **Tier A: Firmware / Bare-Metal / RTOS / Hard Real-Time** | **Compile-time Deferred Tokenization + Varints** (strip format strings & file/line names into an off-target `.elf` / token DB section keyed by **Build-ID**; emit only a `16/32-bit` token ID + raw binary args, e.g., `pw_tokenizer`, `defmt`). | Cuts ROM/Flash footprint by `50–80%`, reduces `100 B` string logs to `4–12 B` binary frames, runs in `< 1 µs` without `snprintf`, and avoids leaking readable internal symbols on physical bus sniffing. |
| **Tier B: Mobile / Desktop / Edge / High-Rate Streams** | **Compact Binary Frames** (CBOR, Protobuf, FlatBuffers, binary ring buffers) batched & compressed for store-and-forward upload. | Minimizes battery, mobile data, and local SQLite/disk churn while preserving strict field types. |
| **Tier C: Cloud Services & Standard CLIs** | **Canonical Structured Wide Events** (`JSON`/`JSONL`/`OTLP`) — accumulate context in memory and flush **1 structured wide event / root span** per unit of work in `defer`/`finally`. | Eliminates scattered unstructured text logs while supporting instant high-cardinality slicing in log/trace stores. |

*Table 2: The encoding cost each substrate can afford on its hot path.*

* **Mandatory `build_id` stamp:** Every crash dump, tokenized frame batch, or wide
  event **must** carry the exact immutable **Build-ID** (e.g., ELF `.note.gnu.build-id`,
  Mach-O UUID, or commit digest) so off-device detokenizers and symbolicators never
  mis-decode frames across firmware/app versions.

---

## 3. Law 3 — High-Signal Event Taxonomy & Cardinality Control

Whether on an MCU or a cloud cluster, delete routine polling chatter and instrument
**five high-signal classes**:

1. **Unit-of-Work / Command Summaries (Canonical Wide Event or Compact Record):**
   `1` record per RPC, job, CLI command, or firmware command/OTA/sensor cycle:
   operation enum, outcome (`ok` | `client_err` | `fault` | `timeout`), compact
   `error_code` enum, duration, retry/CRC-error count, and work volume.
2. **Start Reason & Fault Forensics:** Why each process or device started
   (power-on, brownout, watchdog, panic/assert, OTA rollback) and, on crash, a
   compact fault state (program counter, stack pointer, active task, pruned
   stack or minidump). MCU register detail is in
   [device-intake.md](references/device-intake.md) §4.
3. **Saturation, Health Watermarks & Drop Counters (`USE` + `RED`):** High-water
   marks instead of per-tick logs: stack and heap peak, max loop or ISR latency,
   queue and buffer overruns, and `dropped_events`; devices add flash wear,
   battery droop under load, and radio `RSSI`/`SNR`/retransmits. For LLM and
   coding-agent harnesses, also track the **2-number prompt-cache health
   invariant**: on every resumed turn, `first_call_cache_read` must stay within
   `max(5k tokens, 10%)` of the prior turn's final prompt (any shortfall exposes
   silent prefix, tool-list, or effort rewrites), and `fresh_input` after turn
   1 must stay near zero (spikes expose displaced cache breakpoints).
4. **Domain Invariant (`INV-NNNN`) & Degraded-Mode Transitions:** Calibration
   out-of-bounds, watchdog pre-bark warning, sensor bus recovery, circuit-breaker
   open, or stale-cache fallback.
5. **Security & Trust-Boundary Audit Events (Isolated Retention):** Secure-boot /
   OTA signature failures, debug-port (`JTAG`/`SWD`) unlock events, key
   rotation/provisioning, auth denials, and support break-glass access
   (go-to-market engineering requirements: security audit log, break-glass).

* **Strict Metric vs. Event Cardinality Split:** Keep time-series counters/histograms
  on **statically bounded enums/integers** (`<= ~200` series per metric; compact
  integer metric IDs on firmware). Put high-cardinality IDs (`device_pseudo_id`,
  `tenant_id`, `request_id`) in **Events/Spans**, bridging spikes via **Exemplars**.

---

## 4. Law 4 — Crash-Survivable Flight Recorders, Clock Anchors & Trace Debugging

Traces turn days of blind hardware/cloud guesswork (and timing-altering `printf`
heisenbugs) into 1-pass root-cause isolation:

1. **Monotonic Time + Retroactive UTC Anchoring:** Never trust wall-clock time at
   boot or across NTP/BLE jumps. Stamp spans and events with `(boot_id,
   monotonic_ticks)` (`CLOCK_MONOTONIC`, `mtime`, or a rollover-extended cycle
   counter), and emit a `ClockSyncAnchor { boot_id, mono_tick, utc_ns }` event
   whenever NTP, GNSS, or a companion phone syncs, so ingestion rebuilds exact
   UTC timelines afterwards.
2. **Crash-Survivable In-Memory Flight Recorder:** Continuously record cheap
   micro-spans (state-machine edges, lock waits, RPC hops, bus transactions)
   into a fixed-size circular ring buffer. On servers, desktop, mobile, and CLIs,
   keep it in RAM (`0` I/O cost when healthy) and flush **only** on error,
   latency breach, hang, crash, or a user `"Export Diagnostics"` /
   `--trace-dump`. Firmware keeps it in `.noinit` RAM
   ([device-intake.md](references/device-intake.md) §4).
3. **Cross-Boundary Causal Trace Bridging:** Propagate `128-bit` W3C
   `traceparent` across HTTP/gRPC/SQL (`/*traceparent*/`) and **Span Links**
   across async queues. Constrained buses carry a compact `cmd_seq` instead
   ([device-intake.md](references/device-intake.md) §4).

---

## 5. Law 5 — Privacy & Security by Construction (Devices to Cloud)

1. **Hardware & Location Identifiers Are Sensitive PII (go-to-market privacy
   requirements):**
   * Raw BLE/Wi-Fi MACs, serial numbers, IMEI/ICCID, nearby Wi-Fi BSSIDs / cell
     towers (precise geolocation), and raw physiological/audio streams are personal
     data. Correlate via **rotating/pseudonymous enrollment IDs** or salted HMACs
     decoupled from customer identity so GDPR Right-to-Erasure never requires
     rewriting immutable archives or reflashing hardware.
   * Wrap keys, PINs, Wi-Fi PSKs, tokens, and PII in `Secret<T>` / `Redacted<T>`
     types so neither structured loggers nor binary fault stack dumps leak secrets
     (scrub or exclude crypto key buffers from coredump RAM regions).
2. **Harden Ingress, Consent & Physical Extraction:**
   * **Default opt-in** for client/device usage telemetry (separating minimal
     safety-critical fault diagnostics where legally disclosed; honoring offline/
     air-gapped & `DO_NOT_TRACK=1` modes).
   * Authenticate device uploads, enforce **per-device rate/byte quotas** at the
     gateway (preventing one rogue/faulty unit from flooding fleet ingestion),
     ignore untrusted external `sampled=1` / `baggage` headers, and escape control/
     ANSI bytes against log/terminal injection.

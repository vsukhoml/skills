# Constrained-Device Telemetry Intake & Budgets (`specs-telemetry`)

Load this file for **Tier A** (firmware, bare-metal, RTOS) and, for §2–§3, for
**Tier B** (mobile, desktop, and edge clients). Cloud services and standard CLIs
(Tier C) never need it.

Never prescribe a constrained-device telemetry format or backend before locking
the three physical facts in §1–§3 (if an external decision desk is active, route
unresolved forks per the helmdesk decision-desk adapter of the spec-driven
development outer loop).

---

## 1. Memory, Storage & Execution-Context Constraints

* **RAM & NVS budget:** Exact bytes available for volatile ring buffers (`512 B`
  vs. `64 KiB` vs. `16 MiB`), `.noinit`/backup-SRAM presence, and non-volatile
  sector geometry/endurance.
* **Latency & `XIP` flash-stall hazards:** Identify whether events fire inside
  `NMI`/fast `ISR` (`< 1 µs`, lock-free), real-time control loops, or worker
  threads — and check whether erasing/writing internal Flash stalls CPU
  instruction fetch (**Execute-in-Place `XIP` stall**, which blocks interrupts
  for `10–100 ms` unless deferred to idle or written to external non-XIP
  QSPI/SPI flash or FRAM).

## 2. How Telemetry Is Retrieved & Stored Off-Device

* **Physical Bench / RMA Pull (Air-Gapped):** `JTAG/SWD` (`RTT`/`SWO`), `UART`
  dump, `USB` CDC/MSC, `CAN` UDS (`ISO 14229` DTCs), NFC/optical tap, or SD card.
* **Companion / Proxy Courier:** Opportunistic pull over `BLE GATT`, `USB`, or
  `Wi-Fi SoftAP` via a mobile/desktop app or service laptop (firmware needs
  zero IP/TLS stack — the companion app authenticates and forwards).
* **Field-Bus / Edge Concentrator:** `CAN` / `RS-485` / `Thread` / `LoRaWAN` ->
  local gateway -> backend.
* **Direct IP Stream:** `MQTT` / `CoAP` / `HTTPS` / `OTLP` directly to collector.

## 3. Telemetry Backend: Reuse Existing vs. Thin Adapter vs. Project-Specific

Record the choice through the outer loop's decision log; the reuse-vs-build
matrix in [telemetry-patterns-and-schemas.md](telemetry-patterns-and-schemas.md)
§2.5 lists each option's disqualifiers.

* **Default — Reuse existing backend:** Use standard collectors + existing
  metrics/logs/traces/crash stores (or an embedded fleet diagnostics platform)
  whenever standard OTLP/minidump/wide-event ingestion fits.
* **Preferred hybrid for constrained devices — Thin Stateless Ingest &
  Detokenizer Gateway -> Existing Backend:** Build *only* a small stateless
  edge adapter (`~300–600 LoC`) that authenticates devices, enforces quotas,
  detokenizes binary frames + symbolizes coredumps against `Build-ID` `.elf`
  files, anchors `(boot_id, mono_tick)` to UTC, and forwards standard OTLP /
  wide events / Parquet into your existing observability store.
* **Build a project-specific telemetry backend ONLY when concrete constraints
  disqualify existing stacks** (record as Tier 2 in the outer loop's decision
  log with explicit disqualifiers: air-gapped/on-prem/classified mandate,
  byte-billed satellite/LoRa/CAN-UDS custom transport, fleet
  cardinality/retention economics where generic SaaS per-span pricing exceeds
  columnar object/ClickHouse/DuckDB storage by `10–100x`, or closed-loop domain
  workflows such as automated RMA/warranty/OTA-rollback state machines driven
  directly by fault signatures).

---

## 4. Device Budgets, Fault Forensics & Flight Recorders

1. **Budget physical resources in `SPEC-NNNN`:**
   * **CPU & ISR latency ceiling** (e.g., `<= 50 cycles` per trace event in ISR).
   * **RAM & Non-Volatile Storage endurance:** Bound ring-buffer SRAM bytes and
     **rate-limit non-volatile Flash/EEPROM writes** (e.g., max `N`
     coredump/metric flushes per day + wear-leveled circular sectors so a crash
     loop cannot burn through `10,000` NOR flash erase cycles in an hour).
   * **Energy & Link MTU:** Piggyback client/firmware uploads onto existing
     radio wake windows (`BLE`, cellular, Wi-Fi), sizing frames to link MTU
     (`20–244 B` BLE, `8/64 B` CAN, metered LTE-M) rather than waking radios for
     chatty heartbeats.
2. **Reset-reason & fault registers:** Record the hardware **Reset-Reason
   register** at every boot (`Power-On`, `Brownout/Supply-Droop`, `Hardware
   Watchdog`, `Software Panic/Assert`, `Pin Reset`, `OTA Rollback` + active
   `A/B` slot), plus compact **fault state** on crash (PC, LR, SP, fault status
   registers like ARM `CFSR`/`HFSR`/`BFAR` or RISC-V `mcause`/`mepc`, active
   task ID, and pruned stack/register minidump).
3. **`.noinit` flight recorder:** Place the ring buffer in **uninitialized
   retention RAM (`.noinit` / backup SRAM)** guarded by a magic word + `CRC32`.
   When a hard fault or hardware watchdog resets the MCU, the bootloader/next
   boot validates the `.noinit` CRC, packages the pre-reset trace + fault
   registers into a wear-budgeted flash crash slot, and queues it for
   **store-and-forward** upload (acknowledging before erase).
4. **Correlation across constrained buses:** Across `BLE`, `USB`, `UART`, and
   `CAN`, propagate a compact `16/32-bit` **command correlation ID**
   (`cmd_seq`) and have the host/companion gateway stitch decoded firmware
   ring-buffer spans under the originating client/cloud `trace_id` — exporting
   a **single unified timeline** (e.g., **Perfetto `.pftrace` / Chrome Trace
   JSON / JSONL**) for 1-pass human and agent debugging.

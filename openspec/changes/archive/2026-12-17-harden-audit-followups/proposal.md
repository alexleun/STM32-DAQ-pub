# Proposal

## Why

The v0.2.0 audit found several low-risk hardening and observability gaps around
protocol validation, startup fault visibility, numeric console parsing, UDP
failure accounting and local data-gap detection. Protocol v6 itself remains
unchanged; acquisition logic is intentionally left untouched while the V6-01
trigger-to-DMA alignment question is investigated with evidence.

## What Changes

- **V6-02**: Host decoder and tools reject oversized/trailing-byte and
  truncated v4/v5/v6 datagrams; compile-time v6 datagram size is exact
  (32 + 1360 + 80 = 1472 bytes); add independent golden v6/v5 fixtures.
- **AUD-02**: `Net_Init()` failure fault persists through `UI_Init()` and stays
  visible without stopping ADC acquisition.
- **AUD-06**: Serial console validates numeric arguments (`stream start` port,
  `debug stall/txskip` ms, `SYNC RATE` label/rate) before narrowing/use;
  invalid commands leave active settings unchanged and supported rates are
  preserved.
- **AUD-07**: Split UDP failure accounting into `test_skip`,
  `pbuf_alloc_fail`, `udp_send_fail` and `link_unavailable`. Legacy `skip`
  keeps its existing meaning (sum of simulated skip, allocation failure and
  send failure; link-unavailable was not included and stays separate).
- **AUD-01 (host only)**: Detect acquisition timeline discontinuities from
  `sync_tick` gaps without changing Protocol v6. Treat confident forward gaps
  as acquisition timeline discontinuities, not UDP packet loss; preserve the
  existing `lost` counter semantics (sequence gaps). Handle 32-bit wraparound
  and explicit restarts separately; report unclassifiable discontinuities as
  unknown, with additive client/session/status metadata and events.
- **V6-01 (investigation only)**: Determine whether ignored or late ADC
  conversions can silently misalign analog/DIO frames and what hardware/HAL
  evidence can prove conversion acceptance. No ADC/DMA acquisition logic is
  changed in this release.
- Out of scope for this change: Protocol v6 wire changes, ADC/DMA acquisition
  rework, AUD-03/04/05/08-11 fixes, and the v0.2.1 release packaging itself.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-streaming`: strict version-specific datagram length validation and
  additive UDP outcome counters in `STATUS`.
- `daq-status-ui`: startup fault retention and checked console numeric parsing.
- `daq-host-app`: host-side acquisition timeline discontinuity detection and
  display.
- `daq-capture-session`: additive timeline discontinuity event log and metadata
  counts (CSV columns unchanged).

## Impact

- Firmware: `App/Src/net_udp.c`, `App/Inc/net_udp.h`, `App/Src/app.c`,
  `App/Src/ui.c`, `App/Src/clock_sync.c`.
- Host: `host/stm32daq/protocol.py`, new timeline helper, `client.py`,
  `session.py`, `sim.py`, `cli.py`, `interp.py`, `gui/main_window.py`, tests
  and fixtures.
- Docs/OpenSpec: protocol/host/programming/audit notes for strict decoder,
  STATUS counters, GUI/CLI gap indication and V6-01 investigation notes.
- No Protocol v5/v6 wire changes; legacy v4/v5/v6 decode and recordings remain
  valid.

# Design

## V6-02 — Strict packet lengths and fixtures

- `protocol.decode_packet()` computes `end = header_len + payload_bytes` and
  requires `len(data) == end`; `< end` remains "short payload" and `> end`
  raises `ProtocolError("trailing bytes")`. This rejects oversized datagrams
  that the v0.2.0 decoder silently accepted.
- No layout changes: v4 28-byte header/1388 B, v5 32-byte header/1392 B,
  v6 32-byte header + 1360 analog + 80 DIO = 1472 B.
- `net_udp.c` asserts exact 1472 bytes at compile time; runtime header fields
  and CRC coverage stay unchanged.
- Independent checked-in fixtures (raw bytes / hex) under
  `host/tests/fixtures/` are decoded and compared with expected values; tests
  do not build the fixture through `build_packet()` alone.

## AUD-02 — Fault persistence

- `App_Init()` records the `Net_Init()` result, calls `UI_Init()`, then calls
  `UI_SetFault("NET init")` when initialization failed (or equivalent explicit
  fault propagation that does not clear the fault). Acquisition startup order is
  not changed and acquisition continues running.

## AUD-06 — Checked numeric parsing

- Add a small shared helper (or per-file checked parser) that:
  - rejects empty strings, signs, non-decimal characters and trailing junk;
  - accumulates into `uint32_t` with overflow checks before narrowing;
  - accepts an explicit min/max range.
- Apply to serial `stream start [ip] [port]` (port 1024-65535 when present,
  default 5001 omitted), `debug stall <ms>`/`debug txskip <ms>` (existing
  missing-argument default preserved, range bounded), and `SYNC RATE <hz>`
  (positive `uint32_t`; existing preset enforcement on master/standalone
  unchanged). Re-audit existing `RATE` paths with the same checks.
- Invalid input prints an error and changes no port/rate/stall/skip state.

## AUD-07 — Separate UDP outcome counters

- Existing behavior in `Net_SendBlock()`:
  - `s_skipped` currently counts test-skip, `pbuf_alloc` failure and
    `udp_sendto` failure; link-down/non-streaming early returns are excluded.
- Preserve legacy `s_skipped` with exactly that meaning. Add
  `s_test_skip`, `s_pbuf_alloc_fail`, `s_udp_send_fail` and
  `s_link_unavailable`; increment matching specific counter and legacy total
  only for the original three categories. `link_unavailable` is counted when
  streaming is active but link is down/not available and a send attempt is
  rejected; it is never added to legacy `skip`.
- `NetStats` carries all counters. `STATUS` keeps existing fields/tokens and
  adds optional breakdown tokens (`skip=`, `test_skip=`, `pbuf_alloc_fail=`,
  `udp_send_fail=`, `link_unavailable=`); `STATUS` reply buffer is sized to
  avoid truncation. Simulator emits zero-valued breakdown tokens for parity.

## AUD-01 — Host timeline discontinuity detection

- New standard-library helper module `host/stm32daq/timeline.py` containing a
  pure `TimelineTracker` used by both `DaqClient` and `Session`.
- Inputs per block: `sync_tick` (or `None`), `tick_valid`, `frames`,
  `timestamp_ms`, `sequence`, `sample_rate_hz`, `role`.
- Semantics:
  - Blocks without a valid tick (v4, invalid flag) do not participate; the
    baseline resets so legacy streams produce no gap events.
  - `reset()` on client start/stop and first block establishes a baseline.
  - Expected next tick = `(previous_tick + frames) & 0xFFFFFFFF`; modular
    arithmetic handles tick wraparound.
  - Explicit restart/epoch: role change, sequence regression not explained by
    wraparound, or timestamp regression not explained by wraparound returns a
    `restart` event, sets a new baseline, does **not** count missing frames,
    and does not alter `lost`.
  - Confident forward gap: nonzero wrap-safe tick delta whose timestamp
    progression is consistent (within HAL-tick tolerance) returns
    `kind="gap"`, `missing_frames=tick_delta`; increments gap event count and
    missing frames.
  - Unclassifiable discontinuity (tick jumps but timestamp/sequence evidence is
    contradictory, e.g., unexplained backward/reset tick or inconsistent
    elapsed time) returns `kind="unknown"`, increments unknown counter, emits
    an explicit event/field, and re-anchors the baseline only after reporting
    it — never silently clears counters or reports fake missing frames.
  - `lost` in `DaqClient` remains purely a UDP header-sequence-gap counter;
    `sync_gap`/`missing_frames` are separate.
- Client `ClientStats` gains defaulted fields: `sync_gaps`, `missing_frames`,
  `timeline_unknown`, `timeline_restarts`. Snapshot returns them.
- Session `ingest()` runs the same tracker and writes `events.log` lines for
  gaps/unknown/restarts; `meta.json` `counts` adds `sync_gaps`,
  `missing_frames`, `timeline_unknown`, `timeline_restarts` (default 0). CSV
  columns/rows and legacy v4/v5 formats stay unchanged.
- CLI/console/interp and GUI status expose a `gap` indication (e.g.
  `gap=<sync_gaps>`), keeping existing `lost` label semantics.
- Simulator gets test hooks to advance tick/timestamp/sample index without
  sending (local gap; sequence continuous) and to drop packets while advancing
  sequence/tick/timestamp (network loss), enabling integration tests.

## V6-01 — Investigation only

- Produce a written investigation report covering:
  - Current trigger/DIO/ADC DMA half invariant and what happens if ADC1 only,
    ADC3 only, or both ignore a `SWSTART`.
  - Available STM32F746/HAL evidence (ADC EOC/EOS/OVR flags, HAL error state,
    DMA NDTR, trigger count vs DMA half phase) and whether any proves each
    conversion was accepted without unacceptable ISR work.
  - Diagnostic bench experiment with injected missed/late trigger using a
    diagnostic build/debugger, loopback/known signal, observing whether v0.2.0
    silently misaligns or faults.
  - Recommendation for a future acquisition change only; no changes to
    `acq.c`/DMA/ADC logic in this release.

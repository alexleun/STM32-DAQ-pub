# Tasks

## 1. V6-02 protocol and decoder hardening

- [x] 1.1 Tighten `host/stm32daq/protocol.py` `decode_packet()` to require exact datagram length (`len(data) == header_len + payload_bytes`), rejecting oversized/trailing bytes while preserving v4/v5/v6 valid decode; tighten `App/Src/net_udp.c` static assert to exact 1472 bytes; add independent golden v6 (1472 B) and v5 fixtures and regression tests for truncated/oversized/CRC/legacy compatibility; verify pytest and firmware build

  Done: `decode_packet()` rejects trailing bytes; `net_udp.c` asserts exact 1472 bytes; added `host/tests/fixtures/v6_packet_1472.bin` and `v5_packet_1392.bin` with golden decode/build tests plus oversized/truncated tests. Tightened exact-length checks in `tools/udp_receiver.py`, `tools/adc_check.py`, `tools/adc_skew.py` and `examples/quickstart/raw_udp.py` too. `pytest host/tests` passed (later 166 with timeline tests); firmware `.51` build passed (RAM 89944 B, FLASH 73820 B).

## 2. AUD-02 network init fault persistence

- [x] 2.1 Preserve `Net_Init()` failure fault through `UI_Init()` without changing initialization order or stopping successful ADC acquisition; add/perform startup fault regression verification and normal boot check

  Done: `App_Init()` captures `Net_Init()` result, calls `UI_Init()`, then reports `UI_SetFault("NET init")` when needed. Bench with temporary forced `Net_Init()` failure on DAQ-02 (COM5) showed persistent `FAULT: NET init`, LEDs fault path active, and serial `status` reported `acq : running produced=4388 ... errors=0` — ADC acquisition continued normally. Temporary fault injection was reverted; normal build check follows in final bench pass.

## 3. AUD-06 checked numeric console parsing

- [x] 3.1 Add checked unsigned decimal parsing and apply to serial `stream start` port, `debug stall/txskip` durations, `SYNC RATE` label/rate and audit `RATE` paths; reject empty/signed/junk/overflow/out-of-range inputs without changing settings; preserve supported rate presets and missing-argument debug default; add serial/UDP regression cases and run bench validation

  Done: added `App/Inc/num_parse.h` (`Num_ParseU32`) and applied it in `ui.c` (`stream start` port 1024-65535/default 5001, `debug stall/txskip` 0-3600000 ms/default 1000, `RATE`), `net_udp.c` (`START`/`RATE`), `clock_sync.c` (`SYNC RATE`), and `sig_gen.c`. Bench on DAQ-02: serial accepted valid port 5002, rejected 70000/65536/0/-1/abc/junk/extra tokens without changing destination; rejected malformed/range debug durations; missing debug arg still defaulted 1000 ms; rate/sync-rate invalid values rejected while rate stayed 10000/5000; UDP `RATE`/`START`/`SYNC RATE` accepted valid and rejected malformed/out-of-range values. (Serial bench commands were paced char-by-char because of pre-existing AUD-11 RX pacing limitation.)

## 4. AUD-07 separate UDP outcome counters

- [x] 4.1 Split UDP failure counters in `net_udp.c`/`net_udp.h`: `test_skip`, `pbuf_alloc_fail`, `udp_send_fail`, `link_unavailable`; preserve legacy `skip` total meaning (test_skip + pbuf_alloc_fail + udp_send_fail, excluding link_unavailable); add optional STATUS tokens with safe reply buffer size; update simulator/host parsing tests; verify fault injection/bench counters and legacy status compatibility

  Done: added separate counters and `STATUS` tokens (`test_skip`, `pbuf_alloc_fail`, `udp_send_fail`, `link_unavailable`) with a 320-byte reply buffer; detailed serial status shows the breakdown, compact status keeps legacy `skip`. Legacy `skip` still counts test skip + pbuf alloc fail + UDP send fail only; link unavailable is excluded. Simulator STATUS includes zero breakdown tokens and host tests assert parsing. Bench DAQ-02: `debug txskip 500` yielded `skip=125 test_skip=125 pbuf_alloc_fail=0 udp_send_fail=0 link_unavailable=0`; `debug linkdown` yielded `skip=0 test_skip=0 pbuf_alloc_fail=0 udp_send_fail=0 link_unavailable=271`. Host pytest 150 passed; firmware build passed (RAM 89960 B, FLASH 74312 B).

## 5. AUD-01 host-side sync_tick discontinuity detection

- [x] 5.1 Implement standard-library `host/stm32daq/timeline.py` tracker with wrap-safe continuous/gap/restart/unknown classification, separate from `lost` sequence semantics; add pure unit tests for continuous, gap, wraparound, restart/role change, unknown contradiction and v4/no-tick blocks

  Done: new `host/stm32daq/timeline.py` (`TimelineTracker`, `TimelineEvent`, `describe_event`). Classifies continuous, confident forward gap (timestamp-consistent), explicit restart (sequence/timestamp/role evidence), unknown discontinuity, ignores v4/tick-invalid blocks, handles 32-bit wrap; reports unknown rather than silently resetting or inventing missing frames. `host/tests/test_timeline.py` 9 unit tests passed.

- [x] 5.2 Integrate tracker into `DaqClient` (`ClientStats` fields) and `Session` (`events.log` + additive `meta.json` counts) with simulator local-gap/network-loss test hooks; add integration/session/recorder tests and preserve CSV and legacy v5 formats

  Done: `DaqClient` tracks timeline and exposes defaulted `ClientStats.sync_gaps`, `missing_frames`, `timeline_unknown`, `timeline_restarts`; `lost` unchanged (sequence gaps). `Session` logs `sync_tick gap ...` / `unknown sync_tick discontinuity ...` / `sync_tick restart ...` to `events.log` and adds the four count keys to `meta.json`; CSV headers/rows unchanged. Simulator hooks `inject_sync_gap(blocks)` (local gap, sequence continuous) and `drop_next_packets(count)` (network loss with sequence/tick advance). Integration tests cover local gap `lost=0`, network drop losing sequence+timeline, start/stop baseline reset, v6 session metadata/events/CSV, unknown/restart classification and v4 no timeline events. Host suite passed (166 tests).

- [x] 5.3 Expose timeline gap state in CLI/console/interp and GUI status bar without altering existing `lost` semantics; update docs for `sync_tick` gap vs sequence loss; run host suite

  Done: GUI status bar has separate `gap` label (`gap=<events>+?<unknown>`, tooltip with missing frames/unknown/restarts); CLI status line and capture summary show gap/missing/unknown/restarts; console interpreter `status` shows gap/missing/unknown; existing `lost` display unchanged. Updated `docs/UDP_PROTOCOL.md`, `docs/HOST_APP.md`, `docs/PROGRAMMING_GUIDE.md`. GUI/interp tests updated; full host suite 166 passed.

## 6. V6-01 trigger-to-DMA alignment investigation (no acquisition changes)

- [x] 6.1 Investigate current trigger/DIO/ADC DMA invariant, STM32F746/HAL acceptance evidence (EOC/EOS/OVR flags, HAL error state, DMA NDTR, trigger count vs DMA half phase), and analyze ADC1-only/ADC3-only/both ignored SWSTART cases; run diagnostic bench experiment with injected missed/late trigger if feasible and write investigation report with recommendation; do not modify `App/Src/acq.c` ADC/DMA acquisition logic

  Done: report at `docs/V6_ALIGNMENT_INVESTIGATION.md`. Confirmed by code/HAL review that DIO slot indexing advances independently of ADC acceptance and the existing duplicate-half check does not catch a single missed `SWSTART`; both-ADC miss can shift DIO vs analog silently, single-ADC miss can shift ADC1 vs ADC3 vs DIO silently. HAL ADC flags (`STRT`/`EOC`/`OVR`), DMA `NDTR`/half callbacks and trigger phase were identified as candidate evidence; ADC overrun IRQ has OVRIE enabled by HAL but no NVIC ADC vector enabled in `main.c`/`it.c`, and `HAL_ADC_ErrorCallback` only increments `s_dma_errors`. On-target missed-trigger injection was not added/run because it requires a diagnostic acquisition modification or test hook; normal v0.2.0 60 s bench and loopback were clean. No `App/Src/acq.c` ADC/DMA acquisition changes were made. Recommendation recorded for a future guarded-acceptance change plus injected-trigger tests.

## 7. Verification and summary

- [x] 7.1 Run incremental regression after each fix, then full host pytest/quickstart/openspec validation, firmware build/flash/bench checks for changed firmware paths; provide final summary of modified files, test results, remaining limitations before v0.2.1 release

  Final verification: `pytest host/tests` 166 passed; quickstart demo `proto=6` with DIO/CSV/meta OK; `openspec validate --specs --strict` 8 specs passed and `harden-audit-followups --strict` valid. Firmware built for `.50` (FLASH 74308 B) and `.51` (FLASH 74312 B), both flashed via SWD. DAQ-01 60 s v6 capture: 14999 packets, 599960 frames, 0 invalid, 250.0 pps, 10.00 kSPS/ch, monitor `drop=0 err=0`; DAQ-02 10 s: 2501 packets, 0 invalid, 250.1 pps, monitor `drop=0 err=0`. UDP `STATUS` on DAQ-02 includes `skip/test_skip/pbuf_alloc_fail/udp_send_fail/link_unavailable` untruncated. Real-board host timeline check on DAQ-02 with serial `debug txskip 500`: `end_gap=1`, `missing=5000`, `base_lost=end_lost=0`, `unknown=0`. `App/Src/acq.c`/acq headers/ring unchanged from v0.2.0 for V6-01. No v0.2.1 release/version/public sync performed yet.

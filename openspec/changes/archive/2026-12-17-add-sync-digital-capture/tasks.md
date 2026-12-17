# Tasks

## 1. Firmware acquisition

- [x] 1.1 Expose an ISR-safe `Dio_ReadPins()` (direct `GPIOE->IDR` mask) in `App/Inc/dio.h`/`App/Src/dio.c` and reuse it for `DIO READ`/status; verify `build.cmd` succeeds with no warnings

- [x] 1.2 Extend `AcqBlock` with `uint16_t dio[ACQ_BLOCK_FRAMES]`, sample DIO into the double-buffered slots in `Acq_TriggerFromISR()` (all roles), reset the slot index in `Acq_Start()`, copy the matching slot during merge/publish and extend `AcqRing_Push()` to copy both arrays; verify `build.cmd` succeeds and the map/RAM delta is within budget with no changes to the unrolled analog merge or priorities

  Build 2026-12-17: RAM 87048 -> 89944 B (+2896 B, 27.45% of 320 KB), FLASH 73804 B; no warnings; analog merge and TIM2/DMA priorities unchanged.

## 2. Firmware protocol and discovery

- [x] 2.1 Update `App/Src/net_udp.c` to protocol 6: keep the 32-byte header, set `payload_bytes=1440`, compute CRC and transmit the contiguous analog+DIO payload (1472-byte datagram), update the static size assert, and report `proto=6` + `dio=16` in `HELLO` while keeping 17 analog descriptors; verify `build.cmd` and inspect `HELLO`/packet fields on the bench once the host parser is updated

  Bench 2026-12-17: `HELLO` on both boards reports `proto=6 ... dio=16` with the 17 analog descriptors; raw sockets received 1472-byte datagrams (`version=6`, `payload_bytes=1440`, `frames=40`, `channels=17`, DIO trailer decodes). 60 s capture on DAQ-01: 14997 packets, 0 invalid, 250.0 pps; DAQ-02: 2497 packets/10 s, 0 invalid. Also fixed DIO frame alignment found by bench loopback: `Acq_Start()` now seeds DIO frame 0 for the initial conversion started by `HAL_ADC_Start_DMA()` and begins trigger indices at 1, so DMA halves complete with all 40 DIO words sampled.

## 3. Host protocol, client, recording and tools

- [x] 3.1 Extend `host/stm32daq/protocol.py` for v6: `PROTOCOL_VERSION=6`, v6 payload validation (`frames*(channels+1)*2`), DIO trailer unpack, `build_packet(dio=...)`, `LAYOUTS[6]`, `DeviceInfo.dio_bits` from HELLO; keep v1-v5 layouts; verify pytest cases for v6 round-trip, CRC over trailer, bad v6 trailer length, v5/v4 legacy decode and v5 CRC

- [x] 3.2 Add `SampleBlock.dio` decoding in `host/stm32daq/client.py` and v6 DIO frame emission in `host/stm32daq/sim.py` reflecting modeled pin state, output latch and injected external inputs; verify tests for v6 `block.dio`, legacy `None`, simulator injection and output loopback

- [x] 3.3 Extend `host/stm32daq/session.py`/`recorder.py`: v6 CSV `DIO` column appended after selected analog columns as four lowercase hex digits, `dio` metadata object (`bits=16`, pins `PE0-PE15`, column `DIO`, encoding `hex4`) and `csv.columns`; keep v4/v5 columns/meta unchanged; verify tests for v6 CSV header/rows, metadata, subset selection and v5 format

- [x] 3.4 Update `tools/udp_receiver.py`, `tools/adc_check.py`, `tools/adc_skew.py`, `examples/quickstart/raw_udp.py` and `host/tests/test_examples.py` for versions 1-6 (validate v6 trailer, decode analog slice, print DIO in receiver/raw example); verify tools/tests against a v6 simulator and packet fixtures for v5/v4 compatibility

  Verified against a v6 simulator: `udp_receiver.py` decoded v6 (0 invalid, `last DIO 0101`), `adc_check.py` decoded v6 (0 invalid), `adc_skew.py` parsed v6 capture; pytest covers legacy v4/v5 blocks. Also fixed `adc_check`/`adc_skew` to send `START <data_port>` for non-default data ports.

## 4. Host window and documentation

- [x] 4.1 Add `host/stm32daq/gui/digital.py` panel and a restorable **Digital inputs** dock in `main_window.py` showing D0-D15 and the 4-digit hex DIO word from the active board's latest frame, following board switches and showing an unavailable message for v4/v5; verify with offscreen tests for demo-mode updates, board switch, legacy message, View-menu restore and recording unaffected

- [x] 4.2 Refresh screenshots (`host/scripts/screenshot.py`, `screenshot_grid.py`, etc.) and update `docs/UDP_PROTOCOL.md`, `docs/HOST_APP.md`, `docs/PROGRAMMING_GUIDE.md`, `README.md`, `AGENTS.md`, `docs/PINOUT.md` and `docs/ROADMAP.md` (mark item 1) for v6 and the Digital inputs panel; verify documented snippets/commands against the simulator and tools

  Refreshed `docs/images/host-app.png` and `host-app-grid.png`; updated protocol/host/programming/pinout/README/AGENTS/roadmap/quickstart docs for v6 and the Digital inputs dock; verified `udp_receiver.py`, `adc_check.py`, `adc_skew.py` and quickstart demo against the v6 simulator.

## 5. Bench verification and integration

- [x] 5.1 Build and flash both boards (default `.50` and `-BoardIp 192.168.1.51`); verify `HELLO` reports `proto=6`/`dio=16`, 60-second v6 capture has 1472-byte datagrams, ~250 pps, 0 invalid, 0 board drops and no `ADC sync` faults

  Bench 2026-12-17 (DAQ-01 `.50`, DAQ-02 `.51`): both built and flashed via SWD; `HELLO` on both `proto=6 ... dio=16`. DAQ-01 60 s: 14997 packets, 599880 frames, 0 invalid, 250.0 pps, 10.00 kSPS/ch; monitor `ACQ 10000Hz blk=27499 drop=0 err=0`, no `ADC sync`. DAQ-02 10 s: 2497 packets, 0 invalid, 250.1 pps; monitor `ACQ 10000Hz blk=17500 drop=0 err=0`. Raw datagram length 1472 confirmed on wire.

- [x] 5.2 Wire PE0->PE8 loopback on DAQ-01 and toggle `DIO DIR`/`DIO OUT` while streaming; verify captured DIO frame words reproduce the expected transitions at the matching frame/tick, analog channels continue unchanged, and the stream sequence stays intact

  Bench 2026-12-17 on DAQ-01 with PE0-PE8 loopback: `DIO DIR 0001` + `DIO OUT` 0→1→0→1 while streaming produced clean DIO runs `0000` 3607 frames → `0101` 3537 → `0000` 3520 → `0101` 3496 (3 within-block transitions, no stale/glitch frames), sequence gaps none, invalid 0. Recorded CSV (`A0,A2` subset) header `time_s, sequence, frame, tick, A0, A2, DIO`, 14080 rows with strictly contiguous ticks, transitions at clean (sequence, frame, tick) rows, `meta.json` `dio={bits:16,pins:PE0-PE15,column:DIO,encoding:hex4}`; VREF stayed 1492-1499 and `drop=0 err=0`.

- [x] 5.3 Sanity-check shared-clock master/slave with v6 (arm/offset, aligned ticks), legacy v5 capture decode, the Digital inputs panel on demo and a real board, and capture CSV/meta DIO values against the live stream; record bench evidence in task notes

  Bench 2026-12-17: DAQ-01 master / DAQ-02 slave. Repeated `SYNC ARM` (3 arms) latched a stable offset `543` ticks with matching epochs; both tick counters advanced ~3028 ticks/0.3 s at rate 10000, both streamed v6 (`proto=6`, `dio=16`) at 249/248 pps with 0 invalid and DIO 40-word blocks; slave block ends aligned to the master tick axis within the 40-bit block phase (delta 18 ticks) and consecutive blocks advanced by 40 ticks; no faults; both restored to standalone. Legacy v5 decode/capture covered by simulator tests (`test_v5_packet_still_decodes`, `test_v5_recording_keeps_legacy_format`). Real-board Digital inputs dock followed loopback 0x0000→0x0101→0x0000 with D0/D8 set, View toggle hid/restored it, and demo-mode/board-switch/legacy-message tests pass; CSV/meta DIO columns matched live block `(sequence, frame)` values and `meta.csv.columns`.

- [x] 5.4 Run the full host regression suite (`python -m pytest host\tests`), quickstart examples and `openspec validate --specs --strict`; verify all pass and update release notes/backlog for the next beta

  `python -m pytest host\tests` → 144 passed; `python examples\quickstart\demo.py --seconds 1` → proto=6, DIO words, 18-column CSV incl. `DIO`, `dio` meta; `openspec validate --specs --strict` → 8 specs passed and `openspec validate add-sync-digital-capture --strict` valid. Bumped version to `0.2.0`, refreshed `RELEASE_NOTES.md` for v0.2.0 and updated `docs/ROADMAP.md`.

## Workflow follow-up

- Archive the change after bench verification and review, sync specs into `openspec/specs/`, update the public repo with sanitized docs, commit/push and verify public CI.
- Prepare the next beta release (`v0.2.0`) including updated firmware images for both addresses and release notes.

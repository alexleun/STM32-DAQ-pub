# Design

## Context

See `proposal.md` — Why. The current pipeline publishes `AcqBlock` from the
ADC DMA callbacks: 40 frames × 17 analog `uint16` = 1360 bytes, a 32-byte v5
header (with `sync_tick`), 1392-byte datagrams, 32-block SPSC ring. The 16 DIO
pins are GPIOE PE0-PE15; `dio.c` currently reads `GPIOE->IDR` only when
`DIO READ`/status runs. The host decodes packets in `stm32daq.protocol` and five
independent tools/examples also parse the wire format; every parser validates
`payload_bytes` against the version layout. A host-side KPI is keeping
backward compatibility with v4/v5 captures and parsers once updated.

## Goals / Non-Goals

**Goals:**

- Snapshot all 16 GPIOE pin levels at each trigger, aligned with the analog
  frame index and `sync_tick`.
- Carry the DIO data in one compact v6 packet that fits one Ethernet frame with
  no fragmentation, without changing the existing 32-byte header.
- Preserve v4/v5 host decoding and legacy capture files; record v6 DIO in CSV
  and `meta.json`, and show live digital inputs in the window.
- Keep trigger ISR and DMA callback timing within the existing 100 µs / merge
  budget; zero drops on the bench regression.

**Non-Goals:**

- Plotting digital waveforms in the analog trend (later; the panel and CSV are
  enough for this change).
- Edge timestamps, input-capture timers, pulse counters or protocol decoding.
- Adding digital channels to `HELLO` analog descriptors or to channel-scaling
  UI; the 16-bit word is a separate digital data plane.
- Changing the shared-clock, signal-generator, or DIO command behavior.

## Decisions

### V6 payload appends a contiguous DIO trailer

The v6 packet keeps the v5 32-byte header (`version=6`, `header_len=32`,
`channels=17`, `frames=40`, `payload_bytes=1440`, CRC over the whole payload).
Payload = the existing 1360-byte frame-major analog block followed by 40
little-endian `uint16` DIO words (one per frame, index 0..39, bit N = DION/PE N).
Total datagram = 32 + 1440 = **1472 bytes**, the maximum single UDP payload
under the 1500-byte IPv4 MTU.

Rationale: the trailer keeps the analog payload prefix byte-for-byte identical
to v5, lets `AcqBlock` store `samples[]` and `dio[]` adjacently for a single
copy, and keeps `unpack_frames()` working on the analog slice while a small
`unpack_dio_frames()` extracts the trailer. Interleaving 18 words per frame
would make every analog parser change its stride, and a separate packet would
lose frame alignment. `channels` remains the analog channel count (17);
`HELLO` adds a `dio=16` capability token and `proto=6`, and keeps the 17 analog
descriptors unchanged.

### Trigger-time sampling with double-buffered DIO slots

Expose an ISR-safe `Dio_ReadPins()` in `dio.c` that returns
`(uint16_t)(GPIOE->IDR & 0xFFFFu)`. In `Acq_TriggerFromISR()` (used by both the
TIM2 update ISR and the slave CLK EXTI path), sample the pins and write into a
two-slot array `s_dio_buffer[2][ACQ_BLOCK_FRAMES]` indexed by a
`volatile uint32_t s_dio_pos` counter modulo `2 * ACQ_BLOCK_FRAMES`:

- `HAL_ADC_Start_DMA()` starts one conversion by SWSTART before the first
  TIM2 trigger; that conversion is DMA frame 0, so `Acq_Start()` samples DIO
  for frame 0 into slot 0 index 0 and starts the trigger counter at index 1;
- triggers 1..39 fill slot 0 indices 1..39 alongside ADC DMA half 0;
- triggers 40..79 fill slot 1 indices 0..39 alongside ADC DMA half 1;
- the pattern repeats; `Acq_Start()` resets the slot to 0 and index to 1 to
  align with the first DMA half. (Bench loopback showed that starting at index
  0 left every block's frame 39 stale because the DMA half completed one
  trigger before that word was sampled.)

The DMA callbacks already publish half 0/1 when both ADC1 and ADC3 complete.
`acq_try_publish(half)` merges the analog half as today and copies
`s_dio_buffer[half]` into the block's DIO array before pushing the ring. The
slots are safe because the next write to a slot occurs 40 triggers (4 ms) after
its callback, while a double-half event already raises `ADC sync`. No HAL
configuration is performed in the ISR; direction/pull changes happen in the
main loop and a concurrent 16-bit IDR read returns one coherent pin sample.
The extra work in the trigger ISR is one aligned 16-bit load and store; the
merge adds an 80-byte copy. Keep the unrolled analog merge unchanged and
measure zero lost triggers / drops.

Alternative rejected: sampling DIO in the DMA callbacks only (block-end state)
would lose all transitions between callbacks; sampling in the main loop would
not align with ADC frames.

### Block and ring extension

`AcqBlock` gains `uint16_t dio[ACQ_BLOCK_FRAMES]` immediately after `samples[]`.
`AcqRing_Push()` takes the DIO pointer alongside samples and copies both into
the ring slot (or takes `const AcqBlock *`). The ring grows by 80 bytes/block
(2.56 KB for 32 blocks), well within the 320 KB RAM budget; verify `.bss` and
the LwIP heap map after linking.

### Firmware UDP and discovery

`net_udp.c` raises `NET_PROTOCOL_VERSION` to 6. `header.payload_bytes` =
`sizeof(block->samples) + sizeof(block->dio)` (1440); CRC covers that whole
contiguous payload and the PBUF copy writes both arrays; the static assert
becomes `sizeof(header) + sizeof(samples) + sizeof(dio) <= 1472`. `HELLO`
reports `proto=6`, `ch=17`, `frames=40` and `dio=16`; channel descriptors stay
unchanged. `STATUS`/control commands are unchanged.

### Host protocol, capture and tools

- `protocol.py`: `PROTOCOL_VERSION = 6`; v6 uses the same `HEADER_FMT_V5`
  header length/format; `decode_packet` validates v6 `payload_bytes ==
  frames * (channels + 1) * 2` (v1-v5 remain `frames * channels * 2`); add
  `unpack_dio_frames(payload, channels, frames)`; `build_packet(..., dio=...)`
  appends the trailer for v6; `LAYOUTS[6] = LAYOUTS[4]`; `DeviceInfo` carries
  `dio_bits` from `HELLO` (default 0 for legacy). `unpack_frames()` remains the
  analog unpacker; callers pass the analog slice for v6.
- `client.py`: `SampleBlock.dio: tuple[int, ...] | None`; v6 blocks decode the
  trailer, v4/v5 blocks leave `dio=None`.
- `sim.py`: emits v6 packets; each frame's DIO word comes from the modeled
  simulator pin state (`_dio_pins`) so output latch changes and injected inputs
  appear in the stream.
- `session.py`/`recorder.py`: for v6, append `DIO` after selected analog
  columns and write four lowercase hex digits per row; `meta.json` adds
  `dio: {bits: 16, pins: "PE0-PE15", column: "DIO", encoding: "hex4"}` and
  `csv.columns` includes `DIO`. `CsvSink` distinguishes the DIO column from
  analog `indices`; v5 columns/meta are unchanged.
- `gui/digital.py` + `main_window.py`: a `Digital inputs` dock with D0-D15 and
  a 4-digit hex word refreshed from the active board's latest `block.dio`;
  legacy blocks show an unavailable message. Add it to the View menu; keep
  per-board state via each `BoardSession.last_block`.
- Tools/examples: `tools/udp_receiver.py`, `adc_check.py`, `adc_skew.py` and
  `examples/quickstart/raw_udp.py` accept versions 1-6, validate the v6 trailer
  and skip/parse it appropriately (receiver prints DIO; ADC tools decode only
  the analog slice).
- Docs and screenshots: update `UDP_PROTOCOL.md` (v6 table/header/trailer,
  HELLO `dio=16`), `HOST_APP.md` (Digital inputs dock, CSV DIO column),
  `PROGRAMMING_GUIDE.md` (SampleBlock.dio / raw UDP), `README.md` and
  `AGENTS.md`, refresh screenshots, and mark item 1 in `docs/ROADMAP.md`.

### Verification strategy

- Host pytest: v6 protocol round-trip, CRC covering trailer, bad v6 length,
  legacy v5/v4 decode, client `SampleBlock.dio`, simulator injected/output DIO,
  CSV/meta DIO column, raw UDP / tool parsers, offscreen digital dock and
  demo-mode stream.
- Firmware build + flash both boards; 10 s/60 s capture with updated
  `udp_receiver.py` and host CLI: 1472-byte datagrams, 250 pps, 0 invalid,
  0 board drops, zero `ADC sync` errors.
- Bench loopback PE0→PE8 with `DIO DIR`/`DIO OUT` toggling during streaming:
  captured DIO frames reproduce the transitions while analog channels keep
  streaming; confirm the expected frame index/tick alignment.
- Shared-clock two-board check still aligns v5/v6 behavior; legacy v5 fixture
  and capture remain readable.

## Risks / Trade-offs

- **ISR/merge timing regression** → the only added ISR work is one `IDR` read
  and store; the merge adds an 80-byte copy. Keep the unrolled analog merge,
  keep TIM2 priority 4 and DMA priority 5, and run a 60 s zero-drop capture.
  If overhead appears, the DIO slots can be copied in a lower-priority
  callback, but measure first.
- **DIO configuration changes during a run** → a direction/pull command can
  change the pin state between two frames; the 16-bit IDR read is coherent and
  the next trigger sees the new configuration. Document that stream alignment
  is per trigger; no ISR-side locking of GPIO registers.
- **Exact maximum UDP payload** → 1472 bytes leaves no room for further v6
  trailer growth without changing the packet layout. That is acceptable now;
  future expansion must define v7/fragmentation or reduce frames.
- **Old parser/tool breakage** → v6 is a protocol bump; update all in-repo
  parsers and keep v4/v5 decoding in the host. Old third-party parsers must be
  updated or use the shipped host/tools; document the breaking change in
  release notes.
- **RAM/map growth** → 32 × 80 B plus two 80 B buffers; check the linker map
  and LwIP heap unchanged after build.
- **GUI cost** → the Digital inputs dock repaints 16 labels on the existing
  200 ms UI tick from the latest block; no extra socket traffic.

## Migration Plan

1. Implement and test host/tools for v6 before flashing v6 firmware; the host
   keeps accepting v4/v5 so mixed firmware fleets work with one host build.
2. Flash the new firmware; verify boot `HELLO proto=6 dio=16`, 1472-byte
   datagrams and bench loopback. Rollback by flashing the v0.1.0 image; host
   still reads v5.
3. Existing v4/v5 CSV+meta captures remain valid with no DIO column; v6
   captures add `DIO` and `dio` metadata. Update docs, roadmap and wiki on
   archive/public sync; publish as the next beta (`v0.2.0`) with release notes
   describing the v6 packet and updated tools.

## Open Questions

None. The trailer layout, 1472-byte size and 40-frame DIO word mapping are
fixed by this design.

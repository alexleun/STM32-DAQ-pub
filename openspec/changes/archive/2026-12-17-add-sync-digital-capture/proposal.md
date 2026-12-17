# Proposal

## Why

The board now has a 16-bit GPIOE digital port (`DIO0`-`DIO15`), but its inputs
are sampled only on demand with `DIO READ`. Analog waveforms are captured at
10 kHz with shared timestamps while digital states are not, so mixed-signal
measurements cannot correlate a relay, trigger, encoder or logic signal with the
analog channels. Capturing the DIO pins on every acquisition trigger makes the
board a mixed-signal instrument without adding any hardware.

## What Changes

- Sample all 16 DIO pin levels on **every 10 kHz trigger** (standalone, master
  and slave roles) and carry one 16-bit DIO word per frame in the acquisition
  block. DIO sampling runs in the trigger path and must not disturb trigger
  timing or lose blocks.
- Add **protocol version 6** (**BREAKING** for parsers that reject unknown
  versions): the 32-byte header is unchanged, the payload grows from 1360 to
  1440 bytes by appending a 40-word (80-byte) LE DIO trailer after the existing
  analog payload; CRC covers both. Datagram size is **1472 bytes**, still the
  maximum single UDP payload below the 1500-byte Ethernet MTU.
- `HELLO` reports `proto=6` and a `dio=16` capability while keeping the 17
  analog channel descriptors unchanged.
- Host `SampleBlock` exposes `dio` (one 16-bit word per frame); the client and
  tools accept v4/v5/v6. The simulator emits v6 DIO frames.
- Recordings add a `DIO` CSV column (four lowercase hex digits per frame,
  appended after selected analog columns) and a `dio` metadata object in
  `meta.json`. Existing v4/v5 captures and columns are unchanged.
- Add a **Digital inputs** panel/dock in the window showing D0-D15 and the
  current DIO word from the latest block for the active board; legacy streams
  show an unavailable message.
- Update the UDP receiver, ADC check/skew tools, quickstart raw-UDP example,
  protocol/host/programming docs and screenshots for v6.
- Out of scope: digital trace plotting in the analog trend, edge timestamps/
  pulse counters, and digital data in the old v4/v5 formats.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-acquisition`: every trigger samples the 16 DIO pin levels into the
  published block alongside the analog frames; digital sampling must not change
  the trigger rate, drop accounting or ADC timing.
- `daq-streaming`: protocol v6 carries the digital trailer; `HELLO` advertises
  `dio=16`; host and validation tools accept v4/v5/v6 while legacy layouts stay
  unchanged.
- `daq-capture-session`: v6 sessions record the `DIO` column and `dio`
  metadata while v4/v5 captures keep their existing format.
- `daq-host-app`: `SampleBlock` carries DIO samples, the simulator emits them,
  and the window shows a live Digital inputs panel for the active board.

## Impact

- Firmware: `App/Inc/acq.h`, `App/Inc/acq_ring.h`, `App/Src/acq.c`,
  `App/Src/acq_ring.c`, `App/Src/dio.c`/`dio.h` (ISR-safe pin read),
  `App/Src/net_udp.c` (v6 payload/trailer/CRC/HELLO), memory (~2.6 KB more ring
  data), docs/comments.
- Host: `host/stm32daq/protocol.py`, `client.py`, `sim.py`, `session.py`,
  `recorder.py`, `gui/digital.py` + `gui/main_window.py`, plus tests and
  screenshot generator.
- Tools/examples: `tools/udp_receiver.py`, `adc_check.py`, `adc_skew.py`,
  `examples/quickstart/raw_udp.py` (and tests/docs).
- Docs/OpenSpec: `UDP_PROTOCOL.md`, `HOST_APP.md`, `PROGRAMMING_GUIDE.md`,
  `PINOUT.md`/`AGENTS.md`/`README.md` notes, `docs/ROADMAP.md` status, wiki
  later.
- Bench: both boards reflashed; verify 1472-byte v6 datagrams, 60 s zero-drop
  stream, digital transitions captured via PE0->PE8 loopback, shared-clock
  compatibility, and host demo/recording.

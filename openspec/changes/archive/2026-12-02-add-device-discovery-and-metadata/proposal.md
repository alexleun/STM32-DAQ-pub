# Proposal

## Why

A host that talks to this board has to know, from source code, how many channels it
has, what they are called, what units they carry and at what rate. The datasheet
records this as limitation 5 ("no metadata in the stream"), and it is the first
thing that breaks when the firmware changes channel count: every capture tool
carries a hard-coded layout table keyed by protocol version.

Professional DAQs answer this with a capability query: ask the device what it is
and what it can do, then configure it. This change adds that control-plane
capability so the host stops guessing.

The data-frame format does **not** change. The sample rate already appears in every
packet header, and the layout does not change at run time, so a packet-format bump
would add nothing. This is a control-plane addition, not protocol v5 on the wire.

## What Changes

- Add **`HELLO`** (alias **`INFO`**): one UDP reply carrying the device identity,
  firmware and protocol revision, the current channel count, frame count and
  sample rate, and a **per-channel descriptor line** (index, name, unit, nominal
  scale).
- Add **`RATE <hz>`**: select the trigger rate at run time from the supported
  presets (10000, 5000, 2000, 1000 Hz) by reprogramming the TIM2 period, with a
  guard that the ADC scan still fits. Reply `OK RATE <hz>` or `ERR`.
- Expose the live rate in `STATUS`, in the packet header, and on the serial
  console (`rate <hz>` command).
- Host tools query `HELLO` and use the returned descriptors instead of their
  hard-coded layout tables, falling back to the table when `HELLO` is
  unavailable (older firmware).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-streaming`: the UDP control plane gains `HELLO`/`INFO` and `RATE <hz>`; a
  new requirement covers channel metadata and capability reporting; the host
  capture tool must use reported metadata when the device provides it.

## Impact

- **Firmware**: `net_udp.c` (two new commands, descriptor emission),
  `acq.c/h` (channel descriptor table, `Acq_GetRate`/`Acq_SetRate`),
  `ui.c` (report the rate, add a console `rate` command).
- **Protocol docs**: `docs/UDP_PROTOCOL.md`, `docs/DATASHEET.md`, `AGENTS.md`.
- **Host tools**: `udp_receiver.py` and `adc_check.py` query `HELLO` first.
- **Risk**: `RATE` reprograms TIM2 at run time, which bypasses the CubeMX-generated
  period. It is guarded by the same ADC-clock check `Acq_Init` uses, and rate
  changes are rejected while a stream is active to avoid a layout/rate race in
  the middle of a capture.
- **Not in scope**: runtime channel masking (the ADC rank count is owned by
  CubeMX), per-channel gain, and any change to the 28-byte data header.

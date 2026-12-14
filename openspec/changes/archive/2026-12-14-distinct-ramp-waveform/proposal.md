# Proposal

## Why

`ramp` and `triangle` currently produce the same symmetric shape. `ramp` only
exists as the legacy 122.07 Hz skew preset, while the one-way ramp is called
`saw`. That is confusing in the window and the console: operators expect
`triangle` to be symmetric and `ramp` to be a one-way ramp.

## What Changes

- `triangle` stays a symmetric triangle.
- `ramp` becomes a rising one-way ramp (low to high, then flyback).
- `saw` becomes a falling one-way ramp (high to low, then flyback).
- The skew preset used by `debug sig` and `tools/adc_skew.py` moves to
  `triangle` at 122.07 Hz, 2047 amplitude and 2048 offset, keeping the
  1 count/µs rising slope.
- Docs and the skew tool are updated for the new meanings. No packet or
  control-plane change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-signal-generator`: defines `triangle`, `ramp` and `saw` as distinct
  shapes and names `triangle` as the skew preset.

## Impact

- Firmware: `App/Src/sig_gen.c` (shape fills and preset), `App/Inc/sig_gen.h`
  and `App/Src/ui.c` (preset name).
- Host/tools: `tools/adc_skew.py` (requests `triangle`).
- Docs: `UDP_PROTOCOL.md`, `HOST_APP.md`, `AGENTS.md`.
- Bench: PA4 to A2/A3; no new wiring.

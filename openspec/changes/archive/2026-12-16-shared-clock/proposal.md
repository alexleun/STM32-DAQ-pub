# Proposal

## Why

Each board runs its own 10 kHz trigger and stamps blocks with its own uptime in
milliseconds. Two boards therefore produce "simultaneous" captures whose sample
instants differ by an unknown amount and whose time axes have no common origin.
For a two-board instrument this is the largest remaining measurement error: it
prevents channel-to-channel phase measurements, common-mode rejection tests and
any comparison that assumes the boards sample together.

A deterministic shared time base turns the fleet into one instrument. The chosen
transport is a short wired clock bus between boards: it is exact, cheap and does
not depend on network jitter.

## What Changes

- Add a per-board clock role: `standalone` (current behaviour, default),
  `master`, or `slave`.
- A **master** board emits a 10 kHz `CLK` square wave on a spare pin and an
  on-demand `SYNC` pulse on a second spare pin.
- A **slave** board triggers its ADC sequence from the `CLK` rising edge instead
  of its own TIM2, counts those edges, and latches the count on `SYNC`.
- Add `SYNC` control commands (`SYNC ROLE`, `SYNC ARM`, `SYNC STATUS`) to the
  UDP and serial command sets.
- Extend the sample packet header with a free-running `sync_tick` counter and
  clock flags. This is a **BREAKING** protocol change for third-party parsers
  that assume a fixed 28-byte header; the shipped host reads `header_len` and
  keeps accepting v4.
- The host shows each board's role and tick offset, provides an `Arm sync`
  action, and writes the shared clock mapping into `meta.json`.
- Record a clock-loss fault when a slave stops receiving edges.
- The clock bus is two 3.3 V wires plus ground between the boards. The master
  drives both; slaves only listen.

## Capabilities

### New Capabilities
- `daq-clock-sync`: clock roles, the CLK/SYNC bus contract, sample-tick
  semantics, arming and offset calculation, and loss-of-clock handling.

### Modified Capabilities
- `daq-acquisition`: acquisition may be triggered by the external CLK edge, and
  every published block carries the trigger count.
- `daq-streaming`: packet version 5 adds `sync_tick` and clock flags; the
  control plane adds the `SYNC` commands.
- `daq-host-app`: per-board clock role and arming, offset display, and a sync
  report covering all boards.
- `daq-capture-session`: `meta.json` records the clock role, offsets and tick
  anchor so two captures can be aligned later.
- `daq-status-ui`: the serial console gains `sync` commands and reports clock
  state; clock loss uses the existing fault indication.

## Impact

- Firmware: `App/Src/acq.c` (trigger source, edge counting), new
  `App/Src/clock_sync.c`, `App/Src/net_udp.c` (header v5, `SYNC` commands),
  `App/Src/ui.c` (console), `DAQBoard.ioc` (CLK/SYNC pins, EXTI, optional timer
  output), `Core/` regeneration through CubeMX.
- Host: `protocol.py` (v5 header, `sync_tick`), `client.py` (`sync` commands),
  `session.py`/`recorder.py` (clock metadata), `interp.py`, `sim.py`,
  `gui/main_window.py` (role, Arm sync, report).
- Tools/docs: `UDP_PROTOCOL.md`, `HOST_APP.md`, `PINOUT.md`, `BOARDS.md`.
- Bench: two boards wired CLK/SYNC and a common test signal on both; no extra
  equipment beyond two jumper wires.
- Out of scope: PTP/IEEE 1588, cable-free synchronisation, a third clock source,
  and cross-board alignment without the wired bus.

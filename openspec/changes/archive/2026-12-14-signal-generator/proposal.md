# Proposal

## Why

The board has a 12-bit DAC on PA4, and the firmware already drives it with a
fixed hardware triangle for the `debug sig on` bench hook. Operators cannot
choose the waveform, frequency, amplitude or offset, and the hook is not
reachable from the window. A proper on-board signal source makes the DAQ
self-testing: loopback checks, channel skew, filter response and calibration can
be run with no external generator.

It also supplies the common stimulus that the shared-clock change needs to
verify alignment between boards.

## What Changes

- Replace the fixed triangle with a table-driven signal generator on DAC1_OUT1
  (PA4): `sine`, `triangle`, `ramp`, `square`, `saw` and `dc`.
- Frequency selectable from **1 Hz to 10 kHz** in 0.1 Hz steps; amplitude and
  offset in 12-bit DAC counts, with a full-scale guard.
- Amplitude and offset also shown in volts using the nominal 3.3 V reference;
  the operator can edit either representation.
- Off at boot and after reset. `SIG OFF` stops the DAC and leaves PA4 at 0 V.
- New `SIG` control commands on both the UDP control plane and the serial
  console: `SIG`, `SIG ON|OFF`, `SIG WAVE <name>`, `SIG FREQ <hz>`,
  `SIG AMP <counts>`, `SIG OFFSET <counts>`, `SIG RESET`.
- The host gains a `sig` console command and **Tools → Signal generator...**
  with wave, frequency, amplitude, offset and On/Off, applying to the active
  board and persisted as the last-used settings.
- The simulator answers `SIG` so demo mode and the tests cover the dialog.
- Keep `debug sig on|off` as a compatibility alias. The old 1 count/µs
  hardware triangle becomes the `ramp` preset at 122.07 Hz, which has the same
  slope; `tools/adc_skew.py --mode ramp` is updated to request it explicitly.
- Document the PA4 pin, the DAC buffer range and the loopback wiring.
- Only one analog output: DAC1_OUT2 is PA5, which is analog input A6 on this
  board, so the fleet keeps all fifteen inputs and uses PA4 alone.

## Capabilities

### New Capabilities
- `daq-signal-generator`: waveform set, frequency/amplitude/offset limits,
  on/off and reset behaviour, control-plane and console commands, and the
  accuracy the generated signal must meet.

### Modified Capabilities
- `daq-host-app`: the signal-generator dialog, the `sig` console command and
  persistence of the last-used settings.
- `daq-status-ui`: the serial console reports generator state and the command
  interface includes the `SIG` commands.
- `daq-streaming`: the UDP control plane lists the `SIG` commands and their
  replies.

## Impact

- Firmware: `App/Src/sig_gen.c` (table generation, TIM6/DMA), new command
  handling in `net_udp.c` and `ui.c`, `DAQBoard.ioc` (DAC trigger source and
  DMA, TIM6), `Core/` regeneration through CubeMX.
- Host: `interp.py`, `client.py`, `sim.py`, `gui/signal.py` (new dialog),
  `gui/main_window.py` (menu action), `gui/config.py` (last settings), tests.
- Tools/docs: `tools/adc_skew.py`, `UDP_PROTOCOL.md`, `HOST_APP.md`,
  `PINOUT.md`, screenshot.
- Bench: oscilloscope or a second ADC channel on PA4; loopback to A2/A3 for
  skew and frequency checks.
- Out of scope: arbitrary/imported waveforms, frequency sweeps, external
  modulation, a second analog output, and audio-band performance guarantees
  beyond the stated tests.

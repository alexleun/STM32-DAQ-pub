# Proposal

## Why

The DAQ is a bench instrument for analog signals, a PA4 test output and shared
clock, but it has no general-purpose digital lines. Real setups need to trigger
an external instrument, read a switch or contact closure, or drive a relay or
mux. The pin audit finds **65 free GPIO lines**, including the complete 16-bit
GPIOE port (PE0-PE15), so a useful digital I/O port can be added without
displacing any analog channel, Ethernet, USB, serial, clock-sync or generator
pin.

## What Changes

- Expose **GPIOE (PE0-PE15)** as one 16-bit digital I/O port `DIO0`-`DIO15`
  (bit 0 = PE0), with each line independently selectable as a push-pull output
  or an input with pull-down, pull-up or no pull.
- Safe boot/reset state: all 16 lines are inputs with pull-down and the output
  latch is zero. A `DIO RESET` command restores that state.
- Add a `DIO` command family to the UDP control plane (port 5000) and the serial
  console: `DIO`/`DIO STATUS`, `DIO DIR <mask>`, `DIO OUT <mask>`,
  `DIO SET <mask>`, `DIO CLR <mask>`, `DIO READ`, `DIO PULL <mode>` and
  `DIO RESET`. Masks are 16-bit hexadecimal; invalid commands return an error
  and change nothing.
- Accept `DIO` commands while streaming without stopping, restarting or
  renumbering the sample stream. Digital inputs are read on demand through the
  control plane; they are not added to the sample packet.
- Add host support: a `DaqClient` API, the same `dio` commands in the console
  and CLI, a simulator model for demo mode, and a Digital I/O dialog for the
  active board in the window.
- Document the pinout, 3.3 V CMOS electrical limits, UDP/serial command grammar
  and host API.
- Out of scope: a second digital port, digital inputs in the 10 kHz sample
  stream, edge counters/PWM/quadrature modes, and 5 V level shifting.

## Capabilities

### New Capabilities

- `daq-digital-io`: the 16-bit GPIOE port mapping, safe startup state,
  per-line direction and output latch, pin sampling and pull selection, and
  the shared `DIO` command grammar.

### Modified Capabilities

- `daq-streaming`: the UDP control plane accepts `DIO` commands during an
  active stream and on an idle board without affecting the sample stream.
- `daq-status-ui`: the serial console accepts the `DIO` commands, lists them
  in `help`, shows the port state in `status`, and rejects bad arguments
  without changing the outputs.
- `daq-host-app`: the host client, console/CLI and simulator support digital
  I/O, and the window provides a Digital I/O dialog for the active board.

## Impact

- Firmware: new `App/Src/dio.c` and `App/Inc/dio.h`; `App/Src/net_udp.c`
  (control commands); `App/Src/ui.c` (serial commands, help, status);
  `App/Src/app.c` if initialization is wired there; `DAQBoard.ioc` gains
  PE0-PE15 as pull-down inputs with `DIO0`-`DIO15` labels and is regenerated
  with `cubemx.cmd`.
- Host: `host/stm32daq/client.py` (`DaqClient` DIO API), `interp.py`, `cli.py`,
  `sim.py`, `gui/dio.py` and `gui/main_window.py` (dialog and Tools menu).
- Docs: `docs/PINOUT.md`, `docs/UDP_PROTOCOL.md`, `docs/HOST_APP.md`,
  `docs/PROGRAMMING_GUIDE.md`, `AGENTS.md`, `README.md`.
- Verification: pytest host tests plus a bench loopback, input-level,
  pull-mode, streaming-independence and serial-console check; no new hardware.

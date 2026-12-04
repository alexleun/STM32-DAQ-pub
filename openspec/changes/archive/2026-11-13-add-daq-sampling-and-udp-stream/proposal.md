# Proposal

## Why

The board currently runs only a bring-up demo (LEDs, button, UART). The LAN cable is
now connected and the next step is a real DAQ path: acquire analog data at a known
rate, buffer it safely, and stream it to a PC for capture and analysis. Doing this
now turns the project from a board bring-up into a measurable end-to-end platform
and gives the AI-assisted workflow a hardware-verifiable target.

## What Changes

- Add a **self-contained acquisition BSP** that configures ADC1, TIM2, and DMA2
  directly in application code. ADC1 scans A0 (PA3/IN3), A1 (PC0/IN10),
  A2 (PC3/IN13), VREFINT (IN17), and the internal temperature sensor (IN18) at
  12-bit resolution. TIM2 paces the ADC at 10 kHz and DMA2 runs in circular
  mode.
- Add a **lock-free single-producer/single-consumer block ring buffer** between the
  DMA ISR and the main loop, with explicit overrun accounting.
- Add **bare-metal LwIP (NO_SYS=1)** over the on-board LAN8742A PHY, with a static
  address `192.168.1.50/24`, gateway `192.168.1.1`, and a locally administered MAC.
- Add a **UDP control plane** on port `5000`: `START`, `STOP`, and `STATUS`
  commands; the board streams binary sample packets to the requester's address on
  port `5001`.
- Add a **binary packet format** with magic, version, sequence number, timestamp,
  channel count, frame count, and a payload of interleaved `uint16` samples; drop
  the incoming block when the ring buffer is full and count the loss.
- Keep the existing LED/button demo and add **UART diagnostics** every 2 s:
  sampling rate, blocks produced/consumed, overruns, UDP packets sent, and link/IP
  state.
- Add a **status UI**: LD1 as a 1 Hz system heartbeat, LD2 as acquisition
  activity, LD3 as link/stream state (off = link down, blink = link up, solid =
  streaming, fast blink = fault). Provide a boot banner, a periodic compact
  status line, an optional ANSI dashboard, and a line-based UART CLI with
  `help`, `status`, `stream start|stop`, `ui compact|dashboard`, and `reset`.
  The user button toggles compact/dashboard; a long press prints `help`.
- Add a **Python host tool** that sends `START`/`STOP`, validates packet framing and
  sequence continuity, reports throughput/loss, and can write a CSV capture.
- Add a **build-time per-board IPv4 option** (`build.cmd -BoardIp 192.168.1.51`)
  so each DAQ board can be flashed with a unique static address without DHCP.
  Derive each board's MAC from the MCU UID so multiple boards can share one LAN.
- Add a **host static-IP helper** for isolated DAQ LANs without a DHCP server,
  leaving Wi-Fi/DHCP untouched.
- Integrate CubeMX-generated LwIP and LAN8742 sources into the existing CMake
  build, update `DAQBoard.ioc` for LwIP, and add a repeatable CubeMX headless
  regeneration helper. The acquisition BSP stays in `App/` so its timing and
  buffer layout remain explicit and reviewable.
- Track implementation phases in OpenSpec tasks: acquisition first, then Ethernet
  streaming, then host verification.

## Capabilities

### New Capabilities

- `daq-acquisition`: deterministic multi-channel ADC sampling with timer triggering,
  DMA double buffering, a loss-aware block ring buffer, and acquisition diagnostics.
- `daq-streaming`: bare-metal Ethernet/LwIP bring-up, UDP control and data plane,
  packet framing, and stream backpressure/loss behavior.
- `daq-status-ui`: on-board LED semantics, serial status presentation, interactive
  CLI commands, and button-driven display control.

### Modified Capabilities

<!-- None: this is the first set of specs for the project. -->

## Impact

- `DAQBoard.ioc` updated for LwIP (NO_SYS), and CubeMX-generated `Core/`,
  `LWIP/`, `Middlewares/Third_Party/LwIP`, `Drivers/BSP/Components/lan8742`.
- `App/` gains an acquisition BSP, ring buffer, streaming, status UI, and
  diagnostics modules.
- `CMakeLists.txt` gains LwIP/BSP sources and include paths.
- `scripts/` gains a CubeMX regeneration helper and host/board verification helpers.
- New `tools/udp_receiver.py` for PC-side validation.
- Existing LED/button/UART behavior is preserved; the USART3 console remains the
  primary human-readable diagnostic channel.
- No FreeRTOS, TCP/HTTP, SD logging, calibration, or multi-board synchronization in
  this change.

## Assumptions

- Analog inputs are the NUCLEO Arduino headers A0-A2 (PA3, PC0, PC3); A3-A5 are
  ADC3-only on this board and are deferred.
- The trigger rate is 10 kHz; each channel therefore produces 10 kSPS.
- The board uses static IPv4 `192.168.1.50/24`; the PC is `192.168.1.106`.
- The host starts the stream; the board does not broadcast or scan the subnet.
- LwIP runs bare-metal (`NO_SYS=1`) with the raw UDP API.
- The serial console defaults to a scrolling compact status line; the ANSI
  dashboard is opt-in so it works in simple terminals.

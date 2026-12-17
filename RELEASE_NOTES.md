# STM32-DAQ v0.2.0

Second public beta of the **STM32-DAQ**: a bare-metal, 17-channel Ethernet DAQ
for the **NUCLEO-F746ZG** (STM32F746ZGT6), with synchronous digital capture on
every trigger, a shared clock bus, 16-bit digital I/O, a PA4 test-signal
generator and a Windows host application.

## What's new in 0.2.0

- **Protocol v6 — synchronous digital capture.** GPIOE PE0-PE15 (DIO0-DIO15) are
  sampled on every 10 kHz acquisition trigger and sent in the same block as the
  17 analog channels. Each 32-byte-header datagram carries a 1360-byte analog
  payload plus an 80-byte DIO trailer (40 little-endian `uint16` words, one per
  frame, bit N = DIO<N>/PE<N>): 1440 payload bytes, **1472-byte datagram**, CRC
  over the full payload. DIO and analog samples share the same frame/tick axis.
- **Host recording and display for DIO.** Protocol v6 captures append a `DIO`
  column (four lowercase hex digits) after the selected analog columns and add a
  `dio` descriptor to `meta.json` (`bits=16`, pins `PE0-PE15`, column `DIO`,
  encoding `hex4`). The main window has a restorable **Digital inputs** dock
  showing D0-D15 and the 4-digit hex word for the active board's latest frame;
  legacy streams show it as unavailable.
- **Discovery** reports `proto=6` and `dio=16` in `HELLO` while keeping the 17
  analog channel descriptors unchanged.
- **Compatibility:** the host, CLI, tools and examples decode v1-v6 (v5/v4
  captures keep their existing CSV/meta layout without a `DIO` column). A
  parser written only for v5 will reject the v6 version/trailer and must be
  updated. The v0.2.0 firmware still supports `RATE`, shared clock, `DIO`
  commands, `SIG` and the serial status UI.

## Download

Two release assets are attached:

**`STM32-DAQ-0.2.0-win64.zip`** — portable Windows x64 host application and CLI.
Extract it and run `STM32-DAQ.exe` (window) or `daq.exe` (CLI). No Python
installation is needed for the packaged host tools.

**`STM32-DAQ-firmware-0.2.0.zip`** — prebuilt firmware for the NUCLEO-F746ZG
with the default board address **`192.168.1.50`**.

**`STM32-DAQ-firmware-0.2.0-192.168.1.51.zip`** — the same firmware image built
for the second fleet member address **`192.168.1.51`**.

Each firmware ZIP contains `STM32_DAQ.bin` (copy to the `NOD_F746ZG` MBED
drive), `STM32_DAQ.hex` (STM32CubeProgrammer/SWD), `STM32_DAQ.elf`,
`SHA256SUMS.txt`, a flash README naming the board address, `LICENSE` and
`THIRD_PARTY_NOTICES.md`.

Quick firmware flash without building:

1. Pick the ZIP matching your board's address.
2. **MBED drive:** connect USB, copy `STM32_DAQ.bin` to `NOD_F746ZG`, wait for
   the board to reset.
3. Or **SWD:** `STM32_Programmer_CLI -c port=SWD -w STM32_DAQ.hex -v -rst`.
4. Verify with `ping 192.168.1.50` (or `.51`) or `monitor.cmd` (115200 8N1).

The release also includes source archives; firmware sources build from the
checkout after `fetch-deps.cmd` copies the ST HAL/CMSIS/LwIP libraries from
your local STM32CubeF7 package. Rebuild the firmware ZIP for a different board
address with `scripts/package-firmware.ps1 -BoardIp <ip>`.

## Firmware highlights

- **17-channel analog acquisition** at **10 kHz** (10 kSPS per channel,
  170 kSPS aggregate): A0-A14, VREFINT and die temperature, 12-bit counts,
  40-frame blocks.
- **Synchronous 16-bit DIO capture** at the same 10 kHz trigger (protocol v6):
  one DIO word per frame, captured in the trigger ISR from `GPIOE->IDR` and
  merged into the block alongside the analog samples.
- **ADC1 + ADC3** triggered on the same 10 kHz timebase, DMA2 Stream 0/1
  circular, paired and merged into a 32-block SPSC ring with explicit drop
  accounting.
- **Protocol v6 UDP stream**: 32-byte header, sequence, timestamp, sample rate,
  `sync_tick`, CRC-16/CCITT payload protection, 1440-byte payload including the
  DIO trailer, **1472-byte datagrams**. The host still accepts v1-v5.
- **Shared clock bus** on PA0 (CLK) / PF14 (SYNC) / GND: master/slave roles,
  `SYNC ARM`, per-board trigger latch, `offset = master_tick - slave_tick`,
  and reset-only `SYNC CLOCK` fault on loss. Bench residual sample skew is
  about 3.8 µs.
- **16-bit digital I/O** on GPIOE PE0-PE15 = DIO0-DIO15: per-line direction,
  output latch, input pull selection, pin readback, safe boot (all inputs
  pull-down), `DIO` commands on UDP and serial, independent of streaming.
  3.3 V CMOS only.
- **PA4 signal generator** (DAC1 + TIM6/DMA): sine, triangle, ramp, square,
  saw and DC, 1 Hz-10 kHz, off after reset.
- **Runtime trigger rate** selection: `RATE 10000|5000|2000|1000`.
- **Discovery**: `HELLO` reports firmware, rate, clock role, `dio=16` and one
  descriptor per analog channel.
- **Bare-metal LwIP (`NO_SYS=1`)** on LAN8742A; static IPv4/netmask; UID-derived
  unique MAC address per board.
- **LED status** and an interactive serial console (115200 8N1 via ST-LINK VCP)
  with fault, ring-stall, TX-skip and link-down test hooks.
- **CubeMX-owned hardware configuration** in `DAQBoard.ioc`; OpenSpec specs and
  archived changes document the behavior.

## Host application highlights

- **PySide6 window**: scrolling trend, channel list, numeric values, **Digital
  inputs** dock, console, per-board View/Log selection, channel labels and
  display scaling, temperature offset, and network diagnostics.
- **Multi-board sessions**: one tab per board, Tabs / Grid / Overlay layouts,
  per-board recording folders, shared-clock role selection, `Arm sync`,
  offsets and clock-fault warnings.
- **Recording**: `data.csv` + `meta.json` + `events.log`; per-board logged
  channel subsets; `tick` column for v5/v6 streams; `DIO` column and `dio`
  metadata for v6; clock metadata for aligning captures.
- **Signal generator** and **Digital I/O** dialogs for the active board;
  the main-window status bar shows the active board's DIO configuration
  continuously.
- **Demo mode** runs the built-in loopback simulator with no hardware (v6
  protocol, DIO outputs/inputs modeled).
- **CLI** (`daq`): `info`, `check`, `monitor`, `capture`, `rate`, `sync`,
  `sig`, `dio`, `ui`.
- **Python core** (`stm32daq`) is standard-library-only; Qt is an optional
  `[gui]` extra. Programming guide, runnable quickstart demos, 144 host tests
  and a Windows CI workflow are included.

## Quick start

1. Flash `STM32_DAQ.bin` from the matching firmware ZIP to the `NOD_F746ZG`
   MBED drive (or use the `.hex` with STM32CubeProgrammer). Choose the `.50`
   default image or the `192.168.1.51` image.
2. Extract `STM32-DAQ-0.2.0-win64.zip`.
3. Connect the NUCLEO-F746ZG by USB (ST-LINK) and Ethernet; set the wired NIC
   to `192.168.1.106/24` (no DHCP needed).
4. Run `STM32-DAQ.exe` (or `daq.exe`), connect to `192.168.1.50` (or `.51`),
   then Start. Without a board, press **Demo**.

Firmware build from source:

```bat
fetch-deps.cmd
build.cmd
flash.cmd
monitor.cmd -Seconds 10
python tools\udp_receiver.py --seconds 10
```

## Documentation

- [Wiki](https://github.com/alexleun/STM32-DAQ-pub/wiki)
- [README](https://github.com/alexleun/STM32-DAQ-pub/blob/main/README.md)
- [Host Application manual](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/HOST_APP.md)
- [Programming Guide](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/PROGRAMMING_GUIDE.md)
- [UDP Protocol](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/UDP_PROTOCOL.md)
- [Pinout](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/PINOUT.md)
- [Contributing](https://github.com/alexleun/STM32-DAQ-pub/blob/main/CONTRIBUTING.md)

## Known limitations / notes

- This is a **beta** release; the host application is `v0.2.0` and behavior
  may change before 1.0.
- The portable host package targets Windows x64. The Python core and CLI also
  run from source on other platforms.
- Protocol v6 expands the data datagram from 1392 to 1472 bytes (the maximum
  single UDP payload under a 1500-byte IPv4 MTU). Third-party parsers must
  handle the 80-byte DIO trailer and the `payload_bytes=1440` value.
- The board streams to one host destination at a time (use `START <port>` for
  multiple boards).
- The prebuilt firmware images target board IPs `192.168.1.50` and
  `192.168.1.51`; build from source or rerun
  `scripts/package-firmware.ps1 -BoardIp <ip>` for another address. The public
  repository does not redistribute ST HAL/CMSIS/LwIP sources; run
  `fetch-deps.cmd` before building firmware.
- `STATUS` does not include the board receive-ring drop counter; use the
  serial status line or `monitor.cmd` to inspect board-side drops.
- Digital inputs are configuration/readback (`DIO READ`) and synchronous v6
  stream samples; legacy v4/v5 firmware streams do not carry the DIO trailer.
- Clock roles persist across reset in RTC backup registers but reset to
  standalone on a power cycle.
- GPIO lines are **3.3 V CMOS only**; analog inputs are not 5 V tolerant.
- The shared clock fault (`SYNC CLOCK`) is reset-only; reconnect the clock wire
  and reset the board before re-arming.

## License

Original project code is released under the **MIT License**; see
[LICENSE](https://github.com/alexleun/STM32-DAQ-pub/blob/main/LICENSE).
Third-party notices and local ST library setup are described in
[THIRD_PARTY_NOTICES.md](https://github.com/alexleun/STM32-DAQ-pub/blob/main/THIRD_PARTY_NOTICES.md).

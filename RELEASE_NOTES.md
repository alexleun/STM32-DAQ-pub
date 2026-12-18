# STM32-DAQ v0.2.2

Host-focused beta release of the **STM32-DAQ**: a bare-metal, 17-channel
Ethernet DAQ for the **NUCLEO-F746ZG** (STM32F746ZGT6), with synchronous digital
capture on every trigger, a shared clock bus, 16-bit digital I/O, a PA4
test-signal generator and a Windows host application.

**Firmware and Protocol v6 are unchanged from v0.2.1 in this release.** The
wire layout remains 32-byte header + 1360-byte analog payload + 80-byte DIO
trailer = 1440 payload bytes / 1472-byte datagram, and host/tools continue to
decode v4/v5/v6 streams and recordings. The prebuilt firmware images from
v0.2.1 remain current and are attached to this release.

## What's new in 0.2.2

### GUI waveform performance

- **Measured optimization of the live trend path.** `TrendBuffer` now mirrors
  its backing storage so `ordered()` returns views without copying the full
  50,000-frame history after wrap. Curves are peak-downsampled (bucket min/max
  with original timestamps) over the visible 5 s window to roughly plot pixel
  width, hidden/unchanged curves skip redundant `setData()` calls, and block
  handoff to the Qt thread is batched every 10 ms while preserving every block
  in order. The full-resolution ring buffer is unchanged.
- **Benchmark results** (17 channels, 200 ms default refresh, 6 s measurements
  after warmup; see `docs/GUI_PERFORMANCE.md` for the full 200/100/50 ms
  one/two-board matrix):
  - One board offscreen: CPU **102.7% -> 53.1%** of one core, refresh
    **4.31 -> 4.92 fps**, `redraw()` **27.18 -> 9.82 ms**, mean block latency
    **293.9 -> 22.0 ms**.
  - Two boards offscreen: CPU **105.6% -> 66.8%**, refresh **3.44 -> 4.92 fps**,
    mean block latency **366.4 -> 30.3 ms**, max backlog **182 -> 51**.
  - Windows 200 ms spot check: one board **104.5% -> 59.1%** CPU, two boards
    **104.9% -> 79.7%** CPU.
  - Requesting 100/50 ms refresh now delivers about 9/13-16 fps at higher CPU
    instead of stalling near 4 fps; the default remains 200 ms.
- **Always-on lightweight instrumentation and benchmark script.** New
  `stm32daq.gui.perf` metrics and `host/scripts/bench_gui_perf.py` report actual
  refresh FPS, `ordered()`, per-channel/total `setData()`, `redraw()`,
  STATUS/DIO polling block time, block callback rate/backlog/latency, and
  process CPU as a percentage of one core.

### Trend follow recovery

- If a manual mouse-wheel zoom or pan leaves the fixed view with no live
  samples (the waveform appears to scroll out and leave a blank plot), the
  trend automatically re-engages live follow when streaming continues. If the
  Y range is also entirely outside the visible signal data it is restored to
  full scale (0-4095). Manual views that still contain live data are left
  alone; Pause/Unpause still resumes follow.

### LAN host portability and diagnostics

- **Any host IP in the board subnet works.** Runtime sockets bind all
  interfaces and the board learns its stream destination from the source IP of
  the UDP `START` command. The network dialog now has an editable static host
  address (validated as a free IPv4 address in the board's `/24`, not the board
  itself) instead of suggesting a fixed `.106`.
- **Windows venv firewall helper fixed.** On Windows, `.venv\Scripts\python.exe`
  is a redirector that launches the base interpreter (for example
  `C:\Python311\python.exe`). Windows Firewall matches the real process image,
  so the network dialog's firewall command now targets `sys._base_executable`
  instead of the venv redirector. This fixes the case where Connect/Start
  succeeded but the board's data packets were dropped.
- **`daq info` full board status.** Status output includes `link`, `stream`,
  `tx`, `skip`, `test_skip`, `pbuf_alloc_fail`, `udp_send_fail`,
  `link_unavailable`, `rate`, `port`, and `fault` for diagnosing no-data cases.
- **New troubleshooting guide.** `docs/NETWORK_TROUBLESHOOTING.md` covers
  running from another PC, host IP/subnet checks, control vs data path
  failures, the Windows venv Python redirector firewall issue, block rules,
  serial `stream start` default `.106` caveat, and a stable test sequence with
  `daq info`/`daq monitor`. Failed Connect messages now point to the board IP,
  subnet, firewall, and Network check.
- **Packaging:** the portable host ZIP now includes `docs/HOST_APP.md`,
  `docs/GUI_PERFORMANCE.md`, and `docs/NETWORK_TROUBLESHOOTING.md`.

## Download

Release assets:

**`STM32-DAQ-0.2.2-win64.zip`** - portable Windows x64 host application and CLI.
Extract it and run `STM32-DAQ.exe` (window) or `daq.exe` (CLI). No Python
installation is needed for the packaged host tools.

**`STM32-DAQ-firmware-0.2.1.zip`** - prebuilt firmware for the NUCLEO-F746ZG
with the default board address **`192.168.1.50`** (unchanged from v0.2.1).

**`STM32-DAQ-firmware-0.2.1-192.168.1.51.zip`** - the same firmware image built
for the second fleet member address **`192.168.1.51`** (unchanged from v0.2.1).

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

## Firmware highlights (unchanged from v0.2.1)

- **17-channel analog acquisition** at **10 kHz** (10 kSPS per channel,
  170 kSPS aggregate): A0-A14, VREFINT and die temperature, 12-bit counts,
  40-frame blocks.
- **Synchronous 16-bit DIO capture** at the same 10 kHz trigger (protocol v6):
  one DIO word per frame, captured in the trigger ISR from `GPIOE->IDR` and
  merged into the block alongside the analog samples.
- **ADC1 + ADC3** triggered on the same 10 kHz timebase, DMA2 Stream 0/1
  circular, paired and merged into a 32-block SPSC ring with explicit drop
  accounting.
- **Protocol v6 UDP stream:** 32-byte header, sequence, timestamp, sample rate,
  `sync_tick`, CRC-16/CCITT payload protection, 1440-byte payload including the
  DIO trailer, **1472-byte datagrams**. The host still accepts v1-v5.
- **Shared clock bus** on PA0 (CLK) / PF14 (SYNC) / GND: master/slave roles,
  `SYNC ARM`, per-board trigger latch, `offset = master_tick - slave_tick`,
  and reset-only `SYNC CLOCK` fault on loss. Bench residual sample skew is
  about 3.8 us.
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
  display scaling, temperature offset, and network diagnostics. The status bar
  has a separate `gap` field for acquisition-timeline discontinuities;
  `lost` remains the UDP sequence-gap count.
- **Multi-board sessions**: one tab per board, Tabs / Grid / Overlay layouts,
  per-board recording folders, shared-clock role selection, `Arm sync`,
  offsets and clock-fault warnings.
- **Recording**: `data.csv` + `meta.json` + `events.log`; per-board logged
  channel subsets; `tick` column for v5/v6 streams; `DIO` column and `dio`
  metadata for v6; additive `sync_gaps`/`missing_frames`/`timeline_unknown`/
  `timeline_restarts` counts in `meta.json` and timeline events in `events.log`;
  clock metadata for aligning captures.
- **Signal generator** and **Digital I/O** dialogs for the active board;
  the main-window status bar shows the active board's DIO configuration
  continuously.
- **Demo mode** runs the built-in loopback simulator with no hardware (v6
  protocol, DIO outputs/inputs modeled; timeline gap/network-loss test hooks).
- **CLI** (`daq`): `info`, `check`, `monitor`, `capture`, `rate`, `sync`,
  `sig`, `dio`, `ui`.
- **Python core** (`stm32daq`) is standard-library-only; Qt is an optional
  `[gui]` extra. Programming guide, runnable quickstart demos, 181 host tests
  and a Windows CI workflow are included.
- **Network portability**: host IP can be any free address in `192.168.1.0/24`;
  `daq info` reports full board STATUS counters; Windows firewall helper
  targets the base Python interpreter (`sys._base_executable`) for venv installs.

## Compatibility

- **Firmware/protocol:** unchanged from v0.2.1. Protocol v6 remains 1472-byte
  datagrams, 32-byte header, 1440 payload bytes, 40-word DIO trailer.
- **Host/tools:** v4/v5/v6 decode and legacy v4/v5 CSV/meta formats preserved.
- **Recordings:** CSV columns, `meta.json` schema, and `events.log` format are
  unchanged from v0.2.1.
- **`STATUS`:** existing fields including `skip` are preserved; breakdown
  tokens remain additive.

## Release verification

- **Host regression suite:** 181 tests passed at the release source revision.
- **OpenSpec:** 8 capabilities pass strict validation; GUI optimization change
  archived under `openspec/changes/archive/2026-12-17-optimize-gui-waveform`.
- **GUI benchmarks:** before/after one/two-board 200/100/50 ms matrix and
  Windows spot checks recorded in `docs/GUI_PERFORMANCE.md`; two-board visual
  streaming verified on DAQ-01 (`192.168.1.50`) and DAQ-02 (`192.168.1.51`).
- **Protocol compatibility:** v6 wire format and fixtures unchanged from
  v0.2.1; quickstart simulator capture emits `proto=6`, DIO, CSV, `meta.json`
  and `events.log`.
- **Packaged host smoke:** release workflow verifies `daq.exe --version` and
  runs `STM32-DAQ.exe --smoke 2` on Windows before publishing; the downloadable
  asset is checked after publication.

## Quick start

1. Flash `STM32_DAQ.bin` from the matching firmware ZIP to the `NOD_F746ZG`
   MBED drive (or use the `.hex` with STM32CubeProgrammer). Choose the `.50`
   default image or the `192.168.1.51` image.
2. Extract `STM32-DAQ-0.2.2-win64.zip`.
3. Connect the NUCLEO-F746ZG by USB (ST-LINK) and Ethernet; set the wired NIC
   to any free address in `192.168.1.0/24`, for example `192.168.1.106/24` or
   `192.168.1.102/24` (no DHCP needed).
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
- [Network troubleshooting](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/NETWORK_TROUBLESHOOTING.md)
- [GUI performance benchmarks](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/GUI_PERFORMANCE.md)
- [Programming Guide](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/PROGRAMMING_GUIDE.md)
- [UDP Protocol](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/UDP_PROTOCOL.md)
- [Pinout](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/PINOUT.md)
- [V6-01 alignment investigation](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/V6_ALIGNMENT_INVESTIGATION.md)
- [Contributing](https://github.com/alexleun/STM32-DAQ-pub/blob/main/CONTRIBUTING.md)

## Known limitations / notes

- This is a **beta** release; the host application is `v0.2.2` and behavior
  may change before 1.0.
- **Firmware is unchanged from v0.2.1.** The attached firmware ZIPs are the
  v0.2.1 builds; no board reflash is required for this host-only release.
- **V6-01 conditional data-alignment risk:** synchronous analog/DIO frame
  alignment relies on every trigger being accepted by both ADC1 and ADC3. The
  current firmware does not yet verify ADC conversion acceptance per DMA half;
  an ignored or delayed `SWSTART` on one or both ADCs can introduce a silent
  frame offset (ADC1 vs ADC3 vs DIO) without triggering the existing
  duplicate-half `ADC sync` fault. Normal 36 MHz bench captures are clean, and
  a guarded-acceptance fix plus injected-missed-trigger tests are planned for
  a future release; see
  [docs/V6_ALIGNMENT_INVESTIGATION.md](docs/V6_ALIGNMENT_INVESTIGATION.md).
- **UART RX pacing limitation:** the serial console uses single-byte
  interrupt-driven RX with blocking echo. Very fast, unpaced scripted writes at
  115200 can drop characters/echo bytes; use normal terminal pace or pace
  automated serial commands (about 2 ms per character). This is tracked with
  AUD-11 and does not affect the UDP stream or recorded data.
- The portable host package targets Windows x64. The Python core and CLI also
  run from source on other platforms.
- Protocol v6 expands the data datagram from 1392 to 1472 bytes (the maximum
  single UDP payload under a 1500-byte IPv4 MTU; there is no margin for IP
  options or reduced-MTU encapsulation). Third-party parsers must handle the
  80-byte DIO trailer and `payload_bytes=1440`.
- The board streams to one host destination at a time (`START` updates the
  destination to the sender's IP and requested port).
- The prebuilt firmware images target board IPs `192.168.1.50` and
  `192.168.1.51`; build from source or rerun
  `scripts/package-firmware.ps1 -BoardIp <ip>` for another address. The public
  repository does not redistribute ST HAL/CMSIS/LwIP sources; run
  `fetch-deps.cmd` before building firmware.
- `STATUS` does not include the board receive-ring drop counter; the host
  `sync_tick` discontinuity detector surfaces the resulting timeline gap but
  cannot label it specifically as a ring drop versus a TX skip. Use the serial
  status line or `monitor.cmd` to inspect board-side drops.
- Digital inputs are configuration/readback (`DIO READ`) and synchronous v6
  stream samples; legacy v4/v5 firmware streams do not carry the DIO trailer.
- Clock roles persist across reset in RTC backup registers but reset to
  standalone on a power cycle.
- GPIO lines are **3.3 V CMOS only**; analog inputs are not 5 V tolerant.
- The shared clock fault (`SYNC CLOCK`) is reset-only; reconnect the clock wire
  and reset the board before re-arming.
- On Windows, a venv `.venv\Scripts\python.exe` is a redirector; firewall rules
  must target the base interpreter (the network dialog now generates the
  correct path). See `docs/NETWORK_TROUBLESHOOTING.md`.

## License

Original project code is released under the **MIT License**; see
[LICENSE](https://github.com/alexleun/STM32-DAQ-pub/blob/main/LICENSE).
Third-party notices and local ST library setup are described in
[THIRD_PARTY_NOTICES.md](https://github.com/alexleun/STM32-DAQ-pub/blob/main/THIRD_PARTY_NOTICES.md).

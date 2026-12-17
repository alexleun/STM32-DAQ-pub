# STM32-DAQ v0.2.1

Maintenance beta release of the **STM32-DAQ**: a bare-metal, 17-channel Ethernet
DAQ for the **NUCLEO-F746ZG** (STM32F746ZGT6), with synchronous digital capture
on every trigger, a shared clock bus, 16-bit digital I/O, a PA4 test-signal
generator and a Windows host application.

**Protocol v6 is unchanged in this release.** The wire layout remains 32-byte
header + 1360-byte analog payload + 80-byte DIO trailer = 1440 payload bytes /
1472-byte datagram, and host/tools continue to decode v4/v5/v6 streams and
recordings.

## What's new in 0.2.1

- **Strict packet-length validation (V6-02).** The host decoder, UDP receiver,
  ADC check/skew tools and raw-UDP example now reject truncated and
  oversized/trailing-byte datagrams, requiring the datagram length to equal
  `header_len + payload_bytes` exactly. The firmware keeps an exact 1472-byte
  compile-time size assertion. Added independent golden v6 (1472 B) and v5
  (1392 B) binary fixtures plus v4/v5/v6 compatibility tests.
- **Separate UDP transmit outcome counters (AUD-07).** `STATUS` now reports
  `test_skip`, `pbuf_alloc_fail`, `udp_send_fail` and `link_unavailable`
  alongside legacy `skip`. Legacy `skip` retains its original meaning (test
  skip + pbuf allocation failures + UDP send failures); `link_unavailable` is
  reported separately and is not added to `skip`.
- **Host acquisition-timeline discontinuity detection (AUD-01).** The host
  watches `sync_tick` continuity and exposes `sync_gaps`, `missing_frames`,
  `timeline_unknown` and `timeline_restarts` in client status, CLI/console/GUI
  (`gap` field), `events.log` and additive `meta.json` counts. Confident forward
  gaps are treated as acquisition timeline discontinuities, not automatically
  as UDP packet loss; the existing `lost` counter keeps its sequence-gap
  meaning. 32-bit wraparound, explicit restarts and unknown/unclassifiable
  discontinuities are handled separately. CSV columns/formats are unchanged.
- **Checked console numeric input (AUD-06).** Serial/UDP numeric arguments
  (`stream start` port, `debug stall/txskip` durations, `RATE`, `SYNC RATE`)
  are validated for empty/signed/junk/overflow/range errors before narrowing;
  invalid values leave active settings unchanged and valid rate presets and
  debug defaults are preserved.
- **Startup network fault persistence (AUD-02).** A `Net_Init()` failure is
  reported after UI initialization so the `NET init` fault remains visible;
  ADC acquisition continues normally when acquisition itself is healthy.
- **V6-01 investigation report.** Added
  `docs/V6_ALIGNMENT_INVESTIGATION.md` documenting the conditional trigger-to-
  DMA alignment risk and candidate future acceptance evidence. No ADC/DMA
  acquisition logic was changed in this release.

## Download

Two release assets are attached:

**`STM32-DAQ-0.2.1-win64.zip`** — portable Windows x64 host application and CLI.
Extract it and run `STM32-DAQ.exe` (window) or `daq.exe` (CLI). No Python
installation is needed for the packaged host tools.

**`STM32-DAQ-firmware-0.2.1.zip`** — prebuilt firmware for the NUCLEO-F746ZG
with the default board address **`192.168.1.50`**.

**`STM32-DAQ-firmware-0.2.1-192.168.1.51.zip`** — the same firmware image built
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
- **Protocol v6 UDP stream** (unchanged wire format in 0.2.1): 32-byte header,
  sequence, timestamp, sample rate, `sync_tick`, CRC-16/CCITT payload
  protection, 1440-byte payload including the DIO trailer, **1472-byte
  datagrams**. The host still accepts v1-v5.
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
  `[gui]` extra. Programming guide, runnable quickstart demos, 166 host tests
  and a Windows CI workflow are included.

## Compatibility

- **Protocol v6:** unchanged from v0.2.0 (1472-byte datagrams, 32-byte header,
  1440 payload bytes, 40-word DIO trailer).
- **Host/tools:** v4/v5/v6 decode and legacy v4/v5 CSV/meta formats preserved.
  The strict length validation only rejects malformed truncated/oversized
  datagrams.
- **`STATUS`:** existing fields including `skip` are preserved; the new
  breakdown tokens are additive. Existing hosts that ignore unknown tokens
  keep working.
- **Serial console:** valid commands behave as before; invalid numeric inputs
  are now rejected, and the missing-argument `debug stall/txskip` default
  (1000 ms) and supported rate presets are preserved.

## Release verification

- **60-second normal v6 capture** at 10 kHz on DAQ-01 (`192.168.1.50`):
  **15,000 packets / 600,000 frames**, 0 invalid, 0 lost, 0 `sync_gaps`,
  0 `missing_frames`, 0 `timeline_unknown`, 0 `timeline_restarts`; 250 pps,
  10.00 kSPS per channel, `drop=0 err=0` on the board.
- **Host regression suite:** 166 tests passed at the release source revision.
- **Firmware builds:** verified for `192.168.1.50` and `192.168.1.51`.
- **Protocol compatibility:** raw v6 board packet is 1472 bytes
  (`version=6`, `header_len=32`, `payload_bytes=1440`); v4/v5/v6 decode and
  golden fixtures pass with v6 wire format unchanged.

## Quick start

1. Flash `STM32_DAQ.bin` from the matching firmware ZIP to the `NOD_F746ZG`
   MBED drive (or use the `.hex` with STM32CubeProgrammer). Choose the `.50`
   default image or the `192.168.1.51` image.
2. Extract `STM32-DAQ-0.2.1-win64.zip`.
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
- [V6-01 alignment investigation](https://github.com/alexleun/STM32-DAQ-pub/blob/main/docs/V6_ALIGNMENT_INVESTIGATION.md)
- [Contributing](https://github.com/alexleun/STM32-DAQ-pub/blob/main/CONTRIBUTING.md)

## Known limitations / notes

- This is a **beta** release; the host application is `v0.2.1` and behavior
  may change before 1.0.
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
- The board streams to one host destination at a time (use `START <port>` for
  multiple boards).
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

## License

Original project code is released under the **MIT License**; see
[LICENSE](https://github.com/alexleun/STM32-DAQ-pub/blob/main/LICENSE).
Third-party notices and local ST library setup are described in
[THIRD_PARTY_NOTICES.md](https://github.com/alexleun/STM32-DAQ-pub/blob/main/THIRD_PARTY_NOTICES.md).

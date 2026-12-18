# STM32-DAQ

Bare-metal **17-channel DAQ firmware** for the **NUCLEO-F746ZG**, with 10 kSPS per
channel, Ethernet/UDP streaming, LED + serial status, a Windows host application,
and a reproducible AI-assisted development workflow.

![MCU](https://img.shields.io/badge/MCU-STM32F746ZG-03234B)
![Transport](https://img.shields.io/badge/transport-UDP-1f6feb)
![Build](https://img.shields.io/badge/build-CMake%20%2B%20Ninja-064f8c)
![RTOS](https://img.shields.io/badge/RTOS-bare--metal-2ea44f)
![Spec](https://img.shields.io/badge/spec-OpenSpec-6f42c1)

**Status:** working prototype, hardware-verified on two NUCLEO-F746ZG boards.

---

## What it does

- Samples **15 external inputs (A0-A14)** plus **VREFINT and temperature** at 12 bits.
- **10 kHz trigger** → **10 kSPS per channel**, **170 kSPS aggregate**.
- Circular DMA on ADC1 and ADC3, paired and merged into **40-frame blocks**, with
  a 32-block SPSC ring and explicit drop accounting.
- Streams **250 UDP packets/s** (1472 B each) with sequence, timestamp,
  CRC-16/CCITT payload protection, a shared-clock `sync_tick` and a synchronous
  DIO trailer (protocol v6; the host still accepts v4/v5).
- Aligns boards with a **shared 10 kHz clock bus** (CLK on PA0, SYNC on PF14):
  master/slave roles, `SYNC ARM`, per-board tick offsets and a `tick` column in
  captures.
- **Discovers itself**: `HELLO` returns firmware, rate and one descriptor per
  channel, so the host does not need a hard-coded layout.
- **Selects the trigger rate** at run time (`RATE 10000|5000|2000|1000`).
- Runs **bare-metal LwIP (`NO_SYS=1`)** over the on-board LAN8742A PHY — no
  FreeRTOS required.
- Supports a **no-DHCP LAN**: static host IP, per-board static board IP, and a
  **UID-derived unique MAC** per board.
- Provides **digital I/O**: one 16-bit port on GPIOE (PE0-PE15 = DIO0-DIO15),
  per-line direction, output latch, pull mode and pin readback via the `DIO`
  commands on UDP and the serial console (3.3 V CMOS).
- Captures all 16 **DIO input bits synchronously on every 10 kHz trigger** and
  streams them with the analog samples (protocol v6 trailer); the host records a
  `DIO` CSV column and shows a live Digital inputs dock.
- Provides **LED status**, a scrolling serial dashboard, and an interactive CLI.
- Includes deterministic test hooks for fault, ring overflow, TX backpressure,
  and link-down refusal.
- Ships a **Windows host application** (PySide6 window + CLI) with live trend,
  per-channel values, recording to CSV + `meta.json`, and network diagnostics.
- Keeps the hardware configuration in CubeMX (`DAQBoard.ioc`) and the
  architecture/spec decisions in **OpenSpec**.

---

## Quick start

### Prerequisites

- Windows PC with **STM32CubeIDE 2.2.0** installed (the scripts use its bundled
  GCC, CMake, Ninja, OpenOCD, GDB, STM32CubeProgrammer and CubeMX).
- The **STM32CubeF7 package** installed (CubeIDE/CubeMX can download it). The
  HAL, CMSIS, BSP and LwIP sources are not redistributed here; the first
  checkout copies them from your own ST installation.
- **Python 3** for the host receiver.
- NUCLEO-F746ZG connected by **CN1** (ST-LINK USB) and Ethernet.

### Build, flash, observe

```bat
fetch-deps.cmd
build.cmd
flash.cmd
monitor.cmd -Seconds 10
```

Expected serial output:

```text
============================================================
 STM32-DAQ  NUCLEO-F746ZG  STM32F746ZGTx
 Clock 72 MHz | UART 115200 | IP 192.168.1.50
 ACQ 10000 Hz x 17 ch (A0-A14,VREF,TEMP) | UDP 5000/5001
 LEDs: LD1 life  LD2 acquisition  LD3 link/stream
 Type 'help' for commands.
============================================================
[    2.019] ACQ 10000Hz blk=499 drop=0 err=0 | NET up stream=off tx=0 skip=0 | vref=1493 temp=934 phy=100F
```

### Capture the stream

```bat
python tools\udp_receiver.py --seconds 10
python tools\udp_receiver.py --seconds 10 --csv capture.csv
```

Expected: ~250 packets/s, 10.00 kSPS per channel, 0 invalid packets.
A single initial sequence gap is normal (ARP resolution).

### Host application (Windows)

![Host application](docs/images/host-app.png)

One window for bench and site work: channel list, live trend, numeric values,
console, recording, and network diagnostics.

```bat
python -m pip install -e "host[gui]"
daq ui
```

`Demo` in the toolbar starts a loopback simulator, so the window can be tried and
recorded without a board. See [docs/HOST_APP.md](docs/HOST_APP.md) for the CLI,
the capture format and the on-site network checklist.

### Program your own

The [programming guide](docs/PROGRAMMING_GUIDE.md) shows how to read blocks,
record sessions, control the board, arm the shared clock, speak the raw UDP
protocol and extend the firmware. The runnable companion is
[`examples/quickstart`](examples/quickstart/README.md): it records a short
session against the built-in simulator (no hardware) or a real board.

```bat
python examples\quickstart\demo.py
python examples\quickstart\demo.py --board 192.168.1.50
python examples\quickstart\raw_udp.py --board 192.168.1.50
```

### Isolated LAN without DHCP

The production DAQ LAN may have no DHCP server. Set the host’s wired adapter
once (Wi-Fi is untouched):

```bat
host-ip.cmd
```

This sets the wired NIC to `192.168.1.106/24` (use `host-ip.cmd -Ip
192.168.1.102` or another free address in `192.168.1.0/24` if `.106` is
taken). The boards use static addresses `192.168.1.50`, `.51`, ... built with
`-BoardIp`. Any host address in the same `/24` works; the host application binds
all interfaces and the board sends samples to the source IP of the GUI's
`START` command.

---

## Hardware

| Item | Value |
|---|---|
| Board | NUCLEO-F746ZG (STM32F746ZGT6, LQFP144) |
| Debug probe | on-board ST-LINK/V2-1 |
| Ethernet PHY | LAN8742A, RMII, address 0 |
| ADC inputs | A0-A14 (see [docs/PINOUT.md](docs/PINOUT.md)) |
| Digital I/O | GPIOE PE0-PE15 = DIO0-DIO15, 16-bit, 3.3 V CMOS; synchronously sampled in v6 |
| Internal ADC | VREFINT (IN17), temperature (IN18) |
| Trigger | TIM2 update, 10 kHz default (selectable 10/5/2/1 kHz) |
| LEDs | LD1 PB0, LD2 PB7, LD3 PB14 (active high) |
| User button | B1 on PC13, active-high (SB173 ON, SB180 OFF) |
| Console | USART3, 115200 8N1 → ST-LINK VCP (COM4/COM5) |
| Board IP | `192.168.1.50` default, per-board via `-BoardIp` |
| Host IP | `192.168.1.106/24` static (wired NIC) |
| UDP | control `5000`, data `5001` |

See [docs/PINOUT.md](docs/PINOUT.md) for the full pin map and clock tree.
The ADC1 and ADC3 rank scans, the TIM2 time base, the DMA2 streams and the
analog pins are configured in `DAQBoard.ioc` and generated by CubeMX; see
[docs/ADC_CONFIG.md](docs/ADC_CONFIG.md).

---

## Architecture

```text
TIM2 10 kHz update ISR
        │
        ▼
ADC1 8 ranks ──► DMA2 Stream 0 ─┐
ADC3 9 ranks ──► DMA2 Stream 1 ─┤
                                ▼
             pair + merge into one 17-channel frame
                                │
                                ▼
       32-block SPSC ring (128 ms of margin)
                                │
                                ▼
   App loop ──► 32-byte v6 header + 1440-byte payload ──► UDP
        │
        ▼
LwIP (NO_SYS=1) ──► LAN8742A ──► Ethernet
```

- Application code lives in [`App/`](App) (`acq`, `acq_ring`, `clock_sync`,
  `dio`, `net_udp`, `sig_gen`, `ui`, `app`).
- CubeMX owns `Core/`, `LWIP/` and `DAQBoard.ioc`; `Drivers/` and `Middlewares/`
  are copied from your ST installation by `fetch-deps.cmd` and are git-ignored.
- `scripts/` contains build/flash/monitor/debug/probe/CubeMX/host-IP helpers.
- `tools/` contains the UDP receiver and stream lifecycle test.

---

## Wire protocol

Control (UDP 5000):

```text
START [<port>] -> stream to the sender's IPv4 address on port 5001, or <port> (1024-65535)
STOP        -> stop streaming
STATUS      -> link/stream/tx/skip/channels/rate/clock/tick/fault summary
HELLO/INFO  -> firmware, rate, clock role and one descriptor per channel
RATE <hz>   -> 10000 | 5000 | 2000 | 1000 (refused while streaming)
SYNC ...    -> shared clock: status, role <r>, arm, rate <hz>
SIG <args>  -> PA4 test waveform: on, off, wave, freq, amp, offset, reset
DIO <args>  -> 16-bit digital I/O: status, dir, out, set, clr, read, pull, reset
```

Data (UDP 5001 by default): one 40-frame block per datagram, little-endian.
Protocol v6 is a 32-byte header + 1360-byte analog payload + 80-byte DIO
trailer (40 × `uint16`, one per frame, bit N = DIO<N>/PE<N>), CRC-16/CCITT-FALSE
over all 1440 payload bytes — **1472 bytes total**, within one Ethernet frame.
v5 uses 1360 payload bytes (1392 total); v4 uses a 28-byte header without
`sync_tick` (1388 total).

| Offset | Size | Field |
|---:|---:|---|
| 0 | 4 | magic `DAQ1` |
| 4 | 1 | version (6; v5/v4 legacy) |
| 5 | 1 | header length (32 for v5/v6; 28 for v4) |
| 6 | 2 | flags (bit 1 tick valid, bits 2-3 clock role) |
| 8 | 4 | sequence |
| 12 | 4 | timestamp (ms) |
| 16 | 4 | sample rate |
| 20 | 2 | channels (17 analog) |
| 22 | 2 | frames (40) |
| 24 | 2 | payload bytes (1440 for v6; 1360 for v5/v4) |
| 26 | 2 | CRC-16 over payload |
| 28 | 4 | `sync_tick` (v5/v6) |
| 32 | 1440 | frame-major analog u16 samples (1360) + DIO trailer (80) |

Full details: [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md).

---

## LEDs and CLI

| LED | Meaning |
|---|---|
| LD1 | 1 Hz system heartbeat |
| LD2 | ~2 Hz while acquisition runs |
| LD3 | off = link down, 1 Hz = link up/no stream, solid = streaming |
| all | ~5 Hz fault pattern |

B1 short press toggles compact/dashboard; hold ≥ 2 s prints help.

```text
help
status
stream start [ip] [port]
stream stop
rate <hz>                 trigger rate (10000/5000/2000/1000)
ui compact|dashboard
reset
debug fault               acquisition fault (reset to recover)
debug stall <ms>          pause consumer (ring overflow test)
debug txskip <ms>         simulate TX backpressure
debug linkdown / linkup   simulate link-down for START refusal
dio [args]                DIO0-DIO15: status, dir, out, set, clr, read, pull, reset
```

The CLI also exposes a persistent button-press counter in `status`.

---

## Verification

Hardware-verified results on the NUCLEO-F746ZG bench:

| Test | Result |
|---|---|
| 60 s UDP capture | 14,997 packets, 599,880 frames |
| Rate | 250.0 pps, 10.00 kSPS/channel, 170.0 kSPS aggregate |
| Integrity | 0 invalid packets, 0 board drops, 0 DMA errors |
| 5-minute soak | 74,997 packets, 250.0 pps, 0 invalid |
| VREFINT | raw 1489–1495 |
| Ring overflow (`debug stall 1000`) | `dropped=219`, acquisition continued |
| TX backpressure (`debug txskip 2000`) | TX skip counter rises, host `max ts gap ≈ 2010 ms` |
| Fault injection (`debug fault`) | all LEDs 5 Hz, `FAULT` once/s, `acq: stopped` |
| Link loss/recovery | `NET down` → `NET up`, ping/UDP recovered |
| STOP lifecycle | no packets after the acknowledgement |
| Discovery | `HELLO` returns 17 descriptors, `RATE 5000` accepted idle and refused while streaming |
| Inter-converter skew | A3 samples 2.12 µs before A2 (limit 5 µs) |

---

## Two-board fleet

The repository supports multiple boards on one LAN with unique IPs and MACs.

| Label | IP | ST-LINK SN | COM | MBED |
|---|---|---|---|---|
| DAQ-01 | `192.168.1.50` | `<SN>` | `COM4` | `E:` |
| DAQ-02 | `192.168.1.51` | `<SN>` | `COM5` | `F:` |

```bat
build.cmd -BoardIp 192.168.1.51
flash.cmd -StlinkSn <SN>
monitor.cmd -Port COM5 -Seconds 10
python tools\udp_receiver.py --board 192.168.1.51 --seconds 5
```

MAC addresses are derived from the MCU UID (`02` + 5 UID bytes), so boards do
not collide on the LAN. See [docs/BOARDS.md](docs/BOARDS.md).

---

## Repository layout

```text
App/                      application: acquisition, ring, UDP, UI, orchestration
Core/                     CubeMX startup, clocks, USART3, IRQ, HAL MSP
Drivers/                  fetched locally: CMSIS, STM32F7 HAL, LAN8742 BSP (ignored)
LWIP/                     CubeMX LwIP init, ethernetif, lwipopts
Middlewares/              fetched locally: LwIP 2.1.2 (ignored)
host/                     Python host application: core, CLI, PySide6 window, tests
examples/                 quickstart demo project (simulator or real board)
cmake/                    ARM GCC toolchain file
scripts/                  build/flash/monitor/debug/probe/CubeMX/host-IP/fetch-deps
fetch-deps.cmd            copy ST libraries from the local STM32CubeF7 package
tools/                    udp_receiver.py, adc_check.py, adc_skew.py, lifecycle
docs/                     protocol, host app, ADC config, boards, pinout
openspec/specs/           firmware and host capability specs
openspec/changes/archive/ completed OpenSpec changes
AGENTS.md                 detailed AI/engineering rules and pitfalls
DAQBoard.ioc              CubeMX hardware configuration
CMakeLists.txt            build definition
openocd.cfg               OpenOCD board config
```

---

## Documentation

- [Wiki](https://github.com/alexleun/STM32-DAQ-pub/wiki) - structured overview, guides and troubleshooting portal
- [docs/PROGRAMMING_GUIDE.md](docs/PROGRAMMING_GUIDE.md) - programming guide: host API, raw UDP, shared clock, firmware extension
- [examples/quickstart](examples/quickstart/README.md) - runnable demo project (simulator or board)
- [docs/HOST_APP.md](docs/HOST_APP.md) - Windows application, CLI, capture format, on-site network checklist
- [docs/NETWORK_TROUBLESHOOTING.md](docs/NETWORK_TROUBLESHOOTING.md) - running from another PC, host IP, firewall and venv Python redirector issue
- [docs/GUI_PERFORMANCE.md](docs/GUI_PERFORMANCE.md) - GUI waveform benchmark method, before/after matrix and optimizations
- [docs/ADC_CONFIG.md](docs/ADC_CONFIG.md) - ADC/TIM/DMA configuration in CubeMX, clock safety
- [docs/ADC_ELECTRICAL_CHECK.md](docs/ADC_ELECTRICAL_CHECK.md) - bench check of the analog inputs with jumpers
- [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md) - wire format, discovery and control commands
- [docs/BOARDS.md](docs/BOARDS.md) - two-board fleet mapping, SN/COM/IP/MAC
- [docs/PINOUT.md](docs/PINOUT.md) - pin map and clock tree
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) - AI-assisted workflow and test hooks
- [docs/PROGRAMMING_REVIEW.md](docs/PROGRAMMING_REVIEW.md) - 程式結構審查報告（繁體中文）
- [AGENTS.md](AGENTS.md) - engineering rules and pitfalls

## AI-assisted / OpenSpec workflow

This repo is also a trial platform for AI-assisted embedded development:

- **`AGENTS.md`** records hardware facts, ownership of generated files, build
  commands, test hooks, and known pitfalls.
- **OpenSpec** tracks capabilities and the implementation plan:
  - [`openspec/specs/daq-acquisition`](openspec/specs/daq-acquisition/spec.md)
  - [`openspec/specs/daq-streaming`](openspec/specs/daq-streaming/spec.md)
  - [`openspec/specs/daq-status-ui`](openspec/specs/daq-status-ui/spec.md)
- The completed change is archived under
  [`openspec/changes/archive`](openspec/changes/archive).
- `cubemx.cmd -DryRun` previews CubeMX regeneration; `cubemx.cmd` regenerates
  without losing `App/` or USER CODE.
- `compile_commands.json` is generated for clangd/editor tooling.

The intended loop is: edit `App/` → `build.cmd` → `flash.cmd` →
`monitor.cmd` / `udp_receiver.py` → `debug.cmd` when needed.

---

## Roadmap

- Add the `.daq` block-log sink and database ingestion to the host application.
- Add VREFINT-based calibration and per-channel engineering units in the stream.
- Allow the board IP to be set over the USB serial port instead of at build time.
- Add TCP/HTTP configuration and persistent board settings.
- Evaluate 216 MHz with over-voltage/over-drive and revalidate USB/Ethernet.
- Add FreeRTOS for independent acquisition/network priorities.

## Limitations

- Acquisition settings must be changed in `DAQBoard.ioc`/CubeMX and regenerated;
  editing `App/Src/acq.c` no longer changes pins, ranks, DMA or NVIC.
- SYSCLK is 72 MHz (conservative).
- A board streams to one destination at a time; the host chooses the UDP data
  port with `START <port>` (5001 by default).
- The host application is a v0.2 beta: a full-rate CSV record, no binary log or
  database yet.
- `STATUS` does not report the board's receive-ring drop counter, so a board-side
  drop is visible only as missing time in a capture.

## Contributing

Bug reports, feature requests and pull requests are welcome. Open an
[issue](https://github.com/alexleun/STM32-DAQ-pub/issues/new/choose) using the
bug or feature template, or read [CONTRIBUTING.md](CONTRIBUTING.md) before
opening a [pull request](https://github.com/alexleun/STM32-DAQ-pub/pulls).
Please keep probe serial numbers, MAC addresses and personal paths out of
public reports and diffs. Host changes run the Windows CI automatically.

## License

Original code in this repository is released under the **MIT License**; see
[LICENSE](LICENSE).

The STM32 HAL, CMSIS, LwIP and LAN8742 sources are **not redistributed** in this
repository. `fetch-deps.cmd` copies them from your local STM32CubeF7 package;
when present, they remain under their own licenses. See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Acknowledgements

STMicroelectronics for STM32CubeIDE, STM32CubeMX, the STM32CubeF7 firmware
package, and the LAN8742 BSP; the LwIP project for the TCP/IP stack.

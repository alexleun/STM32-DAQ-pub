# AGENTS.md - STM32-DAQ

Guidance for AI agents (OpenCode) and humans working in this repository.

## What this project is

Bare-metal DAQ firmware for a **NUCLEO-F746ZG** (STM32F746ZGT6, Cortex-M7).
It builds with the GCC / CMake / Ninja toolchain bundled in the installed
STM32CubeIDE 2.2.0 and uses CubeMX-generated LwIP + LAN8742 code.

Current pipeline:

- ADC1 scans 8 channels on a 10 kHz timebase: A0, A1, A2, A6, A7, A8, VREFINT, temperature.
- ADC3 scans 9 more on the same trigger: A3, A4, A5, A9-A14 (17 channels per frame, 40-frame blocks).
- DMA2 Stream 0 fills two 64-frame blocks in circular mode.
- The ADC callbacks pair each ADC1 half with the matching ADC3 half into a
  16-block SPSC ring.
- LwIP (bare-metal, `NO_SYS=1`) streams one block per UDP datagram to the host.
- A status UI shows heartbeat/acquisition/link/stream LEDs, a serial dashboard,
  and an interactive command console.

## Hardware facts

| Item | Value |
|---|---|
| Board | NUCLEO-F746ZG, STM32F746ZGT6, LQFP144 |
| Debug probe | on-board ST-LINK/V2-1 (SN varies by board) |
| Probe firmware | V2J48M35 (mbed-enabled: `E:` MBED drive + ST-LINK VCP) |
| Virtual COM port | ST-LINK VCP, usually COM4 or COM5; `monitor.ps1` auto-detects it |
| Target voltage | ~3.2-3.3 V when powered |
| HSE / SYSCLK | 8 MHz bypass / 72 MHz |
| ADC inputs | A0=PA3 (IN3), A1=PC0 (IN10), A2=PC3 (IN13), A3=PF3 (ADC3_IN9), A4=PF5 (ADC3_IN15), A5=PF10 (ADC3_IN8), A6=PA5 (IN5), A7=PA6 (IN6), A8=PB1 (IN9), A9=PC2 (ADC3_IN12), A10=PF4 (ADC3_IN14), A11=PF6 (ADC3_IN4), A12=PF7 (ADC3_IN5), A13=PF8 (ADC3_IN6), A14=PF9 (ADC3_IN7) |
| Bench signal | PA4 = DAC1_OUT1 signal generator (table + TIM6 + DMA1 Stream 5), off by default; `sig on` or `debug sig on` |
| Digital I/O | GPIOE PE0-PE15 = DIO0-DIO15, 16-bit port; inputs pull-down after reset; 3.3 V CMOS only; `DIO` UDP/serial commands; synchronously sampled on every trigger in protocol v6 |
| Internal ADC | VREFINT (IN17), temperature (IN18) |
| Acquisition rate | 10 kHz trigger, 10 kSPS per channel, 170 kSPS aggregate (17 ch) |
| Block / packet | 40 frames × 17 analog u16 + 40-word DIO trailer = 1440 B payload, 32 B header (protocol v6; 1472 B datagram) |
| LEDs | LD1 PB0, LD2 PB7, LD3 PB14, active high |
| User button | B1 on PC13, active-high (SB173 ON, SB180 OFF); PA0 wakeup alternative also active-high |
| Ethernet | RMII, LAN8742A PHY address 0 |
| Board IPv4 | `192.168.1.50/24` default; per-board via `build.cmd -BoardIp` |
| Board MAC | UID-derived `02:xx:xx:xx:xx:xx`, unique per MCU |
| PC (test host) | `192.168.1.106` |
| UDP control/data | `5000` / `5001` |

`DAQBoard.ioc` is the source of truth for ETH/LwIP, USART3, USB, I2C, clocks,
pins, and the whole acquisition path (ADC1 eight-rank scan, ADC3 three-rank scan,
TIM2 10 kHz, DMA2 Stream 0 for ADC1, DMA2 Stream 1 for ADC3, DAC1 + TIM6 bench
signal, PA3/PC0/PC3/PA5/PA6/PB1/PF3/PF5/PF10 analog). `App/Src/acq.c` only holds
the pair-and-merge publication, the SWSTART trigger, clock validation, stats and
test hooks. See
`docs/ADC_CONFIG.md` for the settings table and generated-code evidence.

## Toolchain

`scripts/env.ps1` discovers everything from
`D:\ST\STM32CubeIDE_2.2.0\STM32CubeIDE\plugins` (override with
`$env:STM32CUBEIDE_ROOT`):

- `arm-none-eabi-gcc` 14.3.1, CMake 4.3, Ninja
- `STM32_Programmer_CLI` 2.23
- OpenOCD 0.12 (ST fork) and its scripts
- `arm-none-eabi-gdb`
- STM32CubeMX 6.18.1 at `$env:STM32CUBEMX`
- STM32Cube F7 package at `$env:STM32CUBE_FW_F7` (HAL sources and CubeMX DB)

The HAL, CMSIS, BSP and LwIP sources are **not committed**. Run
`fetch-deps.cmd` once after cloning; it copies them from the package above into
`Drivers/` and `Middlewares/`, which are git-ignored.

## Commands

Use the `.cmd` wrappers; they enable `-ExecutionPolicy Bypass` automatically.

```bat
fetch-deps.cmd            :: copy ST HAL/CMSIS/BSP/LwIP from the local CubeF7 package
build.cmd                 :: Debug build
build.cmd -Config Release
build.cmd -Clean
build.cmd -BoardIp 192.168.1.51   :: build a fleet member with a unique IP
flash.cmd                 :: SWD flash, resets and runs
flash.cmd -MbedOnly       :: force the MBED drag-and-drop path
flash.cmd -StlinkSn <SN>  :: select a specific ST-LINK when several are attached
flash.cmd -BoardIp 192.168.1.51   :: rebuild for that IP, then flash
host-ip.cmd               :: set only the wired host NIC to 192.168.1.106/24
run.cmd                   :: flash + 8 s of serial capture
monitor.cmd -Seconds 10   :: read COM4
debug.cmd                 :: OpenOCD + GDB, breaks at main()
debug.cmd -Batch          :: non-interactive: stop at main, backtrace, exit
probe.cmd                 :: ST-LINK, COM ports, MBED drive, busy tools
cubemx.cmd -DryRun        :: show what CubeMX regeneration would change
cubemx.cmd                :: regenerate and sync CubeMX-owned sources
clean.cmd
```

Host capture:

```bat
python tools\udp_receiver.py --seconds 10
python tools\udp_receiver.py --seconds 10 --csv capture.csv
```

Equivalent PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\flash.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\monitor.ps1 -Seconds 10
```

### Flash paths (in order)

1. **STM32CubeProgrammer over SWD** - normal path, verifies and resets.
2. **OpenOCD over SWD** - automatic fallback.
3. **MBED drive (E:)** - last resort; copies `STM32_DAQ.bin` to the drive.
   A `FAIL.TXT` on the drive means programming failed.

If SWD fails with `DEV_CONNECT_ERR` or OpenOCD reports `LIBUSB_ERROR_ACCESS`,
check `probe.cmd`: an open **STLinkUpgrade** window owns the probe and must be
closed. Also verify the target is powered (JP1/IDD fitted, ~3.3 V).

## Verification

A change is only "done" when it has been built **and** observed on hardware.

1. `build.cmd` - must end with the RAM/FLASH usage table and exit 0.
2. `flash.cmd` - must end with "Flashed via SWD".
3. `monitor.cmd -Seconds 6` - expect a status line every 2 s:

```text
[    2.019] ACQ  9984Hz blk=312 drop=0 err=0 | NET up stream=off tx=0 skip=0 | vref=1493 temp=938
```

Press B1: short press toggles compact/dashboard, long press prints `help`.
4. `python tools\udp_receiver.py --seconds 10` - expect ~156 pps,
   10.00 kSPS/channel, 0 invalid packets, VREF 1491-1499.
5. A 60-second capture is the regression check: 0 invalid, 0 board drops,
   at most one initial sequence gap (ARP).

For logic changes, use `debug.cmd -Batch` or `debug.cmd`.

## Repository layout

```text
App/Inc, App/Src          application code (safe to edit)
  acq.c/h                 ADC1/TIM2/DMA2 BSP + DMA callbacks
  acq_ring.c/h            16-block SPSC ring
  net_udp.c/h             UDP control/data plane
  ui.c/h                  LED state machine, dashboard, CLI
  app.c/h                 orchestration + printf retarget
Core/                     CubeMX-generated startup, clock, IRQ, HAL MSP
Drivers/                  local only: CMSIS, STM32F7 HAL, LAN8742 BSP (fetch-deps)
LWIP/App, LWIP/Target     CubeMX-generated LwIP init and ethernetif
Middlewares/Third_Party/LwIP  local only: LwIP 2.1.2 (fetch-deps)
cmake/                    cross-compilation toolchain file
scripts/                  build/flash/monitor/debug/probe/cubemx/fetch-deps helpers
tools/                    host capture, channel check, skew, lifecycle scripts
host/                     Windows host application (core + CLI + PySide6 window)
  stm32daq/protocol.py    packet/HELLO codec
  stm32daq/client.py      UDP control + receive thread
  stm32daq/session.py     capture state, wall-clock anchor, markers
  stm32daq/recorder.py    CSV + meta.json + events.log behind a sink
  stm32daq/interp.py      commands shared by the console and the CLI
  stm32daq/sim.py         loopback board simulator
  stm32daq/netcheck.py    adapter diagnosis, scan, command generation
  stm32daq/gui/           PySide6 window (optional dependency)
  packaging/              PyInstaller specs, icon, release build script
docs/                     protocol, host app, pinout, development notes
  GUI_PERFORMANCE.md      GUI benchmark method, before/after matrix, optimizations
  NETWORK_TROUBLESHOOTING.md  another PC host IP, firewall and venv Python redirector
DAQBoard.ioc              CubeMX hardware configuration
STM32F746ZGTX_FLASH.ld    linker script
CMakeLists.txt            build definition
openocd.cfg               OpenOCD board config (stlink-dap driver)
build/                    generated, ignored
```

## Host application

The host side lives in `host/` and is independent of the firmware build (the
CMake glob only covers `App/`, `Core/`, `Drivers/`).

```bat
python -m pip install -e "host[gui]"     :: core + window
python -m pytest host\tests              :: 166 tests, no hardware needed
daq info --board 192.168.1.51
daq capture --board 192.168.1.51 --seconds 60
daq ui
python host\packaging\build.py           :: portable folder + zip in dist\
```

Rules that keep it coherent:

- The core (`protocol`, `client`, `session`, `recorder`, `interp`, `cli`, `sim`,
  `netcheck`) is standard-library only; Qt lives behind `stm32daq.gui` and the
  `[gui]` extra, so the CLI works on a machine without PySide6.
- The console pane and the CLI call the same interpreter, so a command must
  behave identically in both. Add commands in `interp.py`, not in the window.
- Only one process may own the UDP data ports; the window and `daq capture` take
  the same PID lock (`stm32daq/pidlock.py`). One window can hold several boards
  at once on 5001-5010, one tab and one session per board. Do not bypass the
  lock.
- A capture is `data.csv` + `meta.json` + `events.log`. `meta.json` is the data
  dictionary (names, units, logged flags, firmware, time anchor); never write a
  session without it.
- Each board keeps its own View and Log selections in `board_channels`. A capture
  contains only that board's logged channels, in `HELLO` order, and `meta.json`
  names the CSV columns and flags every descriptor. Do not assume a fixed 17
  CSV columns.
- Board trends live in `BoardViewArea` (`gui/views.py`) with Tabs, Grid and
  Overlay modes. Do not hard-code two boards: the grid scales with the connected
  count, and the overlay draws one selected channel per board.
- The recorder never drops silently: a full queue increments `lost`, visible in
  the UI and the session metadata.
- Do not block the GUI thread on sockets or disk. The client owns the receive
  thread, the recorder owns its writer thread, and the window repaints on a
  timer from ring buffers.
- The demo mode runs the simulator in-process; if it looks slow on a busy
  machine that is a demo artifact, not a board measurement.
- `docs/HOST_APP.md` is the user manual; keep the screenshot generator
  (`host/scripts/screenshot.py`) and its image in sync with the UI.

## Coding rules

- C11, ST HAL, no dynamic allocation, no blocking delays in `App_Loop()`.
- Keep application logic in `App/`; expose small `App_*`, `Acq_*`, `Net_*`,
  `UI_*` functions.
- Use `HAL_GetTick()` and unsigned subtraction for timing
  (`(now - last) >= period`).
- `printf()` goes to USART3 through `__io_putchar()`; `stdout` is unbuffered.
  Do not print from DMA/Ethernet ISRs.
- The DMA callbacks only copy a block and update ring indices.
- The SPSC ring is **drop-newest**: a full ring discards the incoming block and
  increments `dropped`. Never move the consumer index from the producer.
- `USART3_IRQHandler` lives in `App/Src/ui.c`; the `.ioc` does not enable the
  USART3 interrupt, so CubeMX does not generate it. Keep it in sync with the UI.
- B1 is **active-high on PC13**. Keep PC13 as an input with **no pull**; the
  `.ioc` EXTI-rising/no-pull setting is correct. Never add an internal pull-up:
  it holds PC13 high and masks every press.
- ADC sequencing uses a TIM2 update ISR that writes `ADC_CR2_SWSTART` to ADC3
  and then ADC1. ADC1, ADC3, TIM2 and DMA2 are configured in `DAQBoard.ioc`;
  regenerate with `cubemx.cmd` after changing them. The hardware TIM2→ADC TRGO
  route was tested and did not trigger the ADC; do not "fix" this back to TRGO
  without re-verifying with a scope/register dump.
- The ADC1 scan must finish inside one 100 µs trigger period. It is 31.8 µs at
  the current 36 MHz ADC clock (PCLK2/2) with 8 ranks. At 18 MHz it was 59 µs,
  and with ADC3 also converting the ADC1 `SWSTART` was sometimes ignored, losing
  ~1.5 % of sequences. Do not lower the ADC clock back to PCLK2/4 without
  re-testing for trigger loss (`FAULT: ADC sync`).
- The channel merge inside the DMA callback is as timing-critical as the scan. A
  table-driven loop with indirect indexing slowed the callback enough to lose
  ~11 % of triggers. Keep the merge unrolled (`ACQ_CHANNEL_MAP` X-macro).
- **The TIM2 trigger ISR must outrank the ADC DMA ISR** (TIM2 priority 4, DMA2
  Stream 0/1 priority 5). If the merge delays the trigger ISR, the timer's single
  pending bit coalesces two updates and triggers are silently lost (~11 %). This
  was the cause of a 8,880 Hz reading with 17 channels.
- **The packet CRC must be table driven.** The bit-by-bit CRC-16 over a 1360-byte
  block cost several hundred microseconds; at 250 blocks/s that starved the main
  loop and the ring overflowed (`drop` climbing). Same checksum value, ~8x faster.
- **A runtime rate change must reset TIM2's counter.** TIM2 is a 32-bit counter:
  after lowering the reload value while the counter is above it, the timer counts
  through 2^32 before the next update, which stalls triggers for about a minute
  (status shows `ACQ 0Hz` with `err=0`). `Acq_SetRate()` writes
  `__HAL_TIM_SET_COUNTER(&htim2, 0)` right after the new autoreload.
- PA4 is a **bench signal output**: DAC1_OUT1 driven from a 256-point table by
  TIM6 through DMA1 Stream 5. Waveforms are sine, triangle, ramp, square, saw and
  DC, 1 Hz-10 kHz; it is off by default and controlled with `sig ...` (the old
  `debug sig on|off` is the 122.07 Hz triangle skew preset). CubeMX owns the DAC, TIM6 and
  the DMA request; do not add a second DMA init. The output buffer cannot reach
  the rails (about 61-4043 counts).
- **Digital I/O is GPIOE PE0-PE15 = DIO0-DIO15.** CubeMX owns the boot state
  (all 16 as `GPIO_Input` with pull-down, labels `DIO0`-`DIO15`); `App/Src/dio.c`
  keeps the shadow state and reconfigures direction/pull with HAL at run time.
  `Dio_Init()` is called from `App_Init()` after `MX_GPIO_Init()`. Write the output
  latch before switching pins to output, keep `DIO RESET`/boot as all inputs
  pull-down, and use 3.3 V CMOS only (no 5 V). Do not add a second GPIO init in
  `acq.c` or another module. `DIO` commands are shared by UDP and the serial
  console through `Dio_Execute()` and must not disturb streaming.
- **Synchronous DIO sampling is part of the trigger path.** `Acq_TriggerFromISR()`
  calls the ISR-safe `Dio_ReadPins()` (direct `GPIOE->IDR` read) and stores one
  16-bit word per trigger into `s_dio_buffer[2][40]` using `s_dio_index` and
  `s_dio_slot`; the two slots mirror the ADC1/ADC3 DMA halves. `Acq_Start()`
  seeds frame 0 for the initial conversion started by `HAL_ADC_Start_DMA()` and
  starts the trigger counter at index 1, so each DMA half completes with all 40
  DIO words sampled. The merge copies the matching slot into `AcqBlock.dio` and
  `AcqRing_Push()` copies samples + DIO. Do not sample DIO in the DMA callback
  or main loop (it would lose transitions/break frame alignment), and do not add
  work to the trigger ISR that could delay TIM2/DMA callbacks.
- **Protocol v6 appends the DIO trailer after the analog payload**: 40 LE
  uint16 words (one per frame, bit N = DIO<N>/PE<N>) after the 1360-byte analog
  payload, `payload_bytes=1440`, CRC over all 1440 bytes, 32-byte header,
  1472-byte datagram (the max UDP payload under a 1500-byte MTU). Keep the
  static size assert and the host/tools accepting v1-v6; v1-v5 have no trailer.
  `HELLO` reports `proto=6` and `dio=16` with the 17 analog descriptors unchanged.
- **Arduino digital D11 is PA7 = `RMII_CRS_DV`.** A jumper on it (for example to
  3V3) holds the PHY's CRS_DV line, so the link still reports up but no frames
  pass. Use the Morpho pins labelled PA5/PA6/PB1 for the A6-A8 inputs.
- Do not move `.RxDescripSection` / `.TxDescripSection`; they are writable RAM
  sections used by the ETH DMA.
- Do not lower the LwIP heap region (`0x20048000-0x2004BFFF`) without checking
  `.bss`, stack, and ETH descriptors in the map file.
- Adding `.c` files under `App/Src`, `Core/Src`, or the HAL `Src` directory is
  picked up by the CMake glob (re-run configure if needed).

## CubeMX workflow

`scripts/cubemx.ps1`:

1. Copies `.ioc`, `Core/`, `LWIP/`, `.mxproject` to `build/cubemx-sync/DAQBoard`.
2. Runs CubeMX headless with the correct `config load` command (not `load`).
3. Verifies `App_Init`/`MX_LWIP_Init` survived in `main.c`.
4. Syncs `Core/`, `LWIP/`, `Middlewares/`, `.mxproject`, `.ioc` back.

**CubeMX 6.18 still opens a confirmation window even with `-q`.** Generation
does not start until someone clicks OK/Yes, so an unattended run looks like a
hang. The script waits up to `-TimeoutSec` (default 900 s) and prints a reminder
every 20 s; watch the screen and click the dialog. If it times out, that is the
first thing to check.

`Drivers/` is intentionally not synced. Because ADC1/TIM2/DMA2 are represented
in the `.ioc`, CubeMX keeps `HAL_ADC_MODULE_ENABLED`/`HAL_TIM_MODULE_ENABLED`
and leaves `Drivers/STM32F7xx_HAL_Driver/Src/stm32f7xx_hal_adc*.c` and
`stm32f7xx_hal_tim*.c` in place. If a regeneration ever removes them, fix the
`.ioc` rather than re-adding a manual restore step to the script.

Use `cubemx.cmd -DryRun` before a real sync to see the file diff.

## Multi-board static IP

The production DAQ LAN has no DHCP server. Use fixed addresses on both ends:

- **Host**: run `host-ip.cmd` once as administrator. It sets only the wired
  Ethernet NIC to `192.168.1.106/24`; Wi-Fi remains on DHCP.
- **Boards**: build each with a unique address:

  ```bat
  build.cmd -BoardIp 192.168.1.50
  flash.cmd
  build.cmd -BoardIp 192.168.1.51
  flash.cmd
  ```

  or `flash.cmd -BoardIp 192.168.1.51` to rebuild and flash in one step.
  The default is `192.168.1.50`; the banner and `status` show the active address.
- The host receiver takes `--board 192.168.1.51` when targeting another member.

### Test fleet

| Label | IP | ST-LINK SN | COM | MBED |
|---|---|---|---|---|
| DAQ-01 | `192.168.1.50` | `<SN>` | `COM4` | `E:` |
| DAQ-02 | `192.168.1.51` | `<SN>` | `COM5` | `F:` |

Select the probe with `flash.cmd -StlinkSn <SN>`. With multiple VCPs, pass
`-Port COM4` or `-Port COM5` to `monitor.cmd`. MAC addresses are derived from the
MCU UID at runtime, so each board is unique. See `docs/BOARDS.md`.

## Test hooks (serial CLI)

The UI exposes deterministic diagnostics for the edge cases:

```text
rate [<hz>]               show or set the trigger rate (10000/5000/2000/1000)
debug fault               inject an acquisition fault (reset to recover)
debug stall <ms>          stop draining acquisition blocks for N ms
debug txskip <ms>         simulate UDP TX backpressure for N ms
debug linkdown            simulate link down (control path stays up)
debug linkup              restore simulated link state
debug sig on|off          alias for the 122.07 Hz triangle skew preset
sig [args]                PA4 signal generator: status, on, off, wave, freq,
                          amp, offset, reset
```

Expected evidence:

- `debug fault`: all three LEDs blink together at ~5 Hz, `FAULT: TEST fault`
  prints once per second, `status` shows `acq: stopped`. Press RESET to recover.
- `debug stall 1000`: `status` shows `dropped` of roughly 140 blocks while
  `produced/consumed` continue and `dma_errors=0`.
- `debug txskip 2000` while streaming: `status` shows `skip` of roughly 310
  packets; the host capture reports a ~2010 ms timestamp gap and `invalid=0`.
- `debug linkdown`: a UDP `START` gets `ERR LINK DOWN`; `debug linkup` restores.
- `debug sig on` with PA4 wired to A2 and A3: `tools/adc_skew.py` measures the
  A2/A3 sample-instant skew (measured -1.72, -1.83 and -2.12 µs across runs).

Skew measurement (needs PA4 -> A2 and PA4 -> A3):

```bat
python tools\adc_skew.py --board 192.168.1.51 --seconds 10
```

`--mode ramp` (default) expects the DAC triangle; `--mode edges` expects a
~100 Hz sine or triangle from a generator.

Stream lifecycle test:

```bat
python tools\stream_lifecycle.py --board 192.168.1.51 --no-replace
python tools\stream_lifecycle.py --board 192.168.1.51 --expect-refused
```

For destination replacement, add a second host IP first:

```powershell
# elevated
.\scripts\host-ip.ps1 -Ip 192.168.1.107 -PrefixLength 24
python tools\stream_lifecycle.py --board 192.168.1.51
.\scripts\host-ip.ps1 -Ip 192.168.1.107 -Remove
```

## Known pitfalls

- **STLinkUpgrade window** open => probe busy => all SWD tools fail.
- `interface/stlink.cfg` (HLA) triggers "Infinite eval recursion" in the bundled
  ST OpenOCD. Use `interface/stlink-dap.cfg` via `openocd.cfg`.
- CubeMX `load <file>` loads an MCU, not a `.ioc`; use `config load`.
- CubeMX regeneration without a copied `Core/` and `LWIP/` would lose USER CODE
  and the MAC override. Always use `cubemx.cmd`.
- CubeMX owns ADC1/TIM2/DMA2, the PA3/PC0/PC3 analog pins and the initial
  GPIOE DIO0-DIO15 configuration. Do not add peripheral init, NVIC setup or
  `TIM2_IRQHandler`/`DMA2_Stream0_IRQHandler` to `App/Src/acq.c`: they are
  generated into `Core/Src/main.c`, `Core/Src/stm32f7xx_hal_msp.c` and
  `Core/Src/stm32f7xx_it.c`, and duplicates fail to link. Change acquisition
  settings or DIO boot state in `DAQBoard.ioc` and regenerate. Runtime DIO
  direction/pull changes belong in `App/Src/dio.c`; see `docs/ADC_CONFIG.md`
  and `docs/PINOUT.md`.
- On STM32F7, `ADC1.ScanConvMode` must be `ADC_SCAN_ENABLE`/`ADC_SCAN_DISABLE`
  in the `.ioc`. `ENABLE`/`DISABLE` imports once but is rejected on the next
  load, which aborts code generation with "IP not ready for code generation".
- `HAL_ETH_Transmit` has a bounded timeout; a stalled link can delay the loop.
  The ring absorbs short stalls; monitor `drop` and `skip` counters.
- The host capture reports one initial sequence gap because the first datagram
  can be lost while ARP resolves. That is expected.
- **B1 is active-high on PC13**: CubeMX configures PC13 as EXTI rising with
  **no pull**, and the board has an external pull-down. Do not add an internal
  pull-up to PC13; it holds the pin high and masks every press. PA0 is the
  active-high wakeup alternative (pull-down, pressed = high).
- The board uses `192.168.1.50`; do not run a second DHCP client for that
  address on the same LAN.
- **V6-01 conditional data-alignment risk (v0.2.1 known limitation):** the DIO
  slot index advances on every trigger independently of ADC DMA half
  acceptance. The existing duplicate-half check does not catch a single ignored
  `SWSTART` on one or both ADCs, so analog/DIO or ADC1/ADC3 frames can
  silently misalign without an `ADC sync` fault. Normal 36 MHz bench captures
  are clean; an acceptance guard and injected-missed-trigger tests are planned
  for a future change. See `docs/V6_ALIGNMENT_INVESTIGATION.md`.
- **Serial console RX pacing:** USART3 RX is single-byte interrupt with
  blocking echo. Very fast unpaced scripted writes at 115200 can drop
  characters/echo bytes; send at normal terminal pace or pace automated serial
  commands (~2 ms/char). Tracked as AUD-11; UDP streaming/recording is
  unaffected.
- FreeRTOS is intentionally not used yet. LwIP is polled from `App_Loop()`.

## Natural next steps

- Add ADC3 for A3-A5 and extend the packet channel count. (Done: 11 channels,
  protocol v3, via `add-adc3-channels` and `expand-analog-channels`.)
- Add a hardware-triggered or timer-DMA acquisition variant and compare jitter.
- Add TCP/HTTP configuration, SD logging, or a ring-buffer host GUI.
- Evaluate FreeRTOS for independent acquisition/network priorities.
- Add calibration (VREFINT-based) and engineering-unit conversion.

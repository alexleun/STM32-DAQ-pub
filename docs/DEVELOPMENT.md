# Development workflow with OpenCode

This repository is arranged so an AI agent can make a change, build it, flash
it, stream data from it, and see the result. The feedback loop is the important
part: never claim a firmware change works without hardware evidence.

## The loop

```text
edit App/ -> build.cmd -> flash.cmd -> monitor.cmd -> udp_receiver.py
                 ^                                      |
                 +---------------- fix ------------------+
```

1. **Edit** application code in `App/`. Touch CubeMX code only inside
   `USER CODE` blocks.
2. **Build** with `build.cmd`; it returns non-zero on failure and prints RAM/
   FLASH usage.
3. **Flash** with `flash.cmd`; it programs over SWD, verifies and resets.
4. **Observe** with `monitor.cmd -Seconds 10` and/or the UDP host tool.
5. **Debug** with `debug.cmd` when logs are not enough.

## Current modules

| Module | Responsibility |
|---|---|
| `App/Src/acq.c` | ring publication, 10 kHz pacing, clock guard, DMA callbacks |
| `App/Src/acq_ring.c` | 16-block single-producer/single-consumer ring |
| `App/Src/net_udp.c` | UDP control (5000), sample packets (5001), stats |
| `App/Src/ui.c` | LED state machine, banner, dashboard, CLI, button |
| `App/Src/app.c` | startup order, one-block-per-loop scheduling, printf retarget |
| `Core/Src/main.c` | CubeMX-generated ADC1/TIM2/DMA/GPIO/USART/I2C init |
| `LWIP/`, `Middlewares/` | CubeMX-generated LwIP 2.1.2 + LAN8742 glue |

Data flow: TIM2 IRQ → ADC1 scan → DMA2 circular → half/full callbacks copy a
block into the ring → `App_Loop()` pops one block and sends a 668-byte UDP
datagram → host validates magic/CRC/sequence.

## End-to-end verification

```bat
build.cmd
flash.cmd
monitor.cmd -Seconds 8
python tools\udp_receiver.py --seconds 10
```

Expected serial status:

```text
[    2.019] ACQ  9984Hz blk=312 drop=0 err=0 | NET up stream=off tx=0 skip=0 | vref=1493 temp=938
```

Expected host summary:

```text
packets      : 1560
invalid      : 0
lost (seq)   : 1        (initial ARP loss is normal)
frame rate   : 10.00 kFrames/s
sample rate  : 50.0 kSPS aggregate (10.00 kSPS/ch)
VREF raw     : min 1491  avg 1494.5  max 1498
```

A 60-second run is the regression check: 0 invalid, 0 board drops, at most one
initial sequence gap.

## Serial console and LEDs

- LD1: 1 Hz heartbeat.
- LD2: ~2 Hz while acquisition is running.
- LD3: off = link down, 1 Hz = link up/no stream, solid = streaming.
- All LEDs ~5 Hz: fault; the console prints the failed subsystem once per second.
- B1 short press toggles compact/dashboard; hold 2 s for `help`. B1 is
  **active-high on PC13** (external pull-down); keep PC13 as input with no pull.

Commands: `help`, `status`, `stream start [ip] [port]`,
`stream stop`, `ui compact|dashboard`, `reset`.

## Multi-board static IP (no DHCP)

- Host: `host-ip.cmd` → `192.168.1.106/24` on the wired NIC only.
- Boards: `build.cmd -BoardIp 192.168.1.51` / `flash.cmd -BoardIp 192.168.1.51`.
- Default board address: `192.168.1.50`; the active address is shown in the
  banner and `status`.
- Host capture: `python tools\udp_receiver.py --board 192.168.1.51`.

## Multiple boards

Two boards are mapped in [docs/BOARDS.md](docs/BOARDS.md):

| Label | IP | ST-LINK SN | COM | MBED |
|---|---|---|---|---|
| DAQ-01 | `192.168.1.50` | `<SN>` | `COM4` | `E:` |
| DAQ-02 | `192.168.1.51` | `<SN>` | `COM5` | `F:` |

- Flash a specific probe: `flash.cmd -StlinkSn <SN>`
- Monitor a specific board: `monitor.cmd -Port COM4` or `-Port COM5`
- MBED fallback: `flash.cmd -MbedOnly -Drive F:`
- MAC addresses are UID-derived, so boards do not collide on the LAN.

## Why this setup works for AI assistance

- One command per step; no IDE clicking.
- Toolchain paths are discovered automatically.
- `printf()` on COM4 gives a text channel to the target.
- UDP + Python gives a high-rate, verifiable data channel.
- GDB/OpenOCD gives registers and backtraces.
- `AGENTS.md` records pins, clocks, ownership and known pitfalls.
- `cubemx.cmd -DryRun` makes regeneration reviewable.

## Example prompts

```text
Add an ADC3 path for A3-A5 (PF3/PF4/PF5) and extend the packet channel count.
Keep the existing A0-A2 and internal channels working. Build, flash, and verify
with the UDP receiver; report the new packet size and sample rate.
```

```text
Add a hardware-triggered acquisition variant using TIM2 TRGO, keep the current
SWSTART fallback selectable at compile time, and compare jitter over a 60-second
capture.
```

```text
Add a TCP command channel that exposes the same START/STOP/STATUS commands as
the UDP control plane. Do not break the existing UDP stream. Build, flash, and
verify with netcat/Python.
```

```text
The stream reports an increasing skip counter under load. Use debug.cmd -Batch
and the packet/ring counters to find whether the bottleneck is TX allocation,
HAL_ETH_Transmit, or the main loop. Propose the smallest fix first.
```

## Test hooks

The serial CLI exposes deterministic edge-case tests:

```text
debug fault               stop acquisition; all LEDs 5 Hz, FAULT once per second
debug stall 1000          pause the acquisition consumer for 1 s
debug txskip 2000         skip UDP transmit for 2 s while streaming
debug linkdown / linkup   simulate link-down for START-refusal testing
```

Stream lifecycle:

```bat
python tools\stream_lifecycle.py --board 192.168.1.51 --no-replace
python tools\stream_lifecycle.py --board 192.168.1.51 --expect-refused
```

For the destination-replacement part, add a second host IPv4 (elevated):

```powershell
.\scripts\host-ip.ps1 -Ip 192.168.1.107 -PrefixLength 24
python tools\stream_lifecycle.py --board 192.168.1.51
.\scripts\host-ip.ps1 -Ip 192.168.1.107 -Remove
```

Observed on the two-board bench: `START` while link-down → `ERR LINK DOWN`;
STOP with 312 packets before and **0** after; destination replacement moved
from `.106` (157 packets) to `.107` (311 packets) with 0 packets left on `.106`.

Examples:

- Ring overflow: `debug stall 1000`, then `status`; expect `dropped` ~140,
  `dma_errors=0`, and acquisition still running. Reset counters with `reset`.
- TX backpressure: start `udp_receiver.py`, then `debug txskip 2000`; expect
  board `skip` ~310 and host `max ts gap` ~2010 ms with `invalid=0`.
- Fault path: `debug fault`; all LEDs blink together at 5 Hz and `FAULT:` prints
  once per second. Press RESET to recover.

## Adding a new source file

Create `App/Inc/foo.h` and `App/Src/foo.c`; CMake globs `App/Src/*.c`
automatically. Re-run `build.cmd` after adding files.

## CubeMX workflow

1. Edit `DAQBoard.ioc` in CubeMX (or edit the file deliberately).
2. `cubemx.cmd -DryRun` to see which generated files would change.
3. `cubemx.cmd` to regenerate into a scratch copy and sync.
4. `build.cmd`, `flash.cmd`, `monitor.cmd`.

`cubemx.cmd` preserves `App/`, `CMakeLists.txt`, `scripts/`, `tools/` and
`Drivers/`. The acquisition peripherals are represented in the `.ioc`, so the
ADC and TIM HAL modules stay enabled and their sources are no longer restored
by the script.

The `.ioc` represents ETH/LwIP, USART3, USB, I2C, clocks, ADC1, TIM2, DMA2 and
the PA3/PC0/PC3 analog pins. To change an acquisition setting, edit the `.ioc`
(or use the CubeMX GUI) and regenerate; do not edit `App/Src/acq.c` for pin,
rank, sampling-time, DMA or NVIC changes. See
[ADC_CONFIG.md](ADC_CONFIG.md) for the full settings table.

## Debugging the acquisition path

`debug.cmd -Batch` stops at `main()` and prints a backtrace. For the ADC path,
register reads are often faster than source stepping:

```text
# ADC1
0x40012000 SR, 0x40012004 CR1, 0x40012008 CR2
0x4001202C SQR1, 0x40012030 SQR2, 0x40012034 SQR3
0x4001204C DR, 0x40012304 common CCR
# DMA2 Stream 0
0x40026410 CR, 0x40026414 NDTR, 0x40026418 PAR, 0x4002641C M0AR
# TIM2
0x40000024 CNT, 0x4000002C ARR, 0x40000004 CR2
```

Known deviation: the TIM2 → ADC hardware TRGO route did not produce
conversions on this board. The TIM2 update ISR writes `ADC_CR2_SWSTART`, which
produced a stable 10.00 kSPS/channel. Do not switch back to TRGO without
re-verifying.

Button note: B1 is **active-high** on PC13. CubeMX's EXTI-rising/no-pull
configuration is correct; adding an internal pull-up holds PC13 high and makes
the button appear dead.

## Safety and scope

- Do not edit `Drivers/` except to restore HAL modules required by the BSP.
- Do not commit `build/`, `compile_commands.json`, or captures.
- Do not "fix" a warning by disabling `-Wall`.
- Do not change clock or pin configuration in source; change the `.ioc`.
- Keep the LwIP heap region and ETH descriptor layout under review.

## Suggested next milestones

1. **ADC3/A3-A5** and a configurable channel map.
2. **Timestamped packet batching** and jitter measurement.
3. **TCP/HTTP control** for configuration and firmware metadata.
4. **SD logging** for untethered capture.
5. **FreeRTOS** for independent acquisition, network and UI priorities.
6. **Calibration** using VREFINT and per-channel gain/offset.

# Design

## Context

See `proposal.md` for motivation and `specs/daq-acquisition/spec.md` /
`specs/daq-streaming/spec.md` for the behavior contract.

Current state that shapes the implementation:

- NUCLEO-F746ZG, STM32F746ZGT6, SYSCLK 72 MHz, HSE 8 MHz bypass.
- The existing firmware is a bare-metal HAL bring-up: USART3 console, LEDs,
  button, and an initialized ETH peripheral with a placeholder MAC.
- Toolchain: STM32CubeIDE 2.2.0 bundled GCC 14.3.1, CMake 4.3, Ninja,
  STM32CubeProgrammer, OpenOCD, GDB.
- STM32CubeMX 6.18.1 headless generation works when driven with
  `config load <ioc>` (not `load`), then `project toolchain CMake`,
  `project path`, `project name`, `project generate`, `exit`.
- The Ethernet link is 100 Mbps; the PC is `192.168.1.106/24`, gateway
  `192.168.1.1`. `192.168.1.50` is free.
- CubeMX-generated LwIP 2.1.2 with `NO_SYS=1` has been validated in a scratch
  project from this `.ioc` (bare-metal polling, static IP, LAN8742 BSP).

## Goals / Non-Goals

**Goals**

- A 5-channel, 10 kHz-triggered acquisition engine with double-buffered DMA and
  a bounded queue.
- A bare-metal UDP data plane that a stock Python host can validate without
  extra libraries.
- Clear, measurable diagnostics on USART3 and in the host tool.
- A build and regeneration workflow that an AI agent can repeat.

**Non-Goals**

- FreeRTOS, TCP/HTTP, DHCP, IPv6, mDNS, SD logging, calibration math, analog
  front-end design, multi-board synchronization.
- Sampling A3-A5 (ADC3-only on this board); the architecture leaves room for a
  second ADC later.
- Changing the 72 MHz clock tree in this change.

## Decisions

### 1. Hybrid configuration: CubeMX for LwIP, BSP code for acquisition

Ethernet/LwIP has a large generated surface (LwIP tree, `lwipopts.h`,
`ethernetif.c`, LAN8742 BSP, PHY link handling). CubeMX generates this reliably
and headlessly from a small set of `.ioc` keys, so use it.

ADC/TIM/DMA setup is compact and timing-sensitive. The `.ioc` key format for
multi-rank ADC scans and DMA streams is verbose and easy to corrupt without the
GUI, so implement it in a dedicated acquisition BSP under `App/Src`. This keeps
the sample layout, trigger rate, and ISR behavior explicit and reviewable.

Consequences:

- `DAQBoard.ioc` owns ETH/LwIP, USART3, USB, I2C, clocks.
- `App/` owns ADC1/TIM2/DMA2 and the sample pipeline.
- A future migration can move the ADC configuration into the `.ioc`; it is not
  required for this change.

Alternatives considered:

- All-CubeMX: cleaner on paper, but the .ioc keys for ADC/DMA/TIM are fragile
  without the GUI and would slow iteration.
- All-hand-written LwIP: too much protocol/PHY glue and a higher regression
  risk; the generated stack is already known-good for this board.

### 2. Bare-metal LwIP (`NO_SYS=1`), polled from the main loop

`MX_LWIP_Process()` receives packets, runs LwIP timers, and polls the PHY link
every 100 ms. This avoids FreeRTOS, matching the current phase. The acquisition
ISR is independent and only touches the ring buffer.

Trade-off: packet processing latency is bounded by the main-loop period. At the
expected packet rate (~156 pps) and a loop that drains one block at a time, this
is comfortably fast. If latency becomes a problem, FreeRTOS is the next step,
not a redesign.

### 3. DMA double buffering with an ISR copy

DMA runs circular over `uint16_t adc_dma[2][320]` (two blocks of 64 frames ×
5 channels). The half-transfer callback owns block 0, the full-transfer callback
owns block 1. Each callback copies its completed block into a free ring slot and
publishes it.

The ADC sequence is paced by TIM2 at 10 kHz. The timer update interrupt sets
`ADC_CR2_SWSTART`; this proved more reliable than routing TIM2 TRGO to the ADC
external trigger on this board. Register-level testing showed the TRGO
configuration (TIM2 `MMS=010`, ADC `EXTSEL=T2_TRGO`, `EXTEN=rising`) was
programmed but produced no conversions, while a software start produced valid
samples and DMA transfers. The timer remains the timebase, the ISR is a single
register write, and the ADC/DMA pipeline is unchanged.

Why copy instead of zero-copy: circular DMA immediately reuses the half that was
just completed. A consumer reading the DMA buffer directly would race with the
next wrap. A 640-byte copy at 156 blocks/s is ~100 KB/s, negligible on a 72 MHz
Cortex-M7, and gives the consumer deterministic ownership.

The DMA callbacks only copy and update indices; they do not call `printf`, LwIP,
or any blocking HAL function.

### 4. Drop-newest SPSC block ring

Capacity: 16 blocks. Producer index (`head`) is written only by the DMA ISR;
consumer index (`tail`) is written only by the main loop. A full ring discards
the incoming block and increments `dropped_blocks`. This is the safe lock-free
policy: the producer never rewinds the consumer's slot.

The alternative (drop oldest) requires the producer to move `tail`, which can
tear a block the consumer is reading. Drop-newest keeps every queued block
internally consistent; the host observes the loss as a sequence gap.

### 5. One block per UDP datagram

Block size: 64 frames × 5 channels × 2 bytes = 640 bytes. Header: 28 bytes.
Datagram: 668 bytes, below the 1472-byte UDP-over-Ethernet limit, so no IP
fragmentation. Packet rate: 10,000 / 64 = 156.25 pps. Payload rate: ~100 KB/s.

Packet header (little-endian):

| Offset | Size | Field | Value / meaning |
|---:|---:|---|---|
| 0 | 4 | magic | ASCII `DAQ1` |
| 4 | 1 | version | 1 |
| 5 | 1 | header_len | 28 |
| 6 | 2 | flags | bit 0 = stream active; others 0 |
| 8 | 4 | sequence | increments per data packet, wraps at 2^32 |
| 12 | 4 | timestamp_ms | `HAL_GetTick()` when the block was published |
| 16 | 4 | sample_rate_hz | per-channel rate, 10000 |
| 20 | 2 | channels | 5 |
| 22 | 2 | frames | 64 |
| 24 | 2 | payload_bytes | 640 |
| 26 | 2 | crc16 | CRC-16/CCITT-FALSE over payload |
| 28 | 640 | payload | frame-major: A0, A1, A2, VREFINT, temp, repeated |

Sequence gaps let the host measure loss without a separate counter.

### 6. UDP control plane with sender-selected destination

The board binds UDP port 5000 and accepts newline-terminated ASCII commands:

- `START` -> stream to the sender's IP on port 5001; reply `OK START <ip>:5001`
- `STOP` -> stop; reply `OK STOP`
- `STATUS` -> reply with state, packets sent, blocks dropped, tx skips, link state
- anything else -> `ERR UNKNOWN`

The host socket is bound to 5001 before sending `START`, so the board's source
address is the receive address. No hard-coded PC IP is needed in the firmware.
Starting again from another host replaces the destination.

### 7. Static network identity and link handling

Static IP `192.168.1.50/24`, gateway `192.168.1.1`, MAC
`02:00:00:00:00:01` (locally administered). LwIP's generated link callback is
used to track link up/down; `STATUS` and the UART diagnostics expose it.
Streaming is refused while the link is down.

### 8. Status presentation and serial console

The board has two display modes:

- **Compact (default)**: one scrolling line every 2 s, no ANSI escapes, safe for
  any terminal:
  ```text
  [ 12.0s] ACQ 10000Hz blk=1875 drop=0 err=0 | NET up stream=ON tx=1874 skip=0
  ```
- **Dashboard (opt-in)**: ANSI clear/home plus a fixed five-line display with
  uptime, acquisition, network/stream, LED legend, and a prompt. It is selected
  with `ui dashboard` or a short press of B1; `ui compact` returns to scrolling
  output.

LED semantics are owned by a non-blocking state machine:

- LD1: 1 Hz system heartbeat.
- LD2: ~2 Hz while acquisition produces blocks, off otherwise.
- LD3: off = link down, 1 Hz = link up/no stream, solid = streaming.
- Fault: all LEDs ~5 Hz; normal patterns suspended.

The serial CLI is line-based and parsed from the main loop. A 128-byte RX ring is
filled by `HAL_UART_Receive_IT`; complete lines are handled without blocking
acquisition. Commands: `help`, `status`, `stream start [ip] [port]`,
`stream stop`, `ui compact|dashboard`, `reset`. The default CLI destination is
`192.168.1.106:5001` when `stream start` is used without arguments.

`printf()` remains the TX path. A status line is ~100 bytes, about 9 ms at
115200, once per 2 s. This bounded blocking is acceptable; the UI is never
called from ISRs. If TX latency becomes a problem, replace `__io_putchar` with a
DMA-backed ring buffer in a follow-up.

### 9. Memory and cache

- D-cache is currently disabled by the startup code. No cache maintenance is
  needed for ADC or ETH buffers.
- LwIP's generated `LWIP_RAM_HEAP_POINTER` is `0x20048000` (16 KB region below
  the ETH descriptors). Keep it, but verify with the linker map that
  `.bss` + stack do not intrude into `0x20048000-0x2004BFFF`.
- ETH DMA descriptors use CubeMX's `.RxDescripSection` / `.TxDescripSection`.
  They are writable RAM sections (verified in the current ELF: VMA 0x2000xxxx,
  LMA in flash), not flash-resident.
- If D-cache is enabled later, invalidate ADC blocks after DMA completion and
  perform the appropriate clean/invalidate around ETH buffers.

### 10. Build integration

Keep the custom CMake project. Add:

- Sources: `LWIP/App/lwip.c`, `LWIP/Target/ethernetif.c`,
  `Drivers/BSP/Components/lan8742/lan8742.c`, and the LwIP stack sources under
  `Middlewares/Third_Party/LwIP/src/{api,core,core/ipv4,core/ipv6,netif,netif/ppp}`.
- Includes: `LWIP/App`, `LWIP/Target`, `Middlewares/Third_Party/LwIP/src/include`,
  `Middlewares/Third_Party/LwIP/system`, the LwIP `netif/ppp` include,
  `Drivers/BSP/Components/lan8742`.

The acquisition BSP needs no new include path; it lives in `App/`.

### 12. UI module boundaries

- `App/Src/ui.c` / `App/Inc/ui.h`: LED state machine, status formatting, command
  parser, button handling, display-mode selection.
- `App/Src/app.c`: initialization and scheduling; calls `UI_Loop()` and
  `MX_LWIP_Process()` once per iteration.
- `App/Src/net_udp.c`: exposes `Net_Start(ip, port)`, `Net_Stop()`,
  `Net_GetStatus()` so both the UDP control plane and the serial CLI can start a
  stream.
- `App/Src/acq.c`: exposes `Acq_GetStats()`; the UI does not read DMA internals.

The UI owns all `printf` formatting so status text does not leak into the
acquisition or network modules. Counter structures are read with interrupts
disabled only for a short snapshot, or use naturally atomic 32-bit reads.

### 11. CubeMX regeneration workflow

Add `scripts/cubemx.ps1` that:

1. Copies `.ioc`, `Core/`, `Drivers/`, `.mxproject` to a scratch directory.
2. Runs CubeMX with `-q` and a script using `config load`, `project toolchain
   CMake`, `project path`, `project name`, `project generate`, `exit`.
3. Syncs generated `Core/`, `Drivers/`, `LWIP/`, `Middlewares/`, and the updated
   `.ioc` back, while leaving `App/`, `CMakeLists.txt`, `scripts/`, and `tools/`
   untouched.
4. Prints a diff summary.

The scratch copy is essential: CubeMX preserves `USER CODE` sections by reading
the existing `Core/Src/main.c` at the generation path. Generating into an empty
directory would lose `App_Init()` / `App_Loop()` calls.

### 13. Multi-board static IPv4 and host networking

The final DAQ LAN may have no DHCP server, so both ends use deterministic
addresses:

- `DAQ_BOARD_IP` is a CMake cache variable (default `0xC0A80132` =
  `192.168.1.50`) passed as a compile definition.
- `LWIP/App/lwip.c` overrides the CubeMX-generated `IP_ADDRESS[]` in the
  `IP_ADDRESSES` USER CODE block, so CubeMX regeneration preserves the override.
- `build.cmd -BoardIp 192.168.1.51` converts the dotted address to a 32-bit
  integer and reconfigures the build; `flash.cmd -BoardIp ...` rebuilds first.
- `host-ip.cmd` self-elevates and sets only the wired Ethernet adapter to
  `192.168.1.106/24`. Wi-Fi remains on DHCP.
- The MAC is derived at runtime as `02` plus five bytes of the MCU UID, so a
  fleet does not share one MAC. `flash.cmd -StlinkSn <SN>` selects the probe
  when several boards are attached.

Alternatives considered: a runtime `ip` command (not persistent without flash
storage), DHCP reservations (requires a server), and a flash-stored board
config (useful later for field re-addressing).

## Migration Plan

1. Snapshot the current verified bring-up (git commit or zip).
2. Add the tested LwIP `.ioc` keys, run the CubeMX sync, remove the now-obsolete
   `MX_ETH_Init`/ETH globals and duplicate ETH MSP, and build. Expected result:
   the existing LED/UART demo still runs and the board answers ping.
3. Add the acquisition BSP and ring buffer; verify UART counters and VREFINT.
4. Add the status UI and CLI: LED semantics, boot banner, compact status, command
   parser, and button modes; verify each LED state and every command on hardware.
5. Add the UDP control/data plane and the Python receiver; verify START/STOP,
   packet rate, sequence continuity, and CRC.
6. Update `AGENTS.md`, `README.md`, and `docs/DEVELOPMENT.md`; archive the
   OpenSpec change.

Rollback: the previous firmware is a single git commit/ELF. Re-flashing it
restores the bring-up demo. The `.ioc` and generated trees can be reverted as a
unit.

## Risks / Trade-offs

- **LwIP/ETH integration regressions** -> use the CubeMX-generated, known-good
  LAN8742 path; verify ping before adding UDP; keep the previous ELF.
- **Duplicate ETH symbols when merging** -> generated `ethernetif.c` owns
  `heth`, descriptors, `TxConfig`, and `HAL_ETH_MspInit`; remove the old
  `MX_ETH_Init`, globals, and MSP implementations from `main.c`/MSP.
- **Fixed LwIP heap overlapping other data** -> reserve
  `0x20048000-0x2004BFFF`, check the map after linking, and add a linker
  assertion if the region is approached.
- **ADC/DMA timing too tight for 10 kHz** -> calculate 59 µs worst case for the
  five-rank scan at 18 MHz ADC clock; verify with counters and reduce internal
  channel sampling time if needed.
- **PC firewall blocks UDP** -> send START from the same socket bound to 5001;
  allow Python on the private network; verify with a local `nc`/Python test.
- **CubeMX regeneration clobbers user code** -> generate in a copy of `Core/`;
  never generate in an empty tree; keep application logic in `App/`.
- **Main-loop latency under load** -> `MX_LWIP_Process()` is called every loop;
  drain at most a bounded number of blocks per iteration and measure `skip`
  counters.
- **Serial TX blocking delays the loop** -> keep status lines short and at 2 s
  cadence; never print from ISRs; move to DMA TX if measured latency becomes a
  problem.
- **ANSI dashboard on a terminal that does not support it** -> dashboard is
  opt-in; compact mode is the default and uses plain text only.
- **UART RX interrupt conflicts with printf** -> `HAL_UART_Receive_IT` and
  blocking TX share USART3; the HAL serial driver handles this, but keep the RX
  callback short and re-arm it on errors.

## Open Questions

- If the user's sensors are wired to A3-A5 rather than A0-A2, add an ADC3 path in
  a follow-up change; the packet format already carries a channel count.
- If 10 kHz per channel is too slow/fast, make the TIM2 period a single constant
  and re-verify; the protocol advertises the actual rate.

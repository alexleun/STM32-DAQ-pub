# Design

## Context

See `proposal.md` — Why. The pin audit against `DAQBoard.ioc` and the
NUCLEO-F746ZG LQFP144 pin map gives 114 GPIO lines, of which 49 are assigned
(45 signal pins plus the four oscillator pins PC14/PC15/PH0/PH1) and **65 are
free**:

| Port | Used | Free | Free pins |
|---|---:|---:|---|
| PA | 15 | 1 | PA15 (JTAG `JTDI`; leave unused) |
| PB | 8 | 8 | PB2, PB4, PB5, PB6, PB10, PB11, PB12, PB15 (fragmented; PB4 is `NJTRST`) |
| PC | 9 | 7 | PC6-PC12 (one contiguous 7-bit run) |
| PD | 2 | 14 | PD0-PD7 (contiguous 8 bits), PD10-PD15 (contiguous 6 bits) |
| PE | 0 | 16 | PE0-PE15 (the whole port, contiguous 16 bits) |
| PF | 9 | 7 | PF0-PF2, PF11-PF13, PF15 |
| PG | 4 | 12 | PG0-PG5, PG8-PG10, PG12, PG14, PG15 |
| PH | 2 | 0 | HSE pins |

The current firmware owns PA0/PF14 (shared clock), PA3/PC0/PC3/PA5/PA6/PB1/
ADC3 pins (analog), PA4 (PA4 generator), ETH/USB/USART3/SWD pins, PC13 (B1),
LEDs PB0/PB7/PB14 and I2C1 PB8/PB9. None of the free pins are used by the
acquisition, network, clock or generator paths.

Control commands follow the existing pattern: `net_udp.c` matches a command
prefix and calls a module `*_Execute()` into a reply buffer; `ui.c` does the
same for serial commands and owns the `help` and detailed `status` text.
`SigGen_Execute()` and `ClockSync_Execute()` are the templates.

## Goals / Non-Goals

**Goals:**

- One 16-bit digital port on GPIOE with per-line direction, output latch,
  input sampling and pull selection.
- A single command grammar shared by UDP and the serial console.
- Safe startup/reset state and no disturbance of acquisition or streaming.
- Host API, CLI/console, simulator and window dialog at the same level as the
  signal generator.

**Non-Goals:**

- Adding digital inputs to the 10 kHz sample stream (would require a new
  packet version and host recorder changes).
- A second port on the remaining free pins (PD0-PD7 is a clean 8-bit
  follow-up if needed).
- Edge counters, input capture, PWM, quadrature decoding or open-drain outputs.
- 5 V operation or on-board level shifting.
- Persisting direction/output state across reset.

## Decisions

### Use the complete GPIOE port for the first 16-bit DIO port

GPIOE is the only completely free port: PE0-PE15 are all unassigned, exposed on
the NUCLEO-F746ZG headers, and not shared with analog, Ethernet, USB, serial,
clock-sync or generator functions. A single port gives atomic 16-bit ODR/IDR
access and supports a 16-bit bus as well as two 8-bit halves (DIO0-DIO7 and
DIO8-DIO15). Leaving PD0-PD7 and the other 49 free lines untouched keeps the
change small and leaves room for a later 8-bit expansion.

Alternatives considered: two 8-bit ports would spend more pins and add a second
command namespace; a fixed 8-input/8-output split would be simpler but less
flexible and would not offer a full 16-bit output bus.

### Per-line direction and a separate 16-bit output latch

Direction is a 16-bit mask (1 = output, 0 = input) and the output latch is a
separate 16-bit value. `DIO OUT` replaces the latch, `DIO SET`/`DIO CLR` update
masked bits atomically, and changing direction never changes the latch. This
covers a 16-bit bidirectional bus, 8-in/8-out operation and single-bit
set/clear with one grammar. `in` returns the physical pin sample (IDR), so
outputs read back their driven value as well.

Masks are 1-4 hexadecimal digits with optional `0x`; replies use four lowercase
hex digits so host parsing and tests are deterministic. Unlike the ASCII
commands, the port is four hexadecimal digits for all DIO fields.

### Safe default state owned by CubeMX, runtime direction in `dio.c`

`DAQBoard.ioc` will declare PE0-PE15 as `GPIO_Input` with pull-down and labels
`DIO0`-`DIO15`. `MX_GPIO_Init()` therefore sets the safe state at reset: all
inputs, pull-downs, output latch zero. `Dio_Init()` called from `App_Init()`
synchronises the software shadow (`dir=0`, `out=0`, `pull=down`) after
`MX_GPIO_Init()`.

Runtime commands live in `App/Src/dio.c` and `App/Inc/dio.h`. HAL `GPIO_Init`
is used to change the mode/pull of the selected GPIOE pins; the output latch is
written before pins are switched to output so a newly enabled output drives its
intended value rather than a stale latch. Inputs are sampled from `GPIOE->IDR`
ending at `0xFFFF`. `DIO RESET` returns the shadow and hardware to the boot
state. No ISR or DMA is involved; command handling remains in the main loop.

### Shared command parser and reply

`Dio_Execute(const char *args, char *reply, size_t len)` in `dio.c` handles the
`DIO` subcommands after the command keyword and formats the exact reply string.
`net_udp.c` routes `DIO`/`DIO ...` to it and sends the reply; `ui.c` routes the
same commands over USART3. Invalid syntax or out-of-range masks produce
`ERR DIO` before touching the hardware, so state is unchanged. `help` lists
the commands and detailed `status` prints the `DIO` status line. Reply lengths
fit the existing UDP reply buffer and serial line buffer.

### No sample-stream protocol change

`DIO` commands are accepted independently of streaming and do not touch TIM2,
ADC, DMA, the ring, the packet header or sequence counters. Digital inputs are
read on demand by `DIO READ`; they are not part of protocol v5. Synchronous
digital capture would need a protocol version bump and is intentionally
deferred.

### Host support mirrors the board grammar

- `host/stm32daq/client.py`: a `DioState` value with direction, output, pin
  sample and pull fields; `DaqClient.dio(arguments)` plus convenience methods
  for status/read/direction/out/set/clear/pull/reset. Errors raise `DaqError`.
- `host/stm32daq/sim.py`: port state (`dir`, `out`, `pull`) and a pin-sample
  model; output bits read the latch, input bits read an injected external mask
  when driven and otherwise follow the pull mode. This lets demo mode and
  tests exercise readback and pull behavior without hardware.
- `host/stm32daq/interp.py` and `cli.py`: `dio` command with the same
  arguments as the board; `daq dio --board <ip> [status|dir <mask>|...]`.
- `host/stm32daq/gui/dio.py` and `gui/main_window.py`: a `Digital I/O...`
  Tools action and a `DioDialog` for the active board, following
  `SignalDialog` (Apply, per-board retargeting, errors reported in-dialog).
  The dialog shows DIO0-DIO15 with direction, output latch and pin level,
  pull selector, Read and Reset. Apply writes the output latch before the
  direction mask to avoid driving a stale value.

### Verification

- Host pytest covers reply parsing, API error handling, simulator loopback and
  injection, interpreter/CLI grammar, and offscreen dialog behavior.
- Firmware bench: boot/reset status, loopback DIO0->DIO1 (or DIO0->DIO8),
  external 3.3 V/GND input levels, `DIO PULL` up/down/none on a floating input,
  output readback, `DIO SET`/`CLR`, invalid commands, serial/UDP reply parity,
  and a stream-independence run with zero invalid packets and unbroken
  sequence. A resistor/LED or meter on one output confirms actual drive.

## Risks / Trade-offs

- **Header access / pin location** → PE0-PE15 are spread across the Arduino and
  Morpho headers; document every pin and header location in `docs/PINOUT.md`
  and verify against the board silkscreen before wiring.
- **3.3 V only** → external 5 V signals can damage the MCU; document 3.3 V CMOS
  limits and require level shifting for 5 V logic; boot state is high impedance
  input.
- **Direction-change glitches** → update the output latch before enabling an
  output and return to inputs on `DIO RESET`; document that switching a line
  to output drives its current latch bit immediately.
- **Weak internal pulls** (~40 kΩ) are unsuitable for long noisy cables →
  document external pull/termination when needed.
- **Main-loop command latency** → commands are handled where UDP control and
  serial commands already run, not in ISRs; no acquisition timing impact.
- **Library init overlap** → only `dio.c` changes direction/pull after
  `MX_GPIO_Init()`; CubeMX owns the boot pin configuration. Run
  `cubemx.cmd -DryRun` before syncing and build/flash immediately after.
- **No synchronous digital capture** → sampling an external digital bus on the
  ADC timebase remains unavailable; users needing that must wait for a future
  stream-protocol extension.

## Migration Plan

No wire-protocol version or capture-format change. Old firmware replies
`ERR UNKNOWN` to `DIO`; new host commands report that error without affecting
the board. No persistent state or migration is needed. Rollback is reverting
the firmware, `.ioc` regeneration and host changes; unplug the DIO wiring.

## Open Questions

None. A second 8-bit port on PD0-PD7 and synchronous digital capture are
explicitly deferred follow-ups.

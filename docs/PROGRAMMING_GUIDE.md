# Programming guide

A short, task-oriented guide for writing your own program against the
STM32-DAQ: a host program in Python, a raw UDP client, or a change to the
firmware. The runnable companion is [`examples/quickstart`](../examples/quickstart/README.md).

Three layers are available:

| Layer | Use it when | Start here |
|---|---|---|
| Python host package `stm32daq` | You want blocks, captures and control without touching sockets | [Part 1](#part-1--read-blocks-from-python) |
| Raw UDP protocol | You write in another language or want the wire format | [Part 5](#part-5--talk-to-the-board-without-the-library) and [UDP_PROTOCOL.md](UDP_PROTOCOL.md) |
| Firmware `App/` | You need a new channel, command or behaviour on the board | [Part 6](#part-6--extend-the-firmware) |

## Five-minute setup

The host package has no runtime dependencies (the Qt window lives in the
optional `[gui]` extra). From the repository root:

```bat
python -m pip install -e host
python examples\quickstart\demo.py
```

The first command installs the `stm32daq` package and the `daq` command; the
second runs the quickstart demo against the built-in simulator, so **no board
is needed**. With a board on the network:

```bat
python examples\quickstart\demo.py --board 192.168.1.50
python -m pytest host\tests
```

The demo works without installing the package too: it adds `host/` to
`sys.path` if `stm32daq` is not importable.

---

## Part 1 — Read blocks from Python

A board is a UDP control port (5000) plus a data port the host chooses. The
`DaqClient` opens both and runs a receive thread, so callbacks never block a
GUI or your main loop.

```python
from stm32daq.client import DaqClient

client = DaqClient("192.168.1.50", data_port=5001)
info = client.connect()            # sends HELLO and starts the receive thread

print(info.name, info.firmware, info.proto, info.clock_role)
print(info.names)                  # ('A0', 'A1', ..., 'VREF', 'TEMP')

def on_block(block):
    # block.values is frames x channels of raw u16 counts
    print(block.sequence, block.sync_tick, block.role, block.values[-1][:3])
    if block.dio is not None:
        print(f"DIO word: 0x{block.dio[-1]:04x}")

client.subscribe(on_block)
client.start()                     # START 5001: the board streams to us
...
client.stop()                      # STOP
client.close()
```

Facts about a block (`SampleBlock`):

| Field | Meaning |
|---|---|
| `sequence` | packet counter; a gap in this value is lost UDP |
| `timestamp_ms` | board uptime when the block was published |
| `sample_rate_hz`, `channels`, `frames` | read from the packet header (normally 10000, 17, 40) |
| `values` | tuple of frames; each frame is a tuple of unsigned 12-bit counts in `info.names` order |
| `sync_tick` | `None` for protocol v4, otherwise the trigger count of the block's **last** frame |
| `role` | `standalone`, `master` or `slave` from the header flags |
| `dio` | protocol v6: tuple of 40 16-bit DIO words (one per frame, bit N = DIO<N>/PE<N>); `None` for v1-v5 |

Use `client.snapshot()` for health counters (`packets`, `frames`, `invalid`,
`lost`, `sync_gaps`, `missing_frames`, `timeline_unknown`, `timeline_restarts`,
`pps`, `rate_hz`, `connected`, `fault`) and `client.status()` for the board's
own `STATUS` reply as a dict (`link`, `stream`, `tx`, `skip`, `test_skip`,
`pbuf_alloc_fail`, `udp_send_fail`, `link_unavailable`, `rate`, `clock`,
`tick`, `fault`). Both are safe to call while streaming.

`lost` remains the UDP header-sequence-gap count. `sync_gaps` and
`missing_frames` count confident forward `sync_tick` discontinuities (for
example local ring drops or TX skips that do not advance the packet sequence);
`timeline_unknown` counts discontinuities that could not be confidently
classified, and `timeline_restarts` counts explicit restart/epoch re-anchors.
32-bit `sync_tick` wraparound is handled separately from restarts.

To try this without hardware, run the built-in simulator in the same process:

```python
from stm32daq.sim import Simulator

sim = Simulator(host="127.0.0.1", control_port=0).start()
client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5001)
```

`sim.control_port` is the random port chosen by `control_port=0`; call
`sim.stop()` when done. `python -m stm32daq.sim` runs one standalone.

---

## Part 2 — Record a session

`Session` subscribes to the client and writes `data.csv`, `meta.json` and
`events.log` on a writer thread.

```python
from stm32daq.session import Session

session = Session(client, capture_root="D:\\runs")
folder = session.start(
    run_name="pump-test",
    operator="alex",
    note="valve at 20 %",
    channels=["A0", "A2", "VREF"],     # None logs every channel
)
client.start()
...
session.mark("valve closed")           # written to events.log
summary = session.stop()               # {"counts": {...}, "duration_s": ...}
```

The CSV columns are `time_s, sequence, frame, tick,` then the logged analog
channels in `HELLO` order (`tick` is present for protocol v5/v6). For protocol
v6 a `DIO` column is appended with four lowercase hex digits per frame;
`meta.json` also carries a `dio` descriptor (`bits=16`, pins `PE0-PE15`,
column `DIO`, encoding `hex4`). `time_s` is seconds since capture start;
samples stay raw counts. `meta.json` is the data dictionary: channel
descriptors, the logged flags, the wall-clock anchor and a `clock` object
(role, master address, armed flag, latched tick, offset in ticks). The
`counts` object also records `lost_packets` (UDP sequence gaps) separately from
`sync_gaps`, `missing_frames`, `timeline_unknown` and `timeline_restarts`;
timeline events are also written to `events.log` (CSV columns are unchanged).
Never separate a CSV from its `meta.json`.

`session.recording`, `session.folder` and `session.elapsed_s` let a UI show
progress. A capture is refused while another session is recording on that
client, and when every channel is deselected.

---

## Part 3 — Control the board

Commands travel on the control port; a refusal raises `DaqError` with the
board's `ERR ...` text.

```python
from stm32daq.client import DaqError

client.set_rate(5000)                  # 10000/5000/2000/1000, refused while streaming
client.sig("wave triangle")            # one SIG subcommand per call
client.sig("freq 100")
client.sig("on")                       # PA4 signal generator
print(client.sig())                    # "SIG state=on wave=triangle ..."
client.sig("off")

print(client.status()["fault"])        # "none", "sync-clock" or "acq"
```

The signal generator is the quickest way to inject a known waveform into the
analog inputs (see [UDP_PROTOCOL.md](UDP_PROTOCOL.md#signal-generator-sig)).

### Digital I/O (DIO0-DIO15)

GPIOE PE0-PE15 is a 16-bit digital port. The board boots with all lines as
inputs with pull-downs; configure direction before driving a line. Lines are
3.3 V CMOS only (see [PINOUT.md](PINOUT.md#digital-io-port-dio0-dio15)).

```python
state = client.dio_status()
print(state.direction, state.output, state.pins, state.pull)

client.dio_dir(0x0001)                 # DIO0 output, DIO1-DIO15 inputs
client.dio_out(0x0001)                 # DIO0 drives high
client.dio_set(0x0002)                 # set latch bit 1
client.dio_clr(0x0001)                 # clear latch bit 0
print(client.dio_read())               # 16-bit physical pin sample
client.dio_pull("up")                  # input pull: down, up or none
client.dio_out(0x0001)                 # latch high, then DIO0
client.dio_dir(0x0001)                 # drives high without a low glitch
client.dio_reset()                     # all inputs, pull-down, latch 0

client.dio("out 0005")                 # raw DIO command; raises DaqError on ERR DIO
```

The console and CLI share the same command grammar:

```text
dio
dio dir 00ff
dio out 0055
dio set 0004
dio clr 0001
dio read
dio pull up
dio reset
```

`daq dio --board 192.168.1.51 dir 00ff` sends the same command from a terminal.
`DIO` commands do not disturb an active sample stream. `client.dio()` raises
`DaqError` with `ERR DIO` when a mask or pull value is refused.

---

## Part 4 — Shared clock from your program

A board is `standalone` by default. A wired pair can run as `master` (drives
CLK on PA0 and SYNC on PF14) and `slave` (triggers from the CLK edges). Arming
makes the master pulse SYNC once; every board latches its trigger count and the
host computes `offset = master_latched - slave_latched`.

```python
master = DaqClient("192.168.1.50", data_port=5001)
slave = DaqClient("192.168.1.51", data_port=5002)
master.connect()
slave.connect()

master.sync_role("master")             # stops/restarts acquisition, resets the tick
slave.sync_role("slave")
master.start()
slave.start()                          # a simulator needs streaming to advance its tick

before = (int(master.sync_status()["epoch"]), int(slave.sync_status()["epoch"]))
master.sync_arm()
while True:                            # the pulse fires on the master's next trigger
    sm, ss = master.sync_status(), slave.sync_status()
    if int(sm["epoch"]) > before[0] and int(ss["epoch"]) > before[1]:
        break

offset = int(sm["latched"]) - int(ss["latched"])
# for any later slave block: master_tick = (block.sync_tick + offset) & 0xFFFFFFFF
```

Notes:

- A slave that sees no CLK edge for 10 ms faults (`fault=sync-clock`); only a
  board reset clears it. Reconnect the wire and reset before re-arming.
- A role change stops the stream, resets the tick/latch/epoch and restarts
  acquisition. Set roles before you start a session, then arm.
- Pass the offsets to `Session.start(clock={...})` so they land in `meta.json`,
  e.g. `{"role": "slave", "master": "192.168.1.50", "armed": True,
  "latched_tick": int(ss["latched"]), "offset_ticks": offset}`.
- The tick is a free-running 32-bit trigger count: it wraps after about 119 h
  at 10 kHz, so do arithmetic modulo 2^32.
- The residual board-to-board skew is about 3.8 µs; see
  [BOARDS.md](BOARDS.md#shared-clock-wiring) for the wiring and measurement.

`client.sync_status()` returns the parsed `SYNC STATUS` reply as a dict. Use
`client.sync("status")` if you want the raw line.

---

## Part 5 — Talk to the board without the library

The protocol is plain ASCII control plus binary datagrams on UDP. A minimal
client is about 40 lines: [`examples/quickstart/raw_udp.py`](../examples/quickstart/raw_udp.py)
is a complete, dependency-free implementation. Outline:

1. Send `HELLO\n` to UDP 5000; the reply starts with `HELLO stm32-daq ...`
   followed by one `CH <index> <name> <unit> <uV/count>` line per channel and
   `CHEND`.
2. Bind a local UDP socket and send `START <port>\n`; the board streams to
   that port. `STOP\n` ends the stream.
3. Each datagram is a little-endian header plus 40 frames of 17 `u16` analog
   samples. Version 4 headers are 28 bytes; versions 5 and 6 are 32 bytes with
   `sync_tick` after the CRC (`<4sBBHIIIHHHHI`). Version 6 appends 40
   little-endian `u16` DIO words (one per frame, bit N = DIO<N>/PE<N>) after
   the 1360-byte analog payload: `payload_bytes=1440`, total datagram
   **1472 bytes**. Check the magic `DAQ1`, `header_len`, the version-specific
   payload size, and CRC-16/CCITT-FALSE over the full payload.
4. `flags` bit 0 = stream active, bit 1 = `sync_tick` valid, bits 2-3 = clock
   role (0 standalone, 1 master, 2 slave).

Control commands also include `SYNC ...`, `SIG ...`, `DIO ...` and `RATE ...`;
the full field table, replies, errors and legacy versions are in
[UDP_PROTOCOL.md](UDP_PROTOCOL.md). The same parser is in
`stm32daq.protocol` (`decode_packet`, `parse_header`, `unpack_frames`).

---

## Part 6 — Extend the firmware

Application code lives in `App/`; hardware configuration lives in
`DAQBoard.ioc` and is generated into `Core/` and `LWIP/` by CubeMX.

| File | Responsibility |
|---|---|
| `App/Src/app.c` | `App_Init` start-up order and the cooperative `App_Loop` |
| `App/Src/acq.c` | trigger source, ADC DMA callbacks, block merge, ring publication |
| `App/Src/acq_ring.c` | lock-free SPSC ring between the DMA ISR and the main loop |
| `App/Src/clock_sync.c` | shared clock roles, tick counter, SYNC pulse, EXTI handlers |
| `App/Src/net_udp.c` | UDP control commands (`udp_recv_cb`) and the v6 data packet |
| `App/Src/sig_gen.c` | PA4 DAC table + TIM6/DMA waveform generator and `SIG` commands |
| `App/Src/dio.c` | GPIOE 16-bit digital I/O, safe state and `DIO` command parser |
| `App/Src/ui.c` | LEDs, serial banner/dashboard, console commands, button |

The main loop runs `MX_LWIP_Process()`, drains up to four blocks from the ring
and sends them, calls `ClockSync_Loop()` and `UI_Loop()`. Interrupts only fill
buffers and increment counters.

**Add a module.** Create `App/Inc/foo.h` and `App/Src/foo.c`, declare the small
`Foo_*` functions in the header, and call them from `App_Init`/`App_Loop`
(`app.c`). CMake globs `App/Src/*.c`; just re-run `build.cmd`.

**Add a serial command.** In `App/Src/ui.c`, add a branch to
`ui_execute_command()` and a line to `ui_print_help()`. Keep replies short
(`printf(...)`) — stdout is USART3 at 115200 through `__io_putchar()`.
`clock_sync.c` (`ClockSync_Execute`) and `sig_gen.c` (`SigGen_Execute`) show
the pattern of a self-contained command handler.

**Add a UDP command.** In `App/Src/net_udp.c` `udp_recv_cb()`, add a branch
that calls your handler and replies with `send_reply(addr, port, "...")`.
Never block or `printf()` from the callback; it runs in the main loop inside
`MX_LWIP_Process()`.

**Change pins, ranks, timers, DMA or NVIC.** Edit `DAQBoard.ioc` (or use the
CubeMX GUI) and regenerate with `cubemx.cmd` — CubeMX shows a confirmation
dialog even headless, so watch the screen and click OK. `cubemx.cmd -DryRun`
previews the diff. Do not duplicate peripheral init or IRQ handlers in `App/`;
the generated ones are in `Core/Src/main.c` and `Core/Src/stm32f7xx_it.c`.
Put edits to generated files inside `USER CODE` blocks only.

**Rules that keep the acquisition path healthy** (full list in
[AGENTS.md](../AGENTS.md)):

- no dynamic allocation and no blocking delays in `App_Loop()`;
- timing with `HAL_GetTick()` and unsigned subtraction `(now - last) >= period`;
- read ISR-updated timestamps *before* the tick snapshot so the subtraction
  cannot underflow;
- keep the ring drop-newest and never move the consumer index from the ISR;
- the TIM2 trigger ISR must outrank the ADC DMA ISR, and the block merge and
  CRC must stay table-driven/unrolled.

**Build, flash, observe:**

```bat
build.cmd                 :: Debug build (prints RAM/FLASH usage)
flash.cmd                 :: SWD program, verify and reset
monitor.cmd -Seconds 10   :: serial status (COM4/COM5; pass -Port with two boards)
python tools\udp_receiver.py --seconds 10
debug.cmd -Batch          :: stop at main() and print a backtrace
```

The serial CLI has deterministic test hooks: `debug fault`, `debug stall
<ms>`, `debug txskip <ms>`, `debug linkdown` / `debug linkup`, plus `sync ...`
and `sig ...` (see [UDP_PROTOCOL.md](UDP_PROTOCOL.md) and
[DEVELOPMENT.md](DEVELOPMENT.md)).

**Serial RX pacing note:** the serial console uses single-byte interrupt RX
with blocking echo. Very fast, unpaced scripted writes at 115200 can drop
characters/echo bytes; use normal terminal pace or pace automated serial
commands (~2 ms per character). This is tracked with AUD-11 and does not affect
the UDP stream or recorded data.

**V6-01 known conditional limitation:** the current acquisition firmware
assumes every trigger starts one conversion on both ADC1 and ADC3. A missed or
delayed `SWSTART` can shift analog/DIO frames without the existing duplicate-
half `ADC sync` fault; the investigation and proposed future guard are in
[V6_ALIGNMENT_INVESTIGATION.md](V6_ALIGNMENT_INVESTIGATION.md). Normal 36 MHz
bench runs are clean, and no acquisition-core change was made in v0.2.1.

---

## Where to go next

- [HOST_APP.md](HOST_APP.md) — the window, CLI, capture format and network checklist
- [UDP_PROTOCOL.md](UDP_PROTOCOL.md) — command and packet reference
- [BOARDS.md](BOARDS.md) — multi-board wiring, shared clock and the fleet
- [PINOUT.md](PINOUT.md) and [ADC_CONFIG.md](ADC_CONFIG.md) — pins, clocks and CubeMX settings
- [DEVELOPMENT.md](DEVELOPMENT.md) — the build/flash/observe workflow and test hooks
- [AGENTS.md](../AGENTS.md) — engineering rules and pitfalls

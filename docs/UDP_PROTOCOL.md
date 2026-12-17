# UDP protocol

The board uses IPv4/UDP with a static address:

| Item | Value |
|---|---|
| Board IP | `192.168.1.50` default; per-board via `build.cmd -BoardIp` |
| Netmask | `255.255.255.0` |
| Gateway | `192.168.1.1` (optional on an isolated LAN) |
| MAC | UID-derived `02:xx:xx:xx:xx:xx` (unique per board) |
| Control port | UDP `5000` |
| Data port | UDP `5001` default; chosen per `START [<port>]` |

## Control plane (port 5000)

Commands are ASCII, case-insensitive, and may be terminated with `\r\n`, `\n`,
or no terminator.

| Command | Reply | Effect |
|---|---|---|
| `START [<port>]` | `OK START <ip>:<port>` | Stream to the sender on port 5001, or on the given port (1024-65535) |
| `STOP` | `OK STOP` | Stop the stream |
| `STATUS` | `STATUS link=<up/down> stream=<on/off> tx=<n> skip=<n> test_skip=<n> pbuf_alloc_fail=<n> udp_send_fail=<n> link_unavailable=<n> channels=<n> rate=<hz> port=<port> clock=<role> tick=<n> fault=<none/sync-clock/acq>` | Query state, counters, role, tick and fault |
| `HELLO` / `INFO` | identity line + one `CH` line per channel + `CHEND` | Discover identity, capability and channel metadata |
| `RATE <hz>` | `OK RATE <hz>` | Select the trigger rate (standalone/master only) |
| `SYNC ...` | `SYNC ...` / `OK SYNC ...` | Shared clock: role, arm, status, rate |
| `SIG ...` | `SIG ...` / `OK SIG ...` | Control the PA4 test-signal generator |
| `DIO ...` | `DIO ...` / `OK DIO ...` / `ERR DIO` | Control the 16-bit GPIOE digital I/O port |
| anything else | `ERR UNKNOWN` | No state change |

A `START` received while the Ethernet link is down returns `ERR LINK DOWN` and
does not start a stream. A later `START` from a different host replaces the
destination. `START <port>` with a port outside 1024-65535 returns `ERR PORT`
and leaves the current stream untouched. The optional port is what lets two
boards stream to one host: each board is started with a different port, so the
host runs one receiver per port.

`RATE` is refused with `ERR RATE BUSY` while a stream is active, and with
`ERR RATE (10000, 5000, 2000, 1000)` for any other value. On a slave it is
refused with `ERR RATE (the master owns the rate)`. Changing the rate resets the
TIM2 counter, so at most one trigger interval is elongated; the next packet
header carries the new `sample_rate_hz`.

In `STATUS`, legacy `skip` keeps its original meaning: the sum of simulated TX
skips, `pbuf` allocation failures and `udp_sendto` failures. `link_unavailable`
is reported separately for send attempts refused while streaming with the link
down, and is not included in legacy `skip`. `skip=<n>` is retained so existing
hosts keep working; the new tokens are additive.

### Shared clock (`SYNC`)

| Command | Reply | Effect |
|---|---|---|
| `SYNC` / `SYNC STATUS` | `SYNC role=<r> tick=<n> latched=<n/no> epoch=<n> armed=<yes/no> rate=<hz> meas=<hz> lost=<yes/no>` | Clock state and the latched trigger count |
| `SYNC ROLE <r>` | `OK SYNC ROLE <r> counters reset` | `standalone`, `master` or `slave`; stops the stream, restarts acquisition |
| `SYNC ARM` | `OK SYNC ARM pending` | Master only: pulse SYNC at the next trigger and latch the tick |
| `SYNC RATE <hz>` | `OK SYNC RATE <hz>` | Master/standalone: change the rate; slave: label only |

Changing the role stops the stream and resets the tick, latch and epoch. The
role is stored in an RTC backup register, so it survives a reset; `standalone` is
the factory default. `epoch` increments on every accepted SYNC latch, which lets
a host reject a stale latch after arming. A slave that sees no `CLK` edge for
10 ms sets the `SYNC CLOCK` fault, stops publishing and reports
`fault=sync-clock` in `STATUS`; recovery is a reset.

### Signal generator (`SIG`)

PA4 (DAC1_OUT1) can output a test waveform independently of acquisition and
streaming. The generator is off after reset.

| Command | Reply | Effect |
|---|---|---|
| `SIG` / `SIG STATUS` | `SIG state=<on/off> wave=<name> freq=<hz> amp=<counts> offset=<counts>` | Query the generator |
| `SIG ON` / `SIG OFF` | `OK SIG ...` | Start or stop the output; off drives PA4 to 0 |
| `SIG WAVE <name>` | `OK SIG ...` | `sine`, `triangle`, `ramp`, `square`, `saw` or `dc` |
| `SIG FREQ <hz>` | `OK SIG ...` | 1.000-10000.000 Hz |
| `SIG AMP <counts>` | `OK SIG ...` | Peak amplitude 0-2047 |
| `SIG OFFSET <counts>` | `OK SIG ...` | Offset 0-4095 |
| `SIG RESET` | `OK SIG ...` | Sine, 1 kHz, 1 V peak, 1.65 V offset, output off |

Amplitude and offset are DAC counts, and `offset ± amp` must stay inside
0-4095; otherwise the command is refused. At the nominal 3.3 V reference one
count is about 0.806 mV. The output buffer cannot reach the rails, so settings
near 0 or 4095 clip (the bench sees about 61-4043 counts).

`triangle` is symmetric, `ramp` is a rising one-way ramp and `saw` is a falling
one-way ramp. The skew preset is a triangle at 122.07 Hz, 2047 amplitude and
2048 offset, whose rising slope is 1 count/µs. The serial console keeps
`debug sig on|off` as an alias for that preset. The period uses 256 points below
3.9 kHz and fewer (at least 32) up to 10 kHz, with the DAC update rate capped at
1 MSPS.

Only PA4 is available: DAC1_OUT2 is PA5, which is analog input A6 on this board.

### Digital I/O (`DIO`)

GPIOE is a 16-bit digital I/O port: DIO0-DIO15 are PE0-PE15 (mask bit 0 =
PE0, bit 15 = PE15). The pins are 3.3 V CMOS only; see
[PINOUT.md](PINOUT.md#digital-io-port-dio0-dio15) for header locations. Boot
and reset leave all 16 lines as inputs with pull-down and a zero output latch.
Masks are one to four hexadecimal digits with an optional `0x` prefix; invalid
commands or masks return `ERR DIO` and change nothing.

| Command | Reply | Effect |
|---|---|---|
| `DIO` / `DIO STATUS` | `DIO dir=<d> out=<o> in=<i> pull=<p>` | Query direction, output latch, pin sample and input pull |
| `DIO DIR <mask>` | `OK DIO dir=<d> out=<o> in=<i> pull=<p>` | Set direction: 1 = output, 0 = input |
| `DIO OUT <mask>` | `OK DIO ...` | Replace the 16-bit output latch |
| `DIO SET <mask>` / `DIO CLR <mask>` | `OK DIO ...` | Set or clear masked output-latch bits |
| `DIO READ` | `DIO in=<i>` | Sample all 16 physical pin levels |
| `DIO PULL <down\|up\|none>` | `OK DIO ...` | Select the internal pull for input lines |
| `DIO RESET` | `OK DIO dir=0000 out=0000 in=<i> pull=down` | All inputs, pull-down, latch zero |

`<d>`, `<o>` and `<i>` are four lowercase hex digits. `in` reflects the
physical pins, including output pins read back from the pad. Changing the
output latch never changes direction; switching a line to output immediately
drives its current latch bit. `DIO` commands are accepted while streaming and
do not stop, restart or renumber the sample stream. Example:

```text
DIO OUT 0001
OK DIO dir=0000 out=0001 in=0001 pull=down
DIO DIR 0001
OK DIO dir=0001 out=0001 in=0001 pull=down
DIO PULL up
OK DIO dir=0001 out=0001 in=ffff pull=up
DIO READ
DIO in=ffff
DIO OUT 10000
ERR DIO
```

### Discovery (`HELLO`)

One datagram, line oriented, terminated by `CHEND`:

```text
HELLO stm32-daq fw=1.0.0 proto=6 ch=17 frames=40 rate=10000 dio=16 board=192.168.1.51 clock=standalone up=123s
CH 0 A0 V 811
CH 1 A1 V 811
...
CH 14 A14 V 811
CH 15 VREF V 811
CH 16 TEMP raw 0
CHEND
```

Each `CH` line is `<index> <name> <unit> <nominal uV/count>`. The order and count
match the payload: a host can build its channel table from this reply instead of
hard-coding a layout per protocol version. `811` is `VDDA/4095` at 3.32 V; for
absolute volts the host still applies the ratiometric correction from VREFINT
(`raw * 1.21 V * 4095 / vref_raw / 4095`). `TEMP` is reported as `raw` with scale
`0`. `dio=16` advertises synchronous digital capture (the 16 GPIOE pins in the
v6 DIO trailer); the `CH` descriptors still describe the 17 analog channels.
Older firmware omits `dio` and ignores `HELLO`, so the shipped tools fall back
to a built-in layout table (and accept the same reply shape from future
firmware).

## Data plane (port 5001 by default)

One UDP datagram carries exactly one acquisition block, little-endian.
The current firmware sends **protocol version 6**: 40 frames of 17 analog
channels plus a 40-word DIO trailer, with a 32-byte header carrying the
shared-clock tick.

| Version | Analog channels | Frames | Payload | Datagram |
|---|---:|---:|---:|---:|
| 6 (current) | 17 + 16 DIO bits/frame | 40 | 1440 B (1360 analog + 80 DIO) | 1472 B |
| 5 (legacy) | 17 | 40 | 1360 B | 1392 B |
| 4 (legacy) | 17 | 40 | 1360 B | 1388 B |
| 3 (legacy) | 11 | 64 | 1408 B | 1436 B |
| 2 (legacy) | 8 | 64 | 1024 B | 1052 B |
| 1 (legacy) | 5 | 64 | 640 B | 668 B |

All fit below the Ethernet MTU, so there is no IP fragmentation. The v6
datagram is 1472 bytes, the maximum single UDP payload under a 1500-byte IPv4
MTU (20-byte IPv4 header + 8-byte UDP header); there is no margin for IP options
or encapsulation overhead on a reduced-MTU path. The host takes the frame count
from the header, so a version implies its layout but not its block size. The
host library and shipped tools require the datagram length to equal
`header_len + payload_bytes` exactly: truncated and oversized/trailing-byte
datagrams are rejected.

### Header (v5/v6: 32 bytes; v1-v4: 28 bytes)

| Offset | Size | Type | Field | Value |
|---:|---:|---|---|---|
| 0 | 4 | char[4] | magic | `DAQ1` |
| 4 | 1 | u8 | version | 6 (current), 5/4/3/2/1 (legacy) |
| 5 | 1 | u8 | header_len | 32 (v5/v6) or 28 (v1-v4) |
| 6 | 2 | u16 | flags | bit 0 = stream active, bit 1 = tick valid, bits 2-3 = clock role |
| 8 | 4 | u32 | sequence | increments per transmitted packet |
| 12 | 4 | u32 | timestamp_ms | board tick when the block was published |
| 16 | 4 | u32 | sample_rate_hz | per-channel rate: 10000 default, or the selected `RATE` preset |
| 20 | 2 | u16 | channels | analog channel count: 17 (v4/v5/v6), 11 (v3), 8 (v2), 5 (v1) |
| 22 | 2 | u16 | frames | 40 (v4/v5/v6) or 64 (v1-v3) |
| 24 | 2 | u16 | payload_bytes | v6: `frames × (channels + 1) × 2`; v1-v5: `frames × channels × 2` |
| 26 | 2 | u16 | crc16 | CRC-16/CCITT-FALSE over the payload |
| 28 | 4 | u32 | sync_tick | v5/v6: trigger count of the block's last frame |
| 28/32 | n | u16[] | payload | frame-major analog samples (+ v6 DIO trailer) |

The host reads `version`, `header_len` and `channels` from every header and must
not assume a fixed channel count or a 28-byte header. Role bits:
`0` standalone, `1` master, `2` slave. The shipped host and tools accept
versions 1 to 6; a parser written only for v5 must be updated for the v6 DIO
trailer.

### Shared tick semantics

Every board counts accepted triggers in a free-running 32-bit counter. A block's
`sync_tick` is the count at its **last** frame, so its first frame is
`sync_tick - frames + 1`. Consecutive blocks therefore differ by exactly
`frames`. The counter is not reset by `SYNC`, so the host computes
`offset = master_tick - slave_tick` once after arming and can map any slave row
onto the master's axis with `tick + offset` (modulo 2^32, which wraps after about
119 hours at 10 kHz).

The host also watches `sync_tick` continuity as a separate acquisition-timeline
check. A confident forward gap is an acquisition timeline discontinuity, not
automatically UDP packet loss; the `lost` counter remains strictly the header
sequence-gap count. Board timestamp/sequence/role evidence is used to
distinguish explicit restarts from confident forward gaps and from unknown
discontinuities, with 32-bit wraparound handled separately. A jump that cannot
be classified confidently is reported as unknown rather than silently resetting
counters. The board `sequence` advances only for successfully transmitted
packets, so a local ring drop or TX skip can appear as a `sync_tick` gap without
a sequence gap.

### Payload order

**Version 4, 5 and 6** (17 analog channels per frame):

```text
A0, A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12, A13, A14, VREFINT, temperature
```

**Version 6 digital trailer** (80 bytes after the 1360-byte analog payload):

```text
DIO word for frame 0, DIO word for frame 1, ..., DIO word for frame 39  (40 × uint16 LE)
```

Each DIO word has bit N = DIO<N> = PE<N>, sampled at the same trigger instant
as analog frame 0..39. It reflects the physical pin level, including output
pins read back from the pad. The CRC covers all 1440 payload bytes (analog +
DIO trailer).

**Version 3** (11 channels per frame):

```text
A0, A1, A2, A3, A4, A5, A6, A7, A8, VREFINT, temperature
```

**Version 2** (8 channels per frame):

```text
A0, A1, A2, A3, A4, A5, VREFINT, temperature
```

**Version 1** (5 channels per frame):

```text
A0, A1, A2, VREFINT, temperature
```

The payload is frame-major: frame 0 all channels, frame 1 all channels, and so
on. Each sample is a right-aligned unsigned 12-bit value stored as `uint16`.

### Channel sources (version 3 to 6)

| Channel | Pin | Converter |
|---|---|---|
| A0 | PA3 | ADC1_IN3 |
| A1 | PC0 | ADC1_IN10 |
| A2 | PC3 | ADC1_IN13 |
| A3 | PF3 | ADC3_IN9 |
| A4 | PF5 | ADC3_IN15 |
| A5 | PF10 | ADC3_IN8 |
| A6 | PA5 | ADC1_IN5 |
| A7 | PA6 | ADC1_IN6 |
| A8 | PB1 | ADC1_IN9 |
| A9 | PC2 | ADC3_IN12 |
| A10 | PF4 | ADC3_IN14 |
| A11 | PF6 | ADC3_IN4 |
| A12 | PF7 | ADC3_IN5 |
| A13 | PF8 | ADC3_IN6 |
| A14 | PF9 | ADC3_IN7 |
| VREFINT | internal | ADC1_IN17 |
| temperature | internal | ADC1_IN18 |

ADC1 and ADC3 sample on the same 10 kHz trigger. The firmware pairs the two
converters' DMA halves, merges them into one frame-major block, and only then
publishes it. If a half is still waiting when the same half is signalled again,
the board reports `ADC sync` as a fault and stops sending rather than sending
mismatched data.

### CRC

CRC-16/CCITT-FALSE: polynomial `0x1021`, initial value `0xFFFF`, no reflection,
no final XOR. It covers the payload only (`payload_bytes` bytes).

### Rates

- Trigger: 10 kHz default, selectable at run time via `RATE` (10000, 5000, 2000, 1000 Hz)
- Frames: 40 per block, so the block rate is `rate / 40`
- Analog channels: 17 (v4/v5/v6) → 170,000 samples/s aggregate at 10 kHz, 10 kSPS per channel
- Digital: 16 DIO bits sampled per frame in v6 (one 16-bit word per frame)
- Datagrams: 250 per second at 10 kHz (125 at 5 kHz, 50 at 2 kHz, 25 at 1 kHz)
- Payload bandwidth (v6): 1440 × 250 = 360 KB/s at 10 kHz

## Host validation

```bat
python tools\udp_receiver.py --seconds 10
python tools\udp_receiver.py --seconds 10 --csv capture.csv
python tools\udp_receiver.py --board 192.168.1.51 --data-port 5002 --seconds 10
```

The receiver accepts versions 1 to 6, reads the channel count and header length
from the header, validates the v6 DIO trailer, labels the output by layout, and
writes one CSV column per analog channel (plus a `DIO` column for v6). It sends
`HELLO` first and uses the reported channel names when the board answers;
`--no-hello` exercises the built-in fallback table.

Expected result for version 6:

```text
device       : HELLO stm32-daq fw=1.0.0 proto=6 ch=17 frames=40 rate=10000 dio=16 ...
protocol     : v6, 17 channels (A0..A14, VREF, TEMP)
metadata     : HELLO descriptors
packets      : ~2500 in 10 s
frames       : ~100000
invalid      : 0
lost (seq)   : 0-1
max ts gap   : 4 ms
last tick    : <rising trigger count>
last DIO     : <four hex digits>
packet rate  : ~250 pps
frame rate   : ~10.00 kFrames/s
sample rate  : ~170 kSPS aggregate (~10.00 kSPS/ch)
VREF raw     : min 1492  avg 1495  max 1499
```

A single initial sequence gap is normal: the first datagram may be lost while
ARP resolves the host MAC. Later gaps indicate real packet loss.

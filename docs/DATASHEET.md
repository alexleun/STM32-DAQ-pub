# STM32-DAQ — Technical Datasheet

| | |
|---|---|
| Product | STM32-DAQ (NUCLEO-F746ZG bench DAQ) |
| Document revision | 1.1 — 2026-12-02 |
| Firmware | fw 1.0.0, protocol v4, 15 external channels |
| Status | Bench prototype; software-verified and bench-verified |

---

## 1. Overview

The STM32-DAQ is a small Ethernet-attached analog acquisition unit built on the
ST NUCLEO-F746ZG board. It samples **15 external single-ended analog inputs plus
two internal references at 10 kSPS each** on a fixed 10 kHz timebase, and streams
the samples to a host as self-describing UDP datagrams.

There is no vendor driver and no host-side installation: the board is a UDP
endpoint, and any program that can open a socket can acquire data. A Python
receiver, a channel-map checker and a timing-skew measurement tool ship with the
firmware.

Typical use is a lab bench where a handful of slow analog signals must be
observed or logged for minutes to hours, with the data arriving as a plain
binary stream rather than through a proprietary API.

### Block diagram

```text
  A0..A14 (15 single-ended)          internal
        |                             |
   +----+----+                  +-----+------+
   |  ADC1   | 8 ranks          |   ADC3     | 9 ranks
   | 8 MHz-ish scan 31.8 us      | 6.8 us     |
   +----+----+                  +-----+------+
        | DMA2 Stream 0               | DMA2 Stream 1
        +-------------+---------------+
                      |
              pair + merge (ISR)
                      |
              32-block SPSC ring (128 ms)
                      |
             UDP datagram, 32 B + 1440 B (v6)
                      |
               100BASE-TX / IPv4
```

---

## 2. Key specifications

### 2.1 Acquisition

| Parameter | Value | Basis |
|---|---|---|
| External channels | 15 single-ended | ADC1 6 + ADC3 9 |
| Internal channels | VREFINT, temperature sensor | ADC1 |
| Channels per frame | 17 | |
| Resolution | 12 bit | ADC configuration |
| Sample rate per channel | 10.000 kSPS | 10 kHz hardware trigger |
| Aggregate rate | 170 kSPS | 17 × 10 kSPS |
| Channel-to-channel skew | 2.1 µs between ADC1 and ADC3 | measured, 95 % CI ±0.06 µs |
| Internal-channel sample time | 13.3 µs (480 cycles) | datasheet minimum ≈10 µs |
| External-channel sample time | 0.42 µs (15 cycles) | |
| ADC1 scan duration | 31.8 µs of the 100 µs period | computed from the configured sample times |
| ADC3 scan duration | 6.8 µs of the 100 µs period | |
| Trigger source | internal TIM2, 10 kHz default | selectable 10000/5000/2000/1000 Hz |
| External trigger | none | internal timer only |
| Block size | 40 frames (4 ms at 10 kHz) | |
| Block rate | 250 per second at 10 kHz | rate / 40 |

### 2.2 Analog input characteristics

| Parameter | Value | Basis |
|---|---|---|
| Input range | 0 V to VDDA (≈3.32 V) | unipolar, single-ended |
| Full-scale code | 4095 at VDDA | |
| LSB | ≈0.81 mV at 3.32 V | |
| Input impedance | high-Z (ADC sampling capacitor) | no external buffer |
| Input protection | none beyond the MCU pin | do not exceed VDDA or go below VSSA |
| Isolation | none | shared ground with host |
| Programmable gain | none | |
| Anti-alias filter | none on-board | |
| Common-mode rejection | not characterised | single-ended |
| Noise, fixed input | ≈0.8-1.2 counts std (≈0.7-1.0 mV) | measured at GND/3V3 on DAQ-02 |
| Grounded-input offset | 1.3-2.7 counts | measured |
| INL / DNL / ENOB | not characterised | |
| Temperature drift | not characterised | |
| Calibration | none | VREFINT is exposed but not applied |

**Caution (PF7/PF8/PF9 = A12/A13/A14):** these pins read stable mid-levels when
unconnected (≈0.32/0.50/0.64 V) rather than floating like the others. They track
their own pins correctly, but something appears to load them. Verify with a
GND/3V3 jumper before trusting absolute readings.

### 2.3 Timing and synchronisation

| Parameter | Value |
|---|---|
| Timebase | TIM2, 72 MHz / 7200, validated at start-up |
| Timestamp | board `HAL_GetTick()` in ms, per block |
| Initial sequence gap | one datagram may be lost while ARP resolves (expected) |
| Host-to-board clock sync | none |
| Board-to-board clock sync | none (independent 8 MHz HSE-derived clocks) |
| Trigger distribution between boards | none |

---

## 3. Channel map

| Channel | MCU pin | ADC input | Note |
|---|---|---|---|
| A0 | PA3 | ADC1_IN3 | |
| A1 | PC0 | ADC1_IN10 | adjacent to RMII_MDC; see coupling note |
| A2 | PC3 | ADC1_IN13 | |
| A3 | PF3 | ADC3_IN9 | |
| A4 | PF5 | ADC3_IN15 | |
| A5 | PF10 | ADC3_IN8 | |
| A6 | PA5 | ADC1_IN5 | |
| A7 | PA6 | ADC1_IN6 | |
| A8 | PB1 | ADC1_IN9 | |
| A9 | PC2 | ADC3_IN12 | adjacent to RMII_MDC |
| A10 | PF4 | ADC3_IN14 | |
| A11 | PF6 | ADC3_IN4 | |
| A12 | PF7 | ADC3_IN5 | see load caution |
| A13 | PF8 | ADC3_IN6 | see load caution |
| A14 | PF9 | ADC3_IN7 | see load caution |
| VREFINT | internal | ADC1_IN17 | ≈1492 raw, ≈1.21 V |
| Temperature | internal | ADC1_IN18 | ≈941 raw |

A0-A5 are on the Arduino analog header; A6-A14 are on the Morpho headers.
**Arduino digital D11 is PA7 = RMII_CRS_DV** and must stay free.

---

## 4. Network interface and protocol

### 4.1 Link

| Parameter | Value |
|---|---|
| PHY | LAN8742A, RMII, address 0 |
| Speed / duplex | 100 Mbit full duplex (reported in the status line as `phy=100F`) |
| IPv4 | `192.168.1.50` default, per board at build time |
| MAC | UID-derived `02:xx:xx:xx:xx:xx`, unique per MCU |
| Streaming bandwidth | ≈347 kB/s (≈2.8 Mbit/s) at 250 packets/s |

### 4.2 Control plane (UDP 5000)

ASCII, case-insensitive, terminated by `\r\n`, `\n` or nothing.

| Command | Reply |
|---|---|
| `START` | `OK START <ip>:5001`, or `ERR LINK DOWN` |
| `STOP` | `OK STOP` |
| `STATUS` | `STATUS link=… stream=… tx=… skip=… channels=17 rate=10000` |
| `HELLO` / `INFO` | identity line (`proto=6 ... dio=16`), one `CH <i> <name> <unit> <uV/count>` line per analog channel, `CHEND` |
| `RATE <hz>` | `OK RATE <hz>`, or `ERR RATE BUSY` while streaming |
| other | `ERR UNKNOWN` |

Discovery is a single datagram; the host builds its channel table from the
`HELLO` reply instead of a hard-coded layout. `RATE` accepts 10000, 5000, 2000
and 1000 Hz, and is refused while a stream is active so one capture cannot
contain two rates.

No authentication, no acknowledgement or retry, no per-channel configuration.

### 4.3 Data plane (UDP 5001)

One datagram per block. Version 6 is current; 1-5 remain decodable.

| Version | Analog channels | Frames | Payload | Datagram |
|---|---:|---:|---:|---:|
| 6 | 17 + 16 DIO bits/frame | 40 | 1440 B (1360 analog + 80 DIO) | 1472 B |
| 5 | 17 | 40 | 1360 B | 1392 B |
| 4 | 17 | 40 | 1360 B | 1388 B |
| 3 | 11 | 64 | 1408 B | 1436 B |
| 2 | 8 | 64 | 1024 B | 1052 B |
| 1 | 5 | 64 | 640 B | 668 B |

Header (28 bytes for v1-v4; 32 bytes for v5/v6 with `sync_tick` at offset 28):

| Offset | Size | Field |
|---:|---:|---|
| 0 | 4 | magic `DAQ1` |
| 4 | 1 | version (6 current; 1-5 legacy) |
| 5 | 1 | header length (32 for v5/v6; 28 for v1-v4) |
| 6 | 2 | flags (bit 0 = streaming, bit 1 = tick valid, bits 2-3 = clock role) |
| 8 | 4 | sequence |
| 12 | 4 | board timestamp, ms |
| 16 | 4 | sample rate, Hz |
| 20 | 2 | channels (analog) |
| 22 | 2 | frames |
| 24 | 2 | payload bytes |
| 26 | 2 | CRC-16/CCITT-FALSE over the payload |
| 28 | 4 | `sync_tick` (v5/v6) |

Payload is frame-major, little-endian u16 per sample, 12-bit right-aligned:
`A0..A14, VREFINT, temperature`; v6 appends 40 little-endian DIO words, one
per frame, bit N = DIO<N>/PE<N>, and CRC covers all 1440 payload bytes. The
host reads version, channels and frames from the header; the frame count is not
implied by the version.

Loss model: UDP, no retransmission. The sequence number lets the host count
gaps, and skipped transmissions do not consume a sequence number (a TX skip is
visible only as a timestamp gap).

---

## 5. Buffering, diagnostics and test hooks

| Parameter | Value |
|---|---|
| On-board buffer | 32 blocks = 128 ms |
| Buffer policy | drop-newest; a full ring discards the incoming block |
| Counters | produced, consumed, dropped, DMA errors, TX packets, TX skipped |
| Status line | every 2 s on USART3 (115200 8N1), includes PHY link state |
| LEDs | LD1 heartbeat, LD2 acquisition, LD3 link/stream |
| Button | B1 toggles compact/dashboard; long press prints help |

Serial console commands:

```text
help                      command list
status                    detailed snapshot, including the last block
stream start [ip] [port]  start UDP streaming
stream stop               stop streaming
ui compact|dashboard      display mode
reset                     reset visible counters
debug fault               inject an acquisition fault (reset to recover)
debug stall <ms>          pause the drain loop (ring overflow test)
debug txskip <ms>         simulate TX backpressure
debug linkdown|linkup     simulate link state
debug sig on|off          DAC bench signal on PA4
```

### Bench signal source

PA4 emits a hardware triangle from DAC1, stepped by TIM6 at 1 MHz: 1 count per
microsecond, 122 Hz full cycle. It exists so channel mapping and inter-converter
skew can be measured without external equipment. Off by default.

---

## 6. Electrical and physical

| Parameter | Value |
|---|---|
| MCU | STM32F746ZGT6, Cortex-M7, LQFP144 |
| System clock | 72 MHz (8 MHz HSE bypass) |
| ADC clock | 36 MHz (PCLK2 / 2, the part maximum) |
| Supply | 3.3 V via the NUCLEO board; USB or external VIN |
| Current draw | not characterised |
| Operating temperature | not characterised |
| Firmware footprint | 85,592 B RAM (26 % of 320 KB), 59,676 B flash (5.7 % of 1 MB) |

---

## 7. Host tooling

| Tool | Purpose |
|---|---|
| `tools/udp_receiver.py` | start/stop, validate packets, rate and gaps, CSV output |
| `tools/adc_check.py` | per-channel min/avg/max/std and a ratiometric voltage estimate |

Both query `HELLO` first and use the reported channel names (`--no-hello` forces
the built-in fallback layout).
| `tools/adc_skew.py` | inter-converter sample-instant skew (ramp or edge method) |
| `tools/stream_lifecycle.py` | START/STOP/destination-replacement behaviour |

The receiver accepts versions 1-4 and derives the layout and frame count from
the header.

---

## 8. Limitations (as of revision 1.0)

1. **Fixed channel set and analog range.** The channel set, 12-bit resolution
   and the unipolar 0-VDDA range are compile-time/CubeMX constants. There is no
   runtime channel enable or gain. The trigger rate is selectable at run time
   from four presets (10/5/2/1 kHz), not continuously.
2. **No external trigger.** Acquisition starts on an internal timer only; there
   is no trigger input, gating, pre-trigger or retriggerable mode.
3. **No cross-board synchronisation.** Each board runs on its own HSE; there is
   no shared clock, PTP timestamp or trigger distribution.
4. **No calibration.** VREFINT and the temperature sensor are measured but not
   applied; readings are raw counts with a ratiometric conversion done on the host.
5. **Channel metadata is on the control plane, not in every packet.** `HELLO`
   describes the channel set, units and scale, and the data header carries the
   channel count, frame count and rate. A capture is only self-describing if the
   `HELLO` reply is stored beside it; the packet itself does not repeat names.
6. **No reliability layer.** Control commands are fire-and-forget; data is
   best-effort UDP.
7. **Limited buffering.** 128 ms on board; a host stall longer than that loses
   samples (`dropped` counter).
8. **Analog front end.** Single-ended, unipolar, no isolation, no protection, no
   anti-alias filter, no programmable gain.
9. **Uncharacterised.** INL/DNL, ENOB, drift, crosstalk, CMRR and input
   impedance are not measured.

---

## 9. Revision history

| Rev | Date | Change |
|---|---|---|
| 1.1 | 2026-12-02 | Device discovery (`HELLO`/`INFO`) with per-channel descriptors; runtime `RATE` presets |
| 1.0 | 2026-12-02 | 15 external channels (A0-A14), protocol v4, 40-frame blocks |

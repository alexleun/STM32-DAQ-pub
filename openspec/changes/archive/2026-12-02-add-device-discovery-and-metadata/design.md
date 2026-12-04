# Design

## Context

See proposal.md for motivation. The board is a UDP endpoint: control on 5000,
data on 5001, protocol v4 with a 28-byte header that already carries the channel
count, frame count and sample rate. The host tools carry a `LAYOUTS` table keyed
by protocol version because nothing tells them the channel names.

`Acq_Init` validates the CubeMX-generated TIM2 period against the ADC clock so a
stale `.ioc` cannot silently change the rate. A runtime rate change has to keep
that guarantee.

## Goals / Non-Goals

**Goals:**
- A host can discover the channel set, units and rate without prior knowledge.
- The trigger rate can be selected at run time from safe presets.
- Existing captures and older firmware keep working.

**Non-Goals:**
- Changing the data-frame format.
- Runtime channel masking, gain, or per-channel rates.
- Authentication.

## Decisions

### D1. Metadata on the control plane, not in every packet

Embedding 17 descriptors in every datagram would add ~400 bytes to a 1388-byte
packet at 250 packets/s — about 100 kB/s for information that changes only when
the firmware does. The header already carries the rate and counts, so the host
queries `HELLO` once before streaming and validates the header against it.

Alternative considered: a descriptor block after the header, selected by
`header_len`. Rejected as bandwidth-expensive and because it would force a
protocol bump for a control-plane feature.

### D2. `HELLO` reply is line-oriented text

One datagram, one line per channel:

```text
HELLO stm32-daq fw=1.0.0 proto=4 ch=17 frames=40 rate=10000 board=192.168.1.51 up=1234s
CH 0 A0 V 811
CH 1 A1 V 811
...
CH 15 VREF V 811
CH 16 TEMP raw 0
CHEND
```

`uV/count` is the nominal scale (VDDA/4095 ≈ 811 µV). The host still applies the
ratiometric correction from VREFINT when it wants absolute volts, because VDDA is
not fixed.

Text keeps the reply human-debuggable from `nc` and costs nothing in code size;
binary would save bytes we do not need. The reply is bounded: 17 channels × ~24
bytes plus a header line is well under one datagram.

### D3. Rate presets derived from the timer clock

`RATE <hz>` accepts 10000, 5000, 2000 and 1000. For a requested rate the period is
`tim2_clock / hz - 1`, checked against the same "scan must fit" budget as
`Acq_Init` (the ADC1 scan is 31.8 µs; the slowest period is 1000 µs, so every
preset is safe, and the check makes that explicit rather than assumed).

The rate is refused while streaming: the packet header carries the rate, so a
change mid-capture would make a single file contain two rates, which is worse
than an error.

`Acq_GetRate()` becomes the single source for the header field and the status
line, replacing the compile-time `ACQ_TRIGGER_HZ` in those places.

TIM2 is a 32-bit counter, so lowering the reload value while the counter is
already above it would make the timer count through 2^32 before the next update
(about a minute with no triggers). `Acq_SetRate()` therefore writes the new
autoreload and then resets the counter to zero; the cost is at most one trigger
interval. This was found on hardware during verification, not by inspection.

### D4. Host tools prefer reported metadata

`udp_receiver.py` and `adc_check.py` send `HELLO`, parse the `CH` lines, and use
those names. If the device does not answer (older firmware, packet loss), they
fall back to the existing `LAYOUTS` table. The fallback keeps the tools working
against every board in the field.

## Risks / Trade-offs

- [Runtime TIM2 change bypasses CubeMX] → validated with the same clock budget
  function used at start-up; rejected while streaming.
- [Reply too large for one datagram] → 17 short lines fit; the reply builder caps
  the length and truncates rather than emitting a partial line.
- [Host trusts stale metadata] → the tool compares the descriptor count with the
  header channel count for every packet and reports a mismatch.
- [Extra round trip at start-up] → one datagram, before `START`; negligible.

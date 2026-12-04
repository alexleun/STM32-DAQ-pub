# Design

## Context

See proposal.md for motivation. The current path is an 11-channel scan split
across ADC1 (8 ranks, 31.8 µs) and ADC3 (3 ranks, 2.3 µs) at a 36 MHz ADC clock,
published as 64-frame blocks. `docs/ADC_CONFIG.md` holds the settings table;
`AGENTS.md` records the hard-won constraints (scan must fit 100 µs, merge must
stay unrolled, packet must fit 1472 bytes).

The remaining free analog pins are PC2, PF4 and PF6-PF9. All six reach ADC3,
which keeps the converter count at two and avoids a third DMA stream.

## Goals / Non-Goals

**Goals:**
- Fifteen external channels at 10 kSPS each, in a stable, documented order.
- Keep one datagram per block and no IP fragmentation.
- Keep the merge fast enough not to delay the DMA.

**Non-Goals:**
- A dynamic channel mask (all channels stay enabled).
- ADC2, per-channel rates, calibration.
- Sub-4 ms block latency; 40 frames is the constraint, not a target.

## Decisions

### D1. All six new pins on ADC3

PC2, PF4, PF6, PF7, PF8 and PF9 are ADC3-capable, so ADC3 grows from 3 to 9
ranks and ADC1 stays at 8. ADC1 remains the long pole at 31.8 µs; ADC3 becomes
6.8 µs. Both are far inside the 100 µs period, and no third `SWSTART`/DMA stream
is needed.

Alternative considered: moving some of A6-A8 from ADC1 to ADC3 to balance the
scan. Rejected — ADC1 is already well within budget, and rewriting existing
ranks risks a regression for no measurable gain.

### D2. Block size 64 → 40 frames

With 17 channels the datagram limit `frames × channels ≤ 722` gives 42 frames
maximum. 40 is chosen for a round trigger division (10,000 / 40 = 250 packets/s)
and a 1388-byte datagram with 84 bytes of MTU headroom.

Consequences: block latency drops from 6.4 ms to 4 ms, and the 16-block ring
covers 64 ms of jitter instead of 102 ms. The ring absorbs the largest observed
stall (the 1 s `debug stall` test) only because that test deliberately overflows
it; normal UI and network jitter is far below 64 ms.

Alternative considered: keep 64 frames and split a block across two datagrams.
Rejected — it breaks the "one block per datagram" contract the host relies on
for sequence accounting.

### D3. Protocol version 4, frame count from the header

The host already reads `frames` from the header, but its layout table is keyed by
version because the channel names are fixed per version. Version 4 adds the
17-name entry. Versions 1-3 keep their entries and their implied 64-frame
blocks; nothing else in the header changes.

### D4. Channel order and map

Packet order is A0-A14, VREFINT, temperature. ADC3 ranks are IN9, IN15, IN8,
IN12, IN14, IN4, IN5, IN6, IN7 so that A9-A14 land in ascending order after
A3-A5. The `ACQ_CHANNEL_MAP` X-macro gains six entries; the merge stays unrolled
with 17 direct loads per frame.

### D5. Timing budget

```text
ADC1: 6 external x (15 + 12) =  162
      2 internal x (480 + 12) =  984
      total                    = 1146 clocks = 31.8 us
ADC3: 9 external x 27         =  243 clocks =  6.8 us
```

The merge callback now does 17 loads per frame instead of 11 (40 frames instead
of 64, so ~680 loads per block against ~704 today — slightly less work per
block, but the block arrives every 4 ms instead of 6.4 ms). Net interrupt load is
roughly unchanged, but it must be re-measured.

## Risks / Trade-offs

- [Trigger loss] The failure mode is silent (a dropped `SWSTART`, then
  `FAULT: ADC sync`). → The 10-minute soak and 60 s regression are required.
- [PC2 coupling] PC2 neighbours RMII_MDC (PC1); the electrical check found a
  periodic spike on that neighbour on one board. → A9 is documented as the least
  clean channel; measure it with a grounded input and record the result.
- [Shorter ring window] 64 ms instead of 102 ms. → Verify the `debug stall`
  test still behaves and that a normal capture has no drops.
- [Host churn] A fourth layout entry. → Cheap; versions 1-3 stay decodable.

## Migration Plan

Firmware and `.ioc` change together; the host tools gain a layout entry. Rollback
is a revert — version 3 output returns and the existing hosts keep working.

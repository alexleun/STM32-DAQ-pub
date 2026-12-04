# Design

## Context

See proposal.md for motivation. The acquisition path is a TIM2 update ISR that
writes `ADC_CR2_SWSTART` to ADC3 and then ADC1; each converter fills a circular
DMA buffer (DMA2 Stream 0 for ADC1, Stream 1 for ADC3) and the ADC1 half/full
callbacks pair their halves with the matching ADC3 half into one block.

Constraints established while implementing this change, all recorded in
`docs/ADC_CONFIG.md` and `AGENTS.md`:

- the ADC1 scan must finish well inside one 100 µs trigger period, otherwise the
  next `SWSTART` is ignored and the converters desynchronise (`FAULT: ADC sync`);
- a UDP datagram must stay under 1472 bytes, so `frames × channels ≤ 722`;
- work done inside the DMA callback is as timing-critical as the scan itself.

## Goals / Non-Goals

**Goals:**
- Nine external analog channels at 10 kSPS each, in a stable, documented order.
- Keep the 64-frame block and the single-datagram packet.
- Make the packet order independent of ADC rank order.
- Provide a board-generated signal so timing can be measured without a generator.

**Non-Goals:**
- The six remaining pins (PC2, PF4, PF6-PF9), which need a smaller block.
- ADC2, dynamic channel enable/disable, per-channel rates, calibration.

## Decisions

### D1. Pin choice and converter split

A3-A5 are ADC3-only on this board (PF3, PF5, PF10). A6-A8 use PA5, PA6 and PB1,
all of which reach ADC1 — so no third DMA stream or third `SWSTART` is needed.
PC2 was deliberately skipped because it sits next to RMII_MDC (PC1) and the
electrical check found periodic coupling on that neighbour.

### D2. Rank order plus a compile-time channel map

ADC1 ranks are IN3, IN10, IN13, IN5, IN6, IN9, VREFINT, TEMPSENSOR; ADC3 ranks
are IN9, IN15, IN8. That order does not match the packet order, which must be
A0-A8 ascending.

The merge is an **X-macro** (`ACQ_CHANNEL_MAP`) that expands to eleven direct
loads per frame. A first attempt used a runtime table with indirect indexing;
that slowed the callback enough to delay the next DMA event and lose ~11 % of
the triggers (8,896 Hz instead of 10,000). The macro keeps one source of truth
and the unrolled code.

### D3. Protocol version 3 rather than deriving the layout

The host maps `version` to a fixed channel-name list, so a new channel count is
an explicit new entry. Versions 1 and 2 keep their tables and still decode. The
header stays 28 bytes, so the parser is shared.

### D4. ADC clock raised to 36 MHz

At PCLK2/4 (18 MHz) the ADC1 scan was 59 µs, and with ADC3 converting on the
same trigger the ADC1 `SWSTART` was sometimes ignored (~1.5 % of sequences), which
desynchronised the converters. Running at PCLK2/2 halves every conversion time:

```text
ADC1: 6 external x (15 + 12) =  162
      2 internal x (480 + 12) =  984
      total                    = 1146 clocks = 31.8 us
ADC3: 3 external x 27         =   81 clocks =  2.3 us
```

This keeps the internal channels at the datasheet's ~10 µs sampling minimum
(13.3 µs) rather than shortening them.

### D5. On-board bench signal

Measuring the inter-converter skew needs a waveform that changes *between* sample
instants; a static jumper or a GPIO toggled from the TIM2 ISR is grid-aligned and
cannot resolve it. DAC1 OUT1 on PA4 with TIM6 at 1 MHz gives a triangle of
1 count/µs, so the difference between two channels reading the same node is
directly the sample-instant difference in microseconds.

Two CubeMX defaults had to be overridden: TIM6 `Period = 0` produces no update
events at all, and the default `TIM_TRGO_RESET` does not pulse. The signal is off
by default behind `debug sig on`.

## Risks / Trade-offs

- [Silent trigger loss] A scan that overruns the period drops sequences instead
  of erroring. → The 10-minute soak and the 60 s regression are required tasks.
- [Callback cost] The merge runs in the DMA interrupt. → Keep it unrolled; the
  X-macro exists for that reason.
- [Pin accessibility] PA5/PA6 may be on the Arduino digital header but PB1 is
  Morpho-only, and D11 is PA7 = `RMII_CRS_DV`. → Documented; wiring uses the
  Morpho silk labels.
- [Version churn] Each channel expansion bumps the packet version. → Acceptable
  while the layout is fixed.

## Migration Plan

The implementation replaced the five-channel path in place. Rollback is a revert
of the firmware and `.ioc`; version 3 packets are only produced by this firmware,
so a revert restores version 2 output and existing hosts keep working.

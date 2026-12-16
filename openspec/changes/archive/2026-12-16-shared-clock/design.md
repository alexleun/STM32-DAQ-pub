# Design

## Context

See `proposal.md` — Why. The acquisition path is a TIM2 update ISR that writes
`ADC_CR2_SWSTART` to ADC3 and ADC1; blocks are stamped with `HAL_GetTick()` in
milliseconds. LwIP runs bare-metal from `App_Loop()` (`NO_SYS=1`), so network
delivery has no bounded latency and cannot define a sample instant.

The `.ioc` owns every pin. PA0 is unassigned today, and PF14/PF15 (Arduino D4/D2)
are free. PA0 is TIM2_CH1, which is what makes a hardware clock output possible
without adding a timer. The board is 3.3 V CMOS and both boards share a ground
through the Ethernet cable shield/ground and the bench supply.

## Goals / Non-Goals

**Goals:**

- Two or more boards sample on the same instants, not merely at the same rate.
- Sample-level alignment without a network protocol, so LwIP load and host
  scheduling cannot move a sample.
- A failure is explicit: a slave that loses the clock stops rather than silently
  free-running.
- Backward compatibility: a v4 board can still be a standalone member of the
  fleet, and the host still decodes v4 captures.
- A reversible migration: `SYNC ROLE standalone` restores today's behaviour.

**Non-Goals:**

- Cable-free synchronisation, PTP/IEEE 1588, or sub-100 ns accuracy.
- Aligning boards that are not wired together.
- A shared wall-clock epoch; the host still anchors each capture to the PC clock.
- Hot-swapping roles during a stream, or changing the master while armed without
  re-arming.
- A second clock master or automatic master election.

## Decisions

### D1. A two-wire bus, not PTP or host timestamps

| Option | Accuracy | Wiring | Firmware effort |
|---|---|---|---|
| Wired CLK + SYNC (chosen) | ~1-5 µs, fixed | 2 wires + GND | Small, deterministic |
| PTP with MAC timestamps | ~1 µs | none | Large: PTP stack in LwIP, grandmaster |
| Host packet timestamps | 0.1-1 ms, drifting | none | Small, no phase alignment |

PTP is the right answer for a cable-free installation, but the STM32F7 PTP unit
is unused by the current LwIP port, RX timestamping has to be intercepted before
IP, and one board must be a grandmaster. That is a separate project. Host
timestamps cannot align sample instants at all. The wired bus buys exact
alignment for two jumpers, which is the right trade for a bench instrument.

### D2. The master clock comes from TIM2, not a second timer

TIM2_CH1 is configured as a 50 % PWM output on PA0. The PWM edge and the TIM2
update event are the same counter event, so the master's own ADC trigger and the
CLK edge cannot drift apart. A separate timer (TIM1/TIM3) would need explicit
synchronisation and would reintroduce a phase offset.

The master keeps today's update ISR for its own ADCs. The CLK rising edge is at
the counter reload; the master's `SWSTART` follows in the ISR. A slave's
`SWSTART` follows its EXTI entry. The residual skew is the difference between the
two interrupt latencies, expected to be 1-4 µs and constant; the bench measures
it with the signal generator.

### D3. Slaves use EXTI, not TIM2 external-clock mode

A slave could clock TIM2 from the external signal, but that adds timer input
routing, a second configuration path and the same ISR latency. EXTI on the CLK
pin is one edge interrupt that calls the existing trigger function. The EXTI
priority is 3, above TIM2 (4) and the DMA streams (5), so the trigger ISR cannot
be delayed by the merge.

### D4. Free-running tick plus a latched SYNC, not a reset counter

Resetting every board's counter on a pulse is fragile: a slave that misses the
pulse silently uses the wrong origin. Instead:

- every board counts accepted triggers in a free-running 32-bit counter;
- `SYNC ARM` makes the master pulse PF14 and latch its count;
- the SYNC edge makes each slave latch its own count;
- the host computes `offset = master_tick - slave_tick` (modulo 2^32) once.

No counter is reset, so a missed pulse only fails that arm; a later arm fixes it.
A board restart changes its origin, which the next arm accounts for.

The pulse **rises on the armed trigger**, so every board latches the same sample,
and stays high for a fixed **5 ms**, released from the main loop rather than at
the next trigger. The fixed width keeps the pulse independent of the trigger
rate.

### D5. Packet version 5 with a 32-byte header

Version 4 is 28 bytes. Version 5 appends one little-endian `u32 sync_tick` after
the CRC field, for a 32-byte header:

| Offset | Size | Field |
|---:|---:|---|
| 0 | 28 | v4 header unchanged |
| 28 | 4 | `sync_tick` — trigger count of the block's last frame |

The existing `flags` field carries bit 1 = tick valid, bits 2-3 = role
(`0` standalone, `1` master, `2` slave). `header_len` stays the discriminator,
so the host and tools keep working with v4 and legacy packets. A 1392-byte
datagram is still below the 1500-byte MTU.

Rejected: 36 bytes with a separate flags word (no need), and reusing
`timestamp_ms` (loses the uptime reference used by `meta.json`).

### D6. Role changes stop and restart acquisition

The trigger source is configured in `Acq_Init()`. Switching PA0 between EXTI and
TIM2 AF while conversions are in flight risks a stuck sequence or a mismatched
half. `SYNC ROLE` therefore stops the DMA and timer, reconfigures the pin and
trigger source, resets the counters and restarts acquisition. It is accepted only
while not streaming, and the reply states that counters were reset.

### D7. The master owns the rate

`RATE` is meaningful on a standalone or master board: it changes TIM2 and the
CLK duty/period. On a slave it is refused with an error naming the master,
because the slave's trigger comes from the wire. The host sends `SYNC RATE <hz>`
to slaves so their status and packet headers carry the right nominal rate; the
slave also measures the edge interval and reports it for diagnosis.

### D8. Loss of clock is a hard fault

A slave polls its last-edge time in `App_Loop()`; more than 10 ms without an edge
sets the existing fault state with reason `SYNC CLOCK`. Graceful resumption would
need a re-arm to know the new tick origin, and a silent resumption is worse than
a visible stop. Recovery is a reset, matching the ADC-sync fault policy. The
master is unaffected.

### D9. Host arming and capture metadata

The host arms before starting a recording. `Arm sync` sends `SYNC ARM` to the
master, waits for the acknowledgement, then reads `SYNC STATUS` from every board
and requires a fresh latch. The offsets are stored per session; the recorder
writes a `clock` object into `meta.json` and, for v5 streams, a `tick` column
after `frame` in `data.csv`. A capture whose board is `standalone` records no
offset and remains valid alone.

The host displays the offset as a signed value; internally it is modulo-2^32
arithmetic, so a counter wrap after about 119 hours does not break alignment.

### D10. Pin assignment

| Signal | Pin | Header | Idle state |
|---|---|---|---|
| CLK | PA0 | Morpho (verify silkscreen) | input, pull-down |
| SYNC | PF14 | Arduino D4 (CN8) | input, pull-down |
| GND | adjacent GND | CN8 | — |

CubeMX owns the pins and the NVIC, and it only offers one signal per pin. The
`.ioc` therefore keeps PA0 as `GPXTI0` (rising, pull-down) and PF14 as `GPXTI14`
(rising, pull-down), with the EXTI0 and EXTI15_10 interrupts at priority 3. A
master reconfigures PA0 to AF1 push-pull and configures TIM2 channel 1 as PWM at
run time; the TIM2 base itself stays CubeMX-owned. Slaves and standalone boards
leave PA0 as the EXTI input, so a standalone board never drives the bus. PA0 is
also the wakeup-button alternative, so the user button stays on PC13.

Runtime channel configuration is a deliberate exception to "CubeMX owns the
peripherals": putting PA0 in TIM2 alternate function would remove the EXTI
configuration that every slave needs, and NVIC setup stays in CubeMX either way.

PA0 is currently also the wakeup-button alternative in `ui.c`, which configures
it as an input on every boot. That use is removed in this change: B1 stays on
PC13, and PA0 belongs to the clock bus on every board. The UI's PA0 polling and
pull-down are deleted so a clock edge cannot look like a button press.

## Risks / Trade-offs

- **[GPIO edge jitter between master and slave]** → The CLK edge is the timer
  hardware; only the two ISR latencies differ. Measure it with the signal
  generator on both boards and record the residual in the docs. If it exceeds the
  5 µs target, add a per-board calibration constant to the host (no firmware
  change needed).
- **[A slave starts counting later than the master]** → The free-running counter
  and the arm offset absorb any start order; no counter reset is used.
- **[32-bit tick wraps after ~119 h at 10 kHz]** → Alignment uses modulo
  arithmetic; document the wrap and keep sessions shorter than the wrap.
- **[Wire noise or a missing ground]** → Pull-downs keep an unconnected input
  quiet, and the slave faults after 10 ms instead of triggering randomly. Use
  short wires and a common ground.
- **[Role change resets counters]** → The host performs it before streaming and
  reports the reset. A mid-session role change invalidates the current arm, so
  the host clears the offsets and requires a re-arm.
- **[Firmware and host must be updated together for v5]** → The host accepts v4;
  a mixed fleet is allowed, but only v5 boards carry a tick. Old firmware can
  only be standalone.
- **[CubeMX may not preserve runtime pin reconfiguration]** → The `.ioc` stays
  the source of truth for the default EXTI mode; the master's AF switch is
  application code and is re-applied after every reset.
- **[PA0 header position]** → Confirm the Morpho pin on the board silkscreen
  before wiring; the design does not depend on the exact CN number, only that
  PA0 is accessible.
- **[Clock loss false positive from a tick-comparison race]** → Found on the
  bench: the slave faulted seconds after a role change while its EXTI still ran
  at 10 kHz. `ClockSync_Loop` read `now = HAL_GetTick()` and then compared
  `now - s_last_edge_ms`; if the edge ISR recorded a newer `s_last_edge_ms`
  between the two, the unsigned difference wrapped and looked like a >10 ms
  gap. Fixed by reading `s_last_edge_ms` before the tick snapshot so the
  difference cannot underflow. Keep that ordering if this comparison is touched
  again.

## Migration Plan

1. Flash the new firmware on one board; leave it `standalone` and verify the
   existing single-board capture is unchanged (v5 header, ticks present).
2. Flash the second board; wire CLK/SYNC/GND.
3. Set roles, arm, stream both, and compare block counts and ticks.
4. Update the host before the fleet: the host decodes both v4 and v5.
5. Rollback: `SYNC ROLE standalone` on every board; no wiring change is needed.
   The host keeps working with v4 firmware, without alignment.

## Open Questions

- The exact Morpho connector position of PA0 (silkscreen check at build time).
- Whether the measured residual skew is stable enough to bake a per-board
  calibration into the host, or whether the documented measurement is enough.

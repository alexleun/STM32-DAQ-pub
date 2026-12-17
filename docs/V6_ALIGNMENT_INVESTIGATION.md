# V6-01 investigation: trigger-to-DMA alignment

**Date:** 2026-12-17  
**Scope:** v0.2.0 acquisition path (`App/Src/acq.c` unchanged by the
`harden-audit-followups` change). This is an investigation document, not a
change to the ADC/DMA acquisition logic.

## Question

Can an ignored or late ADC conversion make the published block's analog and DIO
frames silently misaligned, or can it only fail loudly as an existing
`ADC sync` fault?

## Confirmed code behavior

- `App/Src/acq.c:218-255` (`Acq_Start`) seeds DIO frame 0 for the initial
  `HAL_ADC_Start_DMA()` conversion and starts the trigger index at 1.
- `App/Src/acq.c:379-405` (`Acq_TriggerFromISR`) samples DIO, advances the
  two-slot DIO ring (`s_dio_slot`, `s_dio_index`), calls `ClockSync_OnTrigger()`
  and then writes `ADC_CR2_SWSTART` to ADC3 and ADC1. It does not check whether
  either ADC accepted the trigger or whether the previous conversion finished.
- `App/Src/acq.c:427-481`: ADC1 and ADC3 each raise their own DMA half/full
  callbacks. A half is published when both `s_adc1_ready[half]` and
  `s_adc3_ready[half]` are set. Publication merges the ADC1/ADC3 half pair and
  copies `s_dio_buffer[half]` to the block.
- The only cross-check is a duplicate-half check: if the same ADC signals the
  same half while its ready flag is still set, acquisition fails with
  `ADC sync`. There is no trigger-count, DMA-position (`NDTR`) or ADC-flag
  check tying a published half to the 40 triggers that were supposed to
  produce it.
- The DIO slot index advances in the trigger ISR independently of whether
  ADC1/ADC3 accept or complete the conversion. The DIO slots and ADC DMA halves
  are aligned only by the assumption that every trigger yields one conversion
  on each ADC.
- `HAL_ADC_Start_DMA()` enables the ADC overrun interrupt (`ADC_IT_OVR`), but
  `Core/Src/main.c` enables only the DMA2 Stream 0/1 IRQs (`DMA2_Stream0/1`,
  priority 5) and TIM2/EXTI/NVIC entries; no ADC1_2/ADC3 IRQ handler or NVIC
  enable exists in `Core/Src/stm32f7xx_it.c`/`main.c`. `HAL_ADC_ErrorCallback`
  (`App/Src/acq.c:509-515`) increments `s_dma_errors` only; DMA errors are not
  classified and do not stop acquisition.

## Conditional failure scenarios

The following are code-reasoned outcomes. Normal bench captures (including the
60 s v0.2.0 run with 0 drops/errors and the PE0→PE8 loopback test) did not
exercise an ignored conversion, so the hardware occurrence rate is not measured
here.

### Both ADC1 and ADC3 ignore one `SWSTART`

- Both DMA halves need one more trigger to accumulate 40 conversions. The DIO
  slot boundary still advances every 40 triggers.
- ADC1 and ADC3 stay paired with each other (same conversion count), so the
  duplicate-half `ADC sync` check does not fire.
- DIO is captured from the trigger that the ADCs ignored, while the accepted
  conversions are shifted one trigger later; the published block's DIO axis
  becomes one frame offset relative to the analog axis. Subsequent blocks keep
  the shifted phase because the DIO slot and DMA half boundaries are now offset.
- Header `sync_tick` is taken at publication from the free-running trigger tick;
  the discontinuity may not appear as a 40-tick gap in the block headers, so a
  host timeline check does not by itself prove frame alignment.

### Only ADC1 or only ADC3 ignores one `SWSTART`

- The affected ADC's DMA halves lag one trigger behind the other ADC. The ready
  flags still pair matching half indices, so the merge pairs ADC1 frames with
  ADC3 frames from adjacent trigger instants.
- Data from the two ADC groups is shifted by one trigger (~100 µs at 10 kHz),
  and DIO aligns with the non-lagged group. No duplicate-half event occurs, so
  no `ADC sync` fault is raised.
- This can be invisible in a stream unless a common signal is present on both
  groups or the affected channels are compared against DIO edges.

### Late trigger or overrun

- If an ADC conversion is late relative to the next trigger or DMA/ADC overrun
  occurs, the HAL error path depends on the error source. DMA transfer errors
  invoke `HAL_ADC_ErrorCallback`, which currently only increments `s_dma_errors`;
  overrun interrupts are enabled in the ADC but have no enabled NVIC vector.
  The resulting data/availability behavior needs the AUD-03 error matrix and
  bench fault injection.

## Observable evidence available on STM32F746

- **ADC status flags:** `ADC_FLAG_STRT` (conversion started), `ADC_FLAG_EOC`
  (end of conversion), `ADC_FLAG_OVR` (overrun) are available in the HAL ADC
  header. The ADC SR flags are not currently sampled by `acq.c`.
- **DMA progress:** each circular DMA stream has `NDTR` (remaining transfer
  count) and half/full callbacks. Accepted conversions advance DMA; ignored
  triggers do not.
- **Trigger counter:** `ClockSync_Tick()` counts triggers, but by itself does
  not prove ADC acceptance. A useful future check must compare accepted DMA
  progress / ADC flags against the trigger phase at each half boundary rather
  than relying on tick alone.
- **HAL error state:** `hadc->State`/`ErrorCode` and `HAL_DMA_GetState()`/
  `HAL_DMA_GetError()` exist, but no ADC overrun IRQ is enabled to update the
  HAL state on that path today.
- **Normal-operation evidence:** v0.2.0 bench loopback captured PE0→PE8
  transitions at clean frame/tick positions; 60 s at 10 kHz had 0 invalid
  packets, 0 drops/errors and no `ADC sync`. This shows the configured 36 MHz
  ADC clock works in the sampled run; it does not prove the invariant under a
  missed trigger.

## Diagnostic experiment (not run in this release)

A full injection test requires a diagnostic build that ignores one `SWSTART`
on ADC1 only, ADC3 only, and both ADC1 and ADC3 for a single trigger while
streaming a known analog signal on both ADC groups (for example PA4 to A2/A3)
and a DIO loopback/edge. Comparing the expected frame index of the analog and
DIO transitions would confirm the scenarios above and measure whether any
existing fault fires.

This was intentionally not added to the release build because it would require
modifying ADC/DMA acquisition behavior or adding a new test hook; the current
release keeps acquisition code unchanged.

## Recommendation for a future change

1. Do not rely on trigger counting alone. Define an acceptance invariant that a
   published half contains exactly 40 recursively accepted conversions from
   each ADC and that its DIO slot matches the same trigger window.
2. Evaluate a low-overhead guard using the evidence above:
   - sample `ADC_FLAG_OVR` (and other error flags) at low cost;
   - compare DMA accepted-progress/NDTR or half-callback trigger phase against
     the expected 40-frame boundary, handling the initial `HAL_ADC_Start_DMA()`
     conversion explicitly;
   - on mismatch, stop with an explicit `ADC sync`-class fault or mark the block
     invalid rather than publishing misaligned mixed-signal data.
3. Pair that guard with the AUD-03 ADC error-class matrix and enable/handle ADC
   overrun interrupts if required.
4. Add on-target injected-missed-trigger tests and a common-signal/DIO loopback
   alignment check before changing the release acquisition path.

## Status

- **V6-01 confirmed code behavior:** DIO slot and ADC DMA half indices are
  advanced independently; a single missed conversion on either or both ADCs can
  produce silent analog/DIO misalignment without triggering the existing
  duplicate-half fault.
- **Hardware occurrence:** not measured; normal v0.2.0 bench runs were clean.
- **Release action:** investigation only; no ADC/DMA acquisition logic changes
  in v0.2.1.

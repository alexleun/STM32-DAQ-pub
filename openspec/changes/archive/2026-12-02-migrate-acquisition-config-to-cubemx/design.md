# Design

## Baseline (pre-change, 2026-11-18, DAQ-02 `.51`)

Captured before any `.ioc` or `acq.c` edit, for comparison after the migration:

```text
[    8.019] ACQ  9984Hz blk=1249 drop=0 err=0 | NET up stream=on tx=180 skip=0 | vref=1492 temp=933
[   10.019] ACQ 10016Hz blk=1562 drop=0 err=0 | NET up stream=on tx=493 skip=0 | vref=1490 temp=933
[   12.019] ACQ  9984Hz blk=1874 drop=0 err=0 | NET up stream=on tx=805 skip=0 | vref=1490 temp=935

packets      : 1561
frames       : 99904
invalid      : 0
lost (seq)   : 1
max ts gap   : 7 ms
packet rate  : 156.4 pps
frame rate   : 10.01 kFrames/s
sample rate  : 50.0 kSPS aggregate (10.01 kSPS/ch)
VREF raw     : min 1488  avg 1491.1  max 1494
```

## Context

See `proposal.md` — Why. Current state that shapes the approach:

- `App/Src/acq.c` owns every acquisition peripheral: GPIO analog mode, ADC1
  five-rank scan, DMA2 Stream 0, TIM2, NVIC lines, and the two IRQ handlers.
  It creates file-static handles and enables clocks itself.
- `DAQBoard.ioc` has no `ADC1`, `TIM2`, `DMA2`, or PA3/PC0/PC3 entries, so
  CubeMX shows neither the peripherals nor the analog pins.
- `scripts/cubemx.ps1` compensates by re-enabling `HAL_ADC_MODULE_ENABLED` /
  `HAL_TIM_MODULE_ENABLED` and copying ADC/TIM HAL sources after generation.
- Timing is currently derived at runtime: TIM2 period from
  `HAL_RCC_GetPCLK1Freq()` (×2 when APB1 ≠ ÷1) and the ADC prescaler chosen so
  the ADC clock stays ≤ 36 MHz.
- The TIM2 update ISR writing `ADC_CR2_SWSTART` is deliberate. The hardware
  TIM2→ADC TRGO route was tested and did not trigger conversions.
- `DAQBoard.ioc` uses `HWM` values that CubeMX 6.18.1 (DB 6.0.181, FW_F7
  1.17.4) normalizes on load. The installed FW package ships **no** `.ioc`
  reference for ADC/TIM/DMA, so the exact key set must be validated by
  generation rather than copied from an example.

## Goals / Non-Goals

**Goals**

- `DAQBoard.ioc` fully describes ADC1, TIM2, DMA2 and PA3/PC0/PC3, so CubeMX
  displays the acquisition path.
- `acq.c` keeps only acquisition *behavior*: buffer, ring publication,
  SWSTART trigger, start/stop, stats, fault handling, test hooks.
- Generated code is the single place where clocks, ranks, sampling times, DMA
  mode, and NVIC priorities are defined.
- A clock-tree change that invalidates the generated trigger period is detected
  at startup instead of silently changing the sample rate.
- `cubemx.ps1` no longer patches HAL configuration or restores HAL sources.

**Non-Goals**

- No change to the UDP protocol, packet layout, host tools, UI, LEDs, CLI, or
  test hooks.
- No change to the 72 MHz clock tree, channel list, or 10 kHz rate.
- No migration of ETH/LwIP/USART3/USB/I2C; they are already CubeMX-owned.
- No attempt to use the TIM2→ADC hardware TRGO route.
- No ADC3 / A3–A5 support.

## Decisions

### 1. CubeMX owns the acquisition configuration

Use generated `MX_ADC1_Init`, `MX_TIM2_Init`, `MX_DMA_Init`, and the
`HAL_ADC_MspInit` / `HAL_TIM_Base_MspInit` functions. `acq.c` references the
generated `hadc1`, `htim2`, `hdma_adc1` through `extern` declarations from
`main.h`.

*Alternatives considered*

- **Keep the hand-written BSP** and document it (status quo): CubeMX keeps
  hiding the analog pins and every regeneration needs the script workaround.
  Rejected because it preserves the two-sources-of-truth problem the change
  exists to remove.
- **Keep BSP handles but add pins only to `.ioc`**: CubeMX would show the pins
  but still generate no ADC/TIM/DMA init, and the pin mode would be owned in
  two places. Rejected as a half-migration.

### 2. Software trigger from the TIM2 update ISR remains

CubeMX configures ADC1 with *External Trigger = Software Start* and TIM2 as a
plain 10 kHz time base with update interrupt enabled. `HAL_TIM_PeriodElapsedCallback`
keeps writing `ADC_CR2_SWSTART`.

*Rationale*: this is the verified behavior. Selecting a TIM2 TRGO trigger in
CubeMX would emit `ExternalTrigConv = ADC_EXTERNALTRIGCONV_T2_TRGO`, which was
measured not to start conversions on this board.

*Consequence*: the `.ioc` must **not** set an ADC external trigger; the design
review must confirm `MX_ADC1_Init` contains `ADC_SOFTWARE_START`.

### 3. Generated IRQ handlers replace the ones in `acq.c`

CubeMX generates `DMA2_Stream0_IRQHandler` and `TIM2_IRQHandler` in
`Core/Src/stm32f7xx_it.c`. They are removed from `acq.c`. The weak HAL
callbacks (`HAL_ADC_ConvHalfCpltCallback`, `HAL_ADC_ConvCpltCallback`,
`HAL_ADC_ErrorCallback`, `HAL_TIM_PeriodElapsedCallback`) stay in `acq.c`
because CubeMX does not generate them and they carry the ring/trigger logic.

*Alternative*: keep the IRQ handlers in `acq.c`. Rejected — CubeMX would emit
duplicate symbols once the peripherals are in the `.ioc`.

### 4. Runtime clock-safety guard instead of runtime clock setup

The generated period is a constant computed from the clock tree at generation
time (72 MHz TIM2 clock → ARR 7199). Recomputing it at runtime would fight
CubeMX ownership, so `Acq_Init` instead **validates** the generated values
before starting:

- Derive the TIM2 input clock from `HAL_RCC_GetPCLK1Freq()` and the APB1
  prescaler; compute the period that yields `ACQ_TRIGGER_HZ`; compare with
  `htim2.Init.Period` (allow ±1 count for rounding).
- Compute the ADC clock from `HAL_RCC_GetPCLK2Freq()` and
  `hadc1.Init.ClockPrescaler`; fail if it exceeds 36 MHz.
- Fail with `acq_fail("TIM2 clock")` / `acq_fail("ADC clock")` if either check
  fails.

This turns a silent rate regression into the existing visible fault path
(LED pattern + `FAULT:` line + `acq: stopped`), which is already specified by
`daq-acquisition`.

*Alternative*: delete the runtime derivation entirely and trust CubeMX.
Rejected: the current code was hardened against exactly this failure mode, and
a stale `.ioc` after a clock edit is a realistic mistake.

### 5. `.ioc` authoring is validated by generation, not by assumption

Because no STM32F7 reference `.ioc` with ADC1+TIM2+DMA2 is available locally,
the `.ioc` edit is accepted only when CubeMX headless generation produces the
expected code. The oracle for each element:

| `.ioc` intent | Generated evidence |
|---|---|
| PA3/PC0/PC3 analog | `HAL_GPIO_Init` with `GPIO_MODE_ANALOG`, `GPIO_NOPULL` in `MX_GPIO_Init` or ADC MSP |
| ADC1 5 ranks, scan, SW start, DMA continuous | `MX_ADC1_Init` with `NbrOfConversion = 5`, `ScanConvMode = ENABLE`, `ExternalTrigConv = ADC_SOFTWARE_START`, `DMAContinuousRequests = ENABLE`, and five `HAL_ADC_ConfigChannel` calls in order IN3, IN10, IN13, VREFINT, TEMPSENSOR |
| Sampling times | `ADC_SAMPLETIME_15CYCLES` for IN3/IN10/IN13, `ADC_SAMPLETIME_480CYCLES` for VREFINT/TEMPSENSOR |
| ADC clock ≤ 36 MHz | `ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4` at 72 MHz PCLK2; `RCC.ADC12outputFreq_Value` ≤ 36000000 |
| TIM2 10 kHz | `MX_TIM2_Init` with `Prescaler = 0`, `Period = 7199`, `CounterMode = UP`; `TIM2_IRQn` enabled |
| DMA2 Stream 0 circular half-word | `hdma_adc1.Instance = DMA2_Stream0`, `Channel = DMA_CHANNEL_0`, `Mode = DMA_CIRCULAR`, half-word, high priority, `__HAL_LINKDMA` |
| NVIC priorities | `DMA2_Stream0_IRQn` preempt 5, `TIM2_IRQn` preempt 6 |
| Init order | `MX_DMA_Init()` before `MX_ADC1_Init()`; both before `App_Init()` |

Peripheral initialization is generated into `Core/Src/main.c` (this project has
`ProjectManager.CoupleFile=false`), so there are no `adc.c`/`tim.c`/`dma.c`
files. MSP code goes to `Core/Src/stm32f7xx_hal_msp.c` and the IRQ handlers to
`Core/Src/stm32f7xx_it.c`.

The working loop is: edit `.ioc` → generate into a scratch tree → inspect the
generated code above → adjust keys until the table matches. Do not copy a
guessed key set into the repository without this check.

*Alternative*: configure once in the CubeMX GUI and commit the result.
Equivalent outcome and allowed; the same generated-evidence check applies.

### 6. Verification stays behavior-first

The refactor is accepted only if the pre-existing measurements still hold:
~156 pps, 10.00–10.01 kSPS/channel, 0 invalid packets, 0 board drops, VREFINT
1488–1498, and unchanged test-hook behavior (`debug fault`, `debug stall`,
`debug txskip`, `debug linkdown`).

## Risks / Trade-offs

- **CubeMX regeneration drops `App_Init` / USER CODE in `main.c`** → keep the
  existing `App_Init`/`MX_LWIP_Init` guard in `cubemx.ps1`; never copy `Core/`
  into the scratch tree without it.
- **Generated ADC config uses a hardware trigger or wrong rank order** → the
  generated-source check in Decision 5 and the fixed-order scenario in
  `daq-acquisition` catch it; VREFINT sanity catches a permuted rank map.
- **Loss of runtime clock adaptation** → replaced by the startup validation
  guard (Decision 4). A clock change now requires `.ioc` regeneration, which is
  documented.
- **Duplicate IRQ symbols during the transition** → remove the handlers from
  `acq.c` in the same change that first generates `stm32f7xx_it.c`; the build
  fails loudly (multiple definition) if missed.
- **NVIC priority inversion between ETH, DMA2 Stream 0 (5) and TIM2 (6)** →
  keep the existing priorities; re-check `stm32f7xx_it.c`/`adc.c` after
  generation and re-run the 60 s capture.
- **`HAL_ADC_MspInit` enabling the DMA clock while `MX_DMA_Init` also does** →
  harmless (idempotent `__HAL_RCC_DMA2_CLK_ENABLE`); do not remove either.
- **`cubemx.ps1` simplifying too early** → remove the HAL restore only after a
  full generation produces `stm32f7xx_hal_conf.h` with ADC/TIM enabled and
  leaves the HAL ADC/TIM sources in `Drivers/`; otherwise revert the script
  edit, not the `.ioc`.

## Migration Plan

1. Capture a baseline: build, flash, 10 s capture, and `status` output on
   `.51` (and `.50` after the fleet rebuild).
2. Add ADC1/TIM2/DMA2 and the analog pins to `DAQBoard.ioc`; generate into the
   scratch tree and confirm the Decision 5 table.
3. Generate for real with `cubemx.cmd`, keeping `App/` untouched.
4. Refactor `acq.c`/`acq.h` to use generated handles and delete duplicated
   init/IRQs; rebuild until clean.
5. Simplify `cubemx.ps1`; run `cubemx.cmd -DryRun` and confirm a no-op diff.
6. Flash `.51`, verify rate/VREF/drops/UDP and the four test hooks; then rebuild
   and flash `.50` with `-BoardIp 192.168.1.50`.
7. Update docs, then sync the reviewed files to the GitHub clone.

**Rollback**: restore `DAQBoard.ioc`, `Core/`, and `App/Src/acq.c` from git;
`Drivers/` was never synced, so the HAL stays intact. The last verified firmware
can be reflashed without reverting the repository.

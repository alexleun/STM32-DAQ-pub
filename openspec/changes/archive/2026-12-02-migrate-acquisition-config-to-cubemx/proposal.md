# Proposal

## Why

The acquisition hardware configuration (ADC1, TIM2, DMA2, and the PA3/PC0/PC3
analog pins) is hand-written in `App/Src/acq.c` and invisible in
`DAQBoard.ioc`. CubeMX therefore cannot show or validate the acquisition
path, and `scripts/cubemx.ps1` must patch `stm32f7xx_hal_conf.h` and restore
ADC/TIM HAL files after every regeneration. This makes the repository fragile:
a future clock change, pin change, or CubeMX regeneration can silently
diverge from the BSP, and the hardware configuration has two sources of truth.

## What Changes

- Move the ADC1 / TIM2 / DMA2 configuration and the PA3, PC0, PC3 analog pin
  assignments into `DAQBoard.ioc` so CubeMX shows the full acquisition path.
- Refactor `App/Src/acq.c` to consume the CubeMX-generated `hadc1`, `htim2`,
  and `hdma_adc1` handles and MSP initialization instead of creating its own
  handles and clocks.
- Remove the now-duplicated initialization, NVIC setup, and IRQ handlers from
  `acq.c` (`HAL_ADC_Init`, `HAL_TIM_Base_Init`, `HAL_DMA_Init`,
  `HAL_NVIC_*`, `DMA2_Stream0_IRQHandler`, `TIM2_IRQHandler`), keeping the
  weak HAL callbacks that implement block publication and SWSTART triggering.
- Keep the runtime guard that proves the generated TIM2 period still yields the
  required trigger rate, so a stale `.ioc` cannot silently change the sample
  rate.
- Simplify `scripts/cubemx.ps1`: drop the ADC/TIM HAL restore and
  `stm32f7xx_hal_conf.h` patching once the `.ioc` enables those peripherals.
- Update `docs/ADC_CONFIG.md`, `docs/PINOUT.md`, `AGENTS.md`, and `README.md`
  to describe CubeMX as the source of truth for the acquisition path.
- **BREAKING** (developer workflow only): after this change, acquisition
  settings must be edited in `DAQBoard.ioc`/CubeMX and regenerated, not in
  `acq.c`.

## Capabilities

### New Capabilities

None. This is a configuration-ownership refactor with no externally observable
behavior change, so the change declares `skip_specs: true`.

### Modified Capabilities

None. The `daq-acquisition` requirements (5 channels, 10 kHz, DMA block
publication, bounded queue, diagnostics, safe failure) remain unchanged and
become the acceptance criteria for the refactor.

## Impact

- `DAQBoard.ioc`: adds `ADC1`, `TIM2`, `DMA2` and the analog pin assignments.
- `Core/`: CubeMX generates `adc.c`, `tim.c`, `dma.c`, updates `main.c`,
  `stm32f7xx_hal_msp.c`, `stm32f7xx_it.c`, and `stm32f7xx_hal_conf.h`.
- `App/Src/acq.c`, `App/Inc/acq.h`: shrink to buffer/ring/callback/start logic.
- `scripts/cubemx.ps1`: removes the ADC/TIM HAL restoration workaround.
- `docs/`, `AGENTS.md`, `README.md`: update the ownership and migration notes.
- No change to the UDP protocol, host tools, LED/CLI behavior, or test hooks.
- Both fleet boards (`.50`, `.51`) must be rebuilt, reflashed, and re-verified.

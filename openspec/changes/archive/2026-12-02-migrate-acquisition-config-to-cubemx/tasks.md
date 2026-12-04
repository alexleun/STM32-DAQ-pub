# Tasks

## 1. Baseline and reference material

- [x] 1.1 Capture the pre-change baseline on DAQ-02 (`.51`): `build.cmd -BoardIp 192.168.1.51`, `flash.cmd -StlinkSn <probe SN>`, `monitor.cmd -Port COM5 -Seconds 6`, and `python tools\udp_receiver.py --board 192.168.1.51 --seconds 10`; record pps, kSPS/ch, invalid, drops, and VREF range in the change notes.
- [x] 1.2 Save copies of `DAQBoard.ioc`, `Core/`, and `App/Src/acq.c` as the rollback point (git commit or `build/cubemx-baseline/`) and confirm they can be restored with `git checkout -- DAQBoard.ioc Core App/Src/acq.c`.

## 2. Acquisition configuration in CubeMX

- [x] 2.1 Add PA3, PC0, PC3 to `DAQBoard.ioc` as analog inputs for ADC1 (labels `A0`, `A1`, `A2`) and confirm CubeMX generates `GPIO_MODE_ANALOG` + `GPIO_NOPULL` pin init for them.
- [x] 2.2 Enable ADC1 with 5 regular ranks in order IN3, IN10, IN13, VREFINT, TEMPSENSOR; scan mode on, continuous conversion off, discontinuous off, software start, `DMAContinuousRequests = ENABLE`, 12-bit right-aligned; confirm generated `MX_ADC1_Init` matches this and contains `ADC_SOFTWARE_START` (no external trigger).
- [x] 2.3 Set per-channel sampling times: 15 cycles for IN3/IN10/IN13, 480 cycles for VREFINT/TEMPSENSOR; confirm the five generated `HAL_ADC_ConfigChannel` calls carry the expected `SamplingTime` values.
- [x] 2.4 Confirm the ADC clock stays ??36 MHz at 72 MHz PCLK2 (`ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4`, `RCC.ADC12outputFreq_Value ??36000000`) in the generated `.ioc` and `MX_ADC1_Init`.
- [x] 2.5 Enable TIM2 as a 10 kHz time base (prescaler 0, period 7199, up counter, auto-reload preload disabled) with the TIM2 update interrupt enabled; confirm `MX_TIM2_Init` and `TIM2_IRQn` in the generated code.
- [x] 2.6 Add DMA2 Stream 0 / Channel 0 for ADC1 in circular mode, peripheral and memory half-word, memory increment on, peripheral increment off, high priority, FIFO disabled; confirm `hdma_adc1` is generated with `__HAL_LINKDMA` and that `MX_DMA_Init` runs before `MX_ADC1_Init`.
- [x] 2.7 Set NVIC priorities to `DMA2_Stream0_IRQn` preempt 5 and `TIM2_IRQn` preempt 6; confirm the generated `HAL_NVIC_SetPriority` calls and that USART3/ETH priorities are unchanged.
- [x] 2.8 Run `cubemx.cmd -DryRun`, then `cubemx.cmd`, and verify CubeMX regenerates `Core/Src/main.c` with `MX_ADC1_Init`/`MX_TIM2_Init`/`MX_DMA_Init`, `stm32f7xx_hal_msp.c` with the ADC/TIM/DMA MSP code, and `stm32f7xx_it.c` with both IRQ handlers; record the generated-evidence check from `design.md` Decision 5.
- [x] 2.9 Update `docs/ADC_CONFIG.md` to describe CubeMX as the source of truth, including the settings table and the generated files; verify the documented settings match the generated code.

## 3. Acquisition BSP refactor

- [x] 3.1 Declare/consume the generated `hadc1`, `htim2`, and `hdma_adc1` from `acq.c` (extern via `main.h`) and delete the file-static handles; verify `build.cmd` links without duplicate symbols.
- [x] 3.2 Delete `acq_gpio_init`, `acq_dma_init`, `acq_adc_init`, and `acq_timer_init` from `acq.c`, plus the local `HAL_ADC_Init`/`HAL_TIM_Base_Init`/`HAL_DMA_Init`/`HAL_NVIC_*` calls; verify no direct peripheral init remains in `App/`.
- [x] 3.3 Remove `DMA2_Stream0_IRQHandler` and `TIM2_IRQHandler` from `acq.c` once CubeMX generates them in `Core/Src/stm32f7xx_it.c`; verify `build.cmd` completes with no multiple-definition error.
- [x] 3.4 Keep `HAL_ADC_ConvHalfCpltCallback`, `HAL_ADC_ConvCpltCallback`, `HAL_ADC_ErrorCallback`, and `HAL_TIM_PeriodElapsedCallback` in `acq.c` (ring publication and `ADC_CR2_SWSTART`); verify the ring push path and trigger are unchanged by code review and that `Acq_PopBlock` still returns blocks.
- [x] 3.5 Implement the startup clock guard in `Acq_Init`: validate the generated TIM2 period against `HAL_RCC_GetPCLK1Freq()`/APB1 and the ADC clock against `HAL_RCC_GetPCLK2Freq()`/`ClockPrescaler`; verify a deliberately corrupted `htim2.Init.Period` (temporary local test) produces `Acq_HasFault()` with reason `TIM2 clock`, then revert.
- [x] 3.6 Keep `AcqRing_Init`, `HAL_ADC_Start_DMA` on the two-block buffer, `HAL_TIM_Base_Start_IT`, stats/`Acq_ResetStats`, and the five test-hook entry points unchanged; verify `tools\udp_receiver.py` still receives blocks and that `status` reports the same counters.
- [x] 3.7 Update `App/Inc/acq.h` comments and `docs/DEVELOPMENT.md` to state that acquisition configuration lives in `DAQBoard.ioc`; verify the docs contain no instruction to edit ADC/TIM/DMA in `acq.c`.

## 4. Tooling and repository documentation

- [x] 4.1 Remove the `stm32f7xx_hal_conf.h` patching and the ADC/TIM HAL source restore from `scripts/cubemx.ps1`; verify `cubemx.cmd -DryRun` reports no changes and a second `cubemx.cmd` still leaves `HAL_ADC_MODULE_ENABLED`/`HAL_TIM_MODULE_ENABLED` defined.
- [x] 4.2 Confirm `Drivers/STM32F7xx_HAL_Driver/Src/stm32f7xx_hal_adc*.c` and `stm32f7xx_hal_tim*.c` still exist after generation and that `build.cmd` succeeds; if they are deleted, restore Drivers syncing rather than reverting the `.ioc`.
- [x] 4.3 Update `AGENTS.md` (hardware ownership, CubeMX workflow, known pitfalls) to remove the "do not enable ADC/TIM/DMA in the `.ioc`" warning and document the new regeneration rule; verify every command in the updated sections still exists.
- [x] 4.4 Update `README.md` and `docs/PINOUT.md` to point at CubeMX for ADC/TIM/DMA configuration; verify the ADC/CubeMX limitation entry is removed or rewritten.

## 5. Hardware verification

- [x] 5.1 Flash DAQ-02 (`.51`) and verify `monitor.cmd -Port COM5 -Seconds 6` prints a status line with `ACQ ~10000Hz`, `drop=0`, `err=0`, and VREF in 1488??498.
- [x] 5.2 Run `python tools\udp_receiver.py --board 192.168.1.51 --seconds 60` and confirm ~156 pps, 10.00??0.01 kSPS/channel, 0 invalid packets, 0 board drops, and at most one initial sequence gap.
- [x] 5.3 Re-run the four test hooks (`debug fault`, `debug stall 1000`, `debug txskip 2000`, `debug linkdown`/`linkup`) and confirm the documented evidence is unchanged.
- [x] 5.4 Rebuild and flash DAQ-01 (`.50`, SN `<probe SN>`, COM4) and repeat the 10 s capture to confirm both boards behave identically.
- [x] 5.5 Run `debug.cmd -Batch` to confirm the firmware still stops at `main()` and the generated initialization order is `MX_DMA_Init` ??`MX_ADC1_Init` ??`MX_TIM2_Init` ??`App_Init`.

## Workflow follow-up

- Sync the reviewed changes to `the GitHub review copy` for review in GitHub Desktop (no commit by the assistant).
- Archive the change once hardware verification is recorded and the review is accepted.

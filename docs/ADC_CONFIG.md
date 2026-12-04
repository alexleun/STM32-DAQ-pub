# ADC configuration and CubeMX ownership

## Pin mapping

Verified against **UM1974** (`DM00244518`, STM32 Nucleo-144 boards), Arduino
connector table:

| Arduino | Pin | ADC channel | Used |
|---|---|---|---|
| A0 | PA3 | ADC123_IN3 | yes |
| A1 | PC0 | ADC123_IN10 | yes |
| A2 | PC3 | ADC123_IN13 | yes |
| A3 | PF3 | ADC3_IN9 | yes |
| A4 | PF5 / PB9 | ADC3_IN15 | yes |
| A5 | PF10 / PB8 | ADC3_IN8 | yes |
| A6 | PA5 | ADC12_IN5 | yes |
| A7 | PA6 | ADC12_IN6 | yes |
| A8 | PB1 | ADC12_IN9 | yes |
| A9 | PC2 | ADC123_IN12 | yes |
| A10 | PF4 | ADC3_IN14 | yes |
| A11 | PF6 | ADC3_IN4 | yes |
| A12 | PF7 | ADC3_IN5 | yes |
| A13 | PF8 | ADC3_IN6 | yes |
| A14 | PF9 | ADC3_IN7 | yes |
| VREFINT | internal | ADC1_IN17 | yes |
| Temperature | internal | ADC1_IN18 | yes |

A3-A5 are ADC3-only on this board. A6-A8 (PA5, PA6, PB1) are labelled on the
Morpho headers; PA5/PA6 may also appear on the Arduino digital header. Verify on
the board silkscreen before wiring.

**Careful with the Arduino digital header:** D11 = PA7 = `RMII_CRS_DV`. Putting a
jumper on it stops Ethernet receive while the PHY still reports link up. D12 =
PA6, D13 = PA5, D14 = PB9, D15 = PB8.

### Remaining free analog pins

Fifteen ADC-capable pins remain unused after Ethernet, USB, USART3, I2C1, the
LEDs and the bench DAC: PC2, PF4, PF6, PF7, PF8, PF9 (and PA0, which the UI
polls as the alternate button, plus the `ADCx_EXTI11` trigger-only lines).

### ADC3 mapping

Checked against the CubeMX F746ZG MCU database (`db/mcu/STM32F746ZGTx.xml` and
`db/mcu/IP/DMA-STM32F777_dma_v2_0_Modes.xml`), which carries the same request
table as RM0385:

| Item | Value |
|---|---|
| ADC3 DMA request | DMA2, channel 2 |
| Stream used | DMA2 Stream 1 (Stream 0 is ADC1, channel 0) |
| PF3 | ADC3_IN9 (A3) |
| PF5 | ADC3_IN15 (A4) |
| PF10 | ADC3_IN8 (A5) |

## Where the configuration lives

`DAQBoard.ioc` is the **single source of truth** for the acquisition path.
CubeMX shows:

- `ADC1` with eight regular ranks: IN3, IN10, IN13, IN5, IN6, IN9, VREFINT, TEMPSENSOR
- `ADC3` with three regular ranks: IN9, IN15, IN8
- `TIM2` as a 10 kHz time base with the update interrupt enabled
- `DMA2 Stream 0 / Channel 0` for ADC1, circular, half-word, high priority
- `DMA2 Stream 1 / Channel 2` for ADC3, circular, half-word, high priority
- `DAC1` OUT1 on PA4 with `TIM6` at 1 MHz (bench signal, see below)
- PA3, PC0, PC3, PA5, PA6, PB1, PF3, PF5, PF10 as analog inputs (labels `A0`..`A8`)

[`App/Src/acq.c`](../App/Src/acq.c) no longer initializes peripherals. It only:

- owns the two-block DMA buffer per converter and the SPSC ring,
- pairs the ADC1 and ADC3 halves and publishes merged blocks from the callbacks,
- starts both ADC DMA transfers and the TIM2 interrupt in `Acq_Init`,
- writes `ADC_CR2_SWSTART` to ADC3 and ADC1 from the TIM2 update callback,
- validates the generated timing and reports faults,
- provides stats and the CLI test hooks.

**To change any acquisition setting, edit `DAQBoard.ioc` (or the CubeMX GUI)
and run `cubemx.cmd`.** Do not re-add `HAL_ADC_Init`, `HAL_TIM_Base_Init`,
`HAL_DMA_Init`, or NVIC setup to `acq.c`; CubeMX already generates them.

## CubeMX settings

| Item | Value |
|---|---|
| ADC1/ADC3 clock prescaler | PCLK2 / 2 (36 MHz at 72 MHz PCLK2, the part's maximum) |
| Resolution / alignment | 12 bit, right |
| Scan conversion | `ADC_SCAN_ENABLE` |
| Continuous conversion | disabled |
| Discontinuous conversion | disabled |
| External trigger | software start (`ADC_SOFTWARE_START`) |
| DMA continuous requests | enabled |
| End of conversion | `ADC_EOC_SEQ_CONV` |
| ADC1 ranks | 1 = IN3, 2 = IN10, 3 = IN13, 4 = IN5, 5 = IN6, 6 = IN9, 7 = VREFINT, 8 = TEMPSENSOR |
| Sampling time, IN3/IN10/IN13/IN5/IN6/IN9 | 15 cycles |
| Sampling time, VREFINT/TEMPSENSOR | 480 cycles |
| ADC3 ranks | 1 = IN9, 2 = IN15, 3 = IN8, 4 = IN12, 5 = IN14, 6 = IN4, 7 = IN5, 8 = IN6, 9 = IN7 (15 cycles) |
| TIM2 | prescaler 0, period 7199, up, no ARR preload |
| TIM2 interrupt | enabled, preempt priority 6 |
| DMA2 Stream 0 | ADC1, channel 0, peripheral→memory, circular, half-word, high |
| DMA2 Stream 0 interrupt | enabled, preempt priority 5 |
| DMA2 Stream 1 | ADC3, channel 2, peripheral→memory, circular, half-word, high |
| DMA2 Stream 1 interrupt | enabled, preempt priority 5 |

### Scan time budget

Each ADC1 scan must finish inside one 100 µs trigger period. At the 36 MHz ADC
clock and 12-bit resolution (12 conversion cycles plus the sampling time):

```text
6 external x (15 + 12)          =  162 cycles
2 internal x (480 + 12)         =  984 cycles
total                           = 1146 cycles = 31.8 us at 36 MHz
ADC3: 9 external x 27           =  243 cycles =  6.8 us at 36 MHz
```

Blocks are 40 frames, so a block is published every 4 ms (250 per second).

Two timing rules learned the hard way with 17 channels, both in `AGENTS.md`:

1. **TIM2 must have a higher NVIC priority than the ADC DMA streams** (4 vs 5).
   The merge runs in the DMA callback; when it delayed the trigger ISR the
   timer's single pending bit coalesced two updates and triggers were silently
   lost (10,000 Hz read as 8,880 Hz).
2. **The packet CRC must be table driven.** The bit-by-bit CRC-16 over 1360 bytes
   cost enough to starve the main loop at 250 blocks/s, and the ring overflowed.

That leaves about 68 µs of every period free, and VREFINT/temperature sample for
13.3 µs, above the datasheet's ~10 µs minimum.

History: the ADC clock was PCLK2/4 (18 MHz) before `add-adc3-channels`. At
18 MHz the scan took 59 µs, and with ADC3 running on the same trigger the ADC1
`SWSTART` was sometimes ignored, losing about 1.5 % of sequences. Running the
ADC at its 36 MHz maximum fixed the loss without shortening the internal
sampling time.

The channel merge inside the DMA callback is a separate cost that does not show
up in the ADC budget: a table-driven loop with indirect indexing took long
enough in the callback to lose about 11 % of the triggers. The merge is
therefore an unrolled X-macro over the channel map (`ACQ_CHANNEL_MAP`).

CubeMX generates the init bodies into `Core/Src/main.c`
(`MX_DMA_Init`, `MX_ADC1_Init`, `MX_ADC3_Init`, `MX_DAC_Init`, `MX_TIM6_Init`,
`MX_TIM2_Init`) because this project does not use per-peripheral `adc.c`/`tim.c`
files. The MSP code and the IRQ handlers go to `Core/Src/stm32f7xx_hal_msp.c`
and `Core/Src/stm32f7xx_it.c`.

## Triggering: software start, not TRGO

TIM2 is a plain 10 kHz time base. Each update interrupt writes `ADC_CR2_SWSTART`
to ADC3 and then ADC1, so both converters run one sequence per trigger a few
hundred nanoseconds apart.

The hardware TIM2→ADC TRGO route was measured **not** to start conversions on
this board. Do not select a TIM2 trigger in the ADC configuration without
re-verifying on hardware; see [DEVELOPMENT.md](DEVELOPMENT.md).

## Clock safety

CubeMX computes the TIM2 period from the clock tree at generation time
(72 MHz timer clock → period 7199 → 10 kHz) and enforces the ADC clock limit
(≤ 36 MHz) when you pick the prescaler. Because those values are now generated
constants, `Acq_Init` validates them before starting:

- the TIM2 period must equal `tim2_clock / ACQ_TRIGGER_HZ - 1` (±1 count),
- the ADC clock derived from PCLK2 and the prescaler must be ≤ 36 MHz.

If either check fails, acquisition reports `FAULT: TIM2 clock` (or
`FAULT: ADC clock`), the LEDs show the fault pattern, and the board does not
claim streaming.

## Bench signal source (DAC1 triangle)

PA4 carries a hardware-generated triangle from DAC1, stepped by TIM6. It exists
so the board can validate itself (channel mapping, skew, loopback) without an
external generator. It is off by default and enabled with `debug sig on`.

| Item | Value |
|---|---|
| Pin | PA4 (DAC1_OUT1, buffer enabled) |
| Wave generation | Triangle, maximum amplitude 4095 |
| Trigger | TIM6 TRGO |
| TIM6 | prescaler 0, period 71 → 1 MHz update |
| Slope | 1 count per µs (122 Hz full triangle) |
| Console command | `debug sig on` / `debug sig off` |

Two pitfalls, both encoded in `DAQBoard.ioc`:

1. **TIM6 `Period = 0` never generates an update event.** The counter stays at 0,
   `SR.UIF` never sets, and the DAC is never triggered. Use period 71 with
   prescaler 0 for 1 MHz.
2. **TIM6's trigger output defaults to `TIM_TRGO_RESET`**, which only pulses on
   software UG. Set `TIM6.TIM_MasterOutputTrigger=TIM_TRGO_UPDATE`.

`Drivers/` does not receive the DAC HAL from `cubemx.cmd`, so
`stm32f7xx_hal_dac.c`, `stm32f7xx_hal_dac_ex.c` and their headers must be
copied from the Cube F7 package into `Drivers/STM32F7xx_HAL_Driver/`.

### Measured A2-to-A3 skew

With PA4 wired to both A2 and A3 and `debug sig on`:

```text
python tools\adc_skew.py --board 192.168.1.51 --seconds 10
skew : -1.72 us  (std 10.34, 95% CI +/-0.065)
```

Re-measured after the project was rebuilt on a new disk: **-1.83 µs**
(95 % CI ±0.063), so the result is reproducible. With 17 channels and 40-frame
blocks it measures **-2.12 µs** (95 % CI ±0.056), still inside the 5 µs limit.

A3 (ADC3) samples **about 2 µs before** A2 (ADC1), consistent with the TIM2
ISR writing `SWSTART` to ADC3 first. The requirement is at most 5 µs.

## Initialization order

```text
MPU_Config
HAL_Init
SystemClock_Config
MX_GPIO_Init            (LEDs, button, analog pins A0-A8)
MX_DMA_Init             (DMA2 clock, Stream 0 + Stream 1 NVIC)
MX_I2C1_Init
MX_USART3_UART_Init
MX_USB_OTG_FS_PCD_Init
MX_LWIP_Init
MX_ADC1_Init            (ADC1 + 8 ranks)
MX_TIM2_Init            (10 kHz)
MX_ADC3_Init            (ADC3 + 3 ranks)
MX_DAC_Init             (DAC1 triangle, TIM6 trigger)
MX_TIM6_Init            (1 MHz)
App_Init                (Acq_Init: validate, Start_DMA x2, TIM2 start)
App_Loop                (pop blocks, UDP send)
```

The ADC3 finish callbacks copy each half into a pending buffer; the ADC1
callbacks mark their half ready. Whichever completes the pair merges the two
converters into one 11-channel block and pushes it to the 16-block SPSC ring.
The ring is drop-newest; the ISR never blocks.

## Verification

A bench check with jumper wires on A0/A1/A2 (GND, +3V3 and mixed levels) is
documented in [ADC_ELECTRICAL_CHECK.md](ADC_ELECTRICAL_CHECK.md), including the
100 ms PHY-poll coupling artifact found on one board. The A3-A5 variant and the
skew measurement are recorded in the same document.

**A12/A13/A14 (PF7/PF8/PF9) read stable mid-levels when unconnected** (~394,
~612, ~794 counts, standard deviation 2-9) rather than floating near mid-scale
like A0-A8. They still track their own pins (A9-A11 verified with jumpers), but
whoever uses those three inputs should check whether something loads them on the
board, and should verify with a jumper to GND and +3V3 before trusting the
absolute readings.

Normal `status` output:

```text
ACQ 10000 Hz x 11 ch (A0-A8, VREF, TEMP)
vref 1489-1496  temp 930-938
drop 0  err 0
```

Host capture (`python tools\udp_receiver.py --seconds 10`) should show
~156 packets/s, 10.00-10.01 kSPS/channel, 0 invalid packets.

If VREFINT is missing or out of range, check:

1. `ADC1` is present in `DAQBoard.ioc` with eight ranks and the `/2` prescaler.
2. `ADC3` is present with three ranks (IN9, IN15, IN8).
3. `DMA2 Stream 0` is assigned to `ADC1`, `DMA2 Stream 1` to `ADC3`, both circular.
4. `TIM2` update interrupt is enabled and `Acq_Init` reported no clock fault.
5. Regenerate with `cubemx.cmd` after any `.ioc` edit.

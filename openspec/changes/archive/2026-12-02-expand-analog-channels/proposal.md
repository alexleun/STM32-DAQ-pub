# Proposal

## Why

The bench outgrew the six analog inputs on the Arduino header. Fifteen
ADC-capable pins remain on the LQFP144 and nine of them are unused, so the board
can carry more channels without new hardware. The 64-frame UDP block has room for
eleven channels before the datagram would need fragmentation.

This change records the channel expansion that is already implemented and
verified: ADC3 was added for A3-A5 and ADC1 grew to eight ranks for A6-A8. It
consolidates the two earlier changes (`add-adc3-channels` and the original
`expand-analog-channels`) whose OpenSpec records were lost when a hard disk
failed and the project was restored from an older GitHub copy.

## What Changes

- Add **A6 (PA5, ADC1_IN5)**, **A7 (PA6, ADC1_IN6)** and **A8 (PB1, ADC1_IN9)**
  to the ADC1 scan alongside A0-A2, VREFINT and the temperature sensor.
- Add **A3 (PF3, ADC3_IN9)**, **A4 (PF5, ADC3_IN15)** and **A5 (PF10,
  ADC3_IN8)** on a second converter, sampled on the same 10 kHz trigger.
- Raise the ADC clock to its 36 MHz maximum (PCLK2/2) so the longer scan still
  fits the 100 µs trigger period.
- Merge the two converters through a channel map that is unrolled at compile
  time, keeping the DMA callback fast enough not to delay the next DMA event.
- Bump the packet format to **version 3** (11 channels, 1408 B payload, 1436 B
  datagram). Versions 1 and 2 remain decodable by the host tools.
- Add an on-board bench signal (DAC1 triangle on PA4, `debug sig on|off`) so the
  channel map and the A2/A3 skew can be measured without a generator.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-acquisition`: the sampled channel set grows from five to eleven, the
  fixed sample order becomes A0-A8, VREFINT, temperature, and the ADC clock and
  merge strategy change to keep the scan inside one trigger period.
- `daq-streaming`: the data packet becomes version 3 with eleven channels, and
  the host capture tool must accept versions 1, 2 and 3.

## Impact

- **CubeMX (`DAQBoard.ioc`)**: ADC1 eight ranks, ADC3 three ranks, ADC clock
  PCLK2/2, DMA2 Stream 1 for ADC3, DAC1 OUT1 on PA4 with TIM6 at 1 MHz.
- **Firmware**: `App/Src/acq.c` (pair-and-merge, `ACQ_CHANNEL_MAP`), `acq.h`
  (11 channels), `sig_gen.c/h` (bench signal), `net_udp.c` (v3), `ui.c`.
- **Drivers**: `stm32f7xx_hal_dac*.c/.h` added to `Drivers/` by hand, because
  `cubemx.cmd` intentionally does not sync that directory.
- **Host tools**: `udp_receiver.py` and `adc_check.py` gain the v3 layout;
  `adc_skew.py` is new.
- **Resources**: RAM 63,976 B of 320 KB; streaming ~220 KB/s of a 100 Mbit link.
- **Timing**: ADC1 scan 31.8 µs of the 100 µs period at 36 MHz.
- **Board access**: A6-A8 are on the Morpho headers (PA5/PA6/PB1); Arduino
  digital D11 is PA7 = RMII_CRS_DV and must stay free.

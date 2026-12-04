# Tasks

## 1. CubeMX configuration

- [x] 1.1 Enable ADC3 with ranks IN9/IN15/IN8 and DMA2 Stream 1; verified `MX_ADC3_Init` and the DMA2 Stream 1 IRQ are generated
- [x] 1.2 Add PA5, PA6 and PB1 as ADC1_IN5/IN6/IN9 with labels A6/A7/A8, and PF3/PF5/PF10 as ADC3 inputs labelled A3/A4/A5; verified `main.h` exports the pin macros
- [x] 1.3 Extend ADC1 to eight ranks in the order IN3, IN10, IN13, IN5, IN6, IN9, VREFINT, TEMPSENSOR; verified the generated `MX_ADC1_Init` assigns ranks 1-8 in that order
- [x] 1.4 Raise the ADC clock to PCLK2/2 (36 MHz) and confirm `Acq_Init` clock validation accepts it
- [x] 1.5 Add DAC1 OUT1 on PA4 with TIM6 at 1 MHz (`Period = 71`, `TIM_TRGO_UPDATE`); verified `DOR1` steps after `debug sig on`

## 2. Firmware acquisition path

- [x] 2.1 Set `ACQ_ADC1_CHANNELS` to 8 and `ACQ_CHANNELS` to 11; block-size static assertion passes
- [x] 2.2 Merge the two converters through `ACQ_CHANNEL_MAP` and verify VREFINT is slot 9 and temperature slot 10 on hardware
- [x] 2.3 Keep the pairing guard; verified a deliberate ADC3 DMA stop gives `FAULT: ADC sync`, `acq: stopped`, `errors=1`
- [x] 2.4 Add the bench signal module (`sig_gen.c/h`) and the `debug sig on|off` console command

## 3. Protocol version 3

- [x] 3.1 Set the packet version to 3; the datagram-size static assertion passes at 1436 bytes
- [x] 3.2 Document versions 1, 2 and 3 in `docs/UDP_PROTOCOL.md`
- [x] 3.3 `STATUS` reports `channels=11` and the banner/serial output show A0-A8, VREF, TEMP

## 4. Host tools and documentation

- [x] 4.1 `tools/udp_receiver.py` accepts v1/v2/v3 and writes one CSV column per channel
- [x] 4.2 `tools/adc_check.py` prints all eleven channels
- [x] 4.3 Add `tools/adc_skew.py` with ramp and edge modes
- [x] 4.4 Update `docs/ADC_CONFIG.md`, `docs/ADC_ELECTRICAL_CHECK.md` and `AGENTS.md`

## 5. Hardware verification

- [x] 5.1 Build and flash both boards; builds are byte-identical to the verified pre-crash binaries
- [x] 5.2 Status line: 9984-10016 Hz, `drop=0`, `err=0` on both boards
- [x] 5.3 UDP capture: v3, 11 channels, ~156 pps, 110 kSPS aggregate, 0 invalid
- [x] 5.4 60-second regression: 0 invalid, one initial ARP gap
- [x] 5.5 10-minute soak: no `FAULT: ADC sync` over 642 s
- [x] 5.6 Channel map with jumpers: A6 (GND) 1.3, A7 (3V3) 4093.4, A8 (GND) 2.7 - each in its own slot
- [x] 5.7 Skew with the PA4 bench signal: A3 samples 1.83 us before A2 (95 % CI +-0.063 us), inside the 5 us limit

## Workflow follow-up

- Archive this change once the hardware verification above is confirmed.

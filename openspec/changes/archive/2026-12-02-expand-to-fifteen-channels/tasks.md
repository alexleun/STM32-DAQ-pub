# Tasks

## 1. CubeMX configuration

- [x] 1.1 Confirm PC2, PF4 and PF6-PF9 are unused and reachable on the board headers; recorded in docs/ADC_CONFIG.md (all six are Morpho pins)
- [x] 1.2 Set PC2 = ADC3_IN12 (`A9`), PF4 = ADC3_IN14 (`A10`), PF6 = ADC3_IN4 (`A11`), PF7 = ADC3_IN5 (`A12`), PF8 = ADC3_IN6 (`A13`), PF9 = ADC3_IN7 (`A14`), all analog with no pull
- [x] 1.3 Extend ADC3 to nine regular ranks in the order IN9, IN15, IN8, IN12, IN14, IN4, IN5, IN6, IN7; verified `MX_ADC3_Init` assigns ranks 1-9 in that order
- [x] 1.4 `cubemx.cmd -DryRun` then `cubemx.cmd`; `App_Init`/`MX_LWIP_Init` survived and the ADC clock stayed at PCLK2/2

## 2. Firmware acquisition path

- [x] 2.1 Set `ACQ_ADC3_CHANNELS` to 9, `ACQ_BLOCK_FRAMES` to 40 and `ACQ_CHANNELS` to 17; `ACQ_CH_VREF`/`ACQ_CH_TEMP` are 15/16 and the block-size assertion passes
- [x] 2.2 Extend `ACQ_CHANNEL_MAP` with A9-A14; VREFINT reads 1492 in slot 15 and temperature ~941 in slot 16, so the tail of the map is correct
- [x] 2.3 ADC3 DMA buffer is 2 x 40 x 9 = 720 samples; `Acq_Init` reports no fault
- [x] 2.4 Status line reports 17 channels (A0-A14 plus vref/temp) and adds the PHY link state (`phy=100F`)
- [x] 2.5 Fix the two throughput bugs found at 250 blocks/s: TIM2 raised to NVIC priority 4 (above the DMA streams at 5) so the merge cannot delay the trigger, and the packet CRC switched to a table-driven implementation

## 3. Protocol version 4

- [x] 3.1 Set the packet version to 4; the datagram-size assertion passes at 1388 bytes
- [x] 3.2 Update `docs/UDP_PROTOCOL.md` with the version 4 layout (17 channels, 40 frames, 1388 B), keeping versions 1-3 documented
- [x] 3.3 `STATUS` reports `channels=17`

## 4. Host tools

- [x] 4.1 Version 4 layout in `tools/udp_receiver.py`; a capture decodes with 0 invalid packets and 17 CSV columns
- [x] 4.2 Version 4 layout in `tools/adc_check.py`; it prints all seventeen channels
- [x] 4.3 Version 4 layout in `tools/adc_skew.py` (same table; not yet exercised with 17 channels)

## 5. Documentation

- [x] 5.1 Update `docs/ADC_CONFIG.md` with the new pin map, the 9-rank ADC3 table, the revised timing budget and the trigger-priority/CRC notes
- [x] 5.2 Update `AGENTS.md` hardware facts, channel counts, block/packet row and the two new pitfalls

## 6. Hardware verification

- [x] 6.1 Build and flash; build exits 0 and flash reports "Flashed via SWD"
- [x] 6.2 Status line: 17 channels, 10000 Hz, `drop=0`, `err=0`, `phy=100F`
- [x] 6.3 UDP capture: v4, 250.2 pps, 10.01 kSPS/ch, 170.1 kSPS aggregate, 0 invalid
- [x] 6.4 60-second regression: 14999 packets, 250.0 pps, 10.00 kSPS/ch, 0 invalid, one initial gap
- [x] 6.5 5-minute streamed soak: 74997 packets, 250.0 pps, 0 invalid, one initial gap - no ring drops (received rate equals the 250 blocks/s production rate)
- [x] 6.6 Channel map with jumpers: A9 (GND) = 2.0, A10 (3V3) = 4093.1, A11 (GND) = 2.3, each in its own slot. A12-A14 read stable mid-levels (394/612/794 counts) while unconnected, unlike A0-A8 which float near 1000 - see note in docs/ADC_CONFIG.md
- [x] 6.7 Re-run `tools/adc_skew.py` with the PA4 bench signal on A2 and A3: A3 samples 2.12 us before A2 (95% CI +-0.056 us), inside the 5 us limit
- [x] 6.8 `debug stall 1000` gives `dropped = 219`, matching 250 blocks produced minus the 31 usable ring slots with 40-frame blocks

## Workflow follow-up

- Archive the change after the hardware verification in section 6 passes.

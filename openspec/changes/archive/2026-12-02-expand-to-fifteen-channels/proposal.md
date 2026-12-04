# Proposal

## Why

Ten ADC-capable pins remain unused on the LQFP144. Using six of them takes the
board from 9 to 15 external analog inputs, which is the practical ceiling for
this package given the pins taken by Ethernet, USB, USART3, I2C1, the LEDs and
the bench DAC. Beyond 15 there is nothing left to add.

The trade is that 17 channels no longer fit a single 64-frame datagram:
`frames × channels ≤ 722`, so the block must shrink to 40 frames.

## What Changes

- Add **A9 (PC2, ADC3_IN12)**, **A10 (PF4, ADC3_IN14)**, **A11 (PF6, ADC3_IN4)**,
  **A12 (PF7, ADC3_IN5)**, **A13 (PF8, ADC3_IN6)** and **A14 (PF9, ADC3_IN7)** to
  the ADC3 scan.
- Channel count 11 → **17**: fifteen external channels (A0-A14) plus VREFINT and
  the temperature sensor.
- Block size 64 → **40 frames**. At 10 kHz that is 250 packets/s, 1388-byte
  datagrams, and 4 ms of latency per block.
- Packet format becomes **version 4**. Versions 1-3 keep decoding, but they have
  a fixed frame count, so the host layout table gains an entry and the block size
  comes from the header.
- Host tools and documentation updated for the 17-channel layout.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-acquisition`: the sampled channel set grows from eleven to seventeen, and
  the block size drops from 64 to 40 frames.
- `daq-streaming`: the data packet becomes version 4 with seventeen channels and
  a 40-frame block.

## Impact

- **CubeMX (`DAQBoard.ioc`)**: ADC3 grows from 3 to 9 ranks; PC2, PF4, PF6-PF9
  become analog inputs.
- **Firmware**: `ACQ_ADC3_CHANNELS` 3 → 9, `ACQ_BLOCK_FRAMES` 64 → 40,
  `ACQ_CHANNELS` 17, channel map extended; ADC3 DMA buffer and merge length grow.
- **Protocol (`net_udp.c`)**: version 4; the datagram-size assertion must still
  pass at 1388 bytes.
- **Host tools**: version 4 layout in `udp_receiver.py`, `adc_check.py`,
  `adc_skew.py`.
- **Resources**: RAM roughly unchanged (16 blocks of 1368 B ≈ 21.9 KB against
  22.7 KB today); bandwidth ~347 KB/s of 100 Mbit.
- **Timing**: ADC1 stays 31.8 µs; ADC3 grows from 2.3 µs to 6.8 µs. Both inside
  the 100 µs period, but the merge callback does 17 loads per frame instead of
  11, so it must be re-checked for trigger loss.
- **Signal integrity**: PC2 sits next to RMII_MDC (PC1), where the electrical
  check found a periodic coupling artefact. A9 should be treated as the least
  clean channel.
- **Access**: all six pins are on the Morpho headers.

# Spec Delta

## ADDED Requirements

### Requirement: Protocol version 6 packet layout

Protocol version 6 SHALL keep the 32-byte header and 40-frame/17-analog-channel
block, and SHALL append a 40-word (80-byte) little-endian DIO trailer after the
1360-byte analog payload. `payload_bytes` SHALL be 1440 and `crc16` SHALL cover
all 1440 payload bytes. Trailer word i SHALL be the DIO state of frame i, bit N
= DIO<N>/PE<N>. A v6 datagram SHALL be 1472 bytes, fitting one Ethernet frame
without fragmentation.

#### Scenario: Version 6 datagram shape

- **WHEN** the host receives a version 6 data packet
- **THEN** `version=6`, `header_len=32`, `channels=17`, `frames=40`,
  `payload_bytes=1440`, and the datagram is 1472 bytes

#### Scenario: CRC protects analog and digital data

- **WHEN** the host recomputes CRC-16/CCITT-FALSE over the 1440-byte payload
- **THEN** it matches `crc16`
- **AND** a corrupted byte in the DIO trailer is rejected as invalid

#### Scenario: Trailer follows frame order

- **WHEN** frame i of a block has DIO bit N set
- **THEN** trailer word i has bit N set and all other trailer indices correspond to their frames

### Requirement: Digital capability in HELLO

`HELLO` SHALL report protocol version 6 and a `dio=16` capability token while
keeping the channel count at 17 analog channels and the existing analog channel
descriptors unchanged. Older hosts that ignore unknown tokens SHALL still parse
the reply.

#### Scenario: Discovery advertises digital capture

- **WHEN** the host sends `HELLO` to a v6 board
- **THEN** the identity line contains `proto=6`, `ch=17` and `dio=16`
- **AND** the `CH` descriptors still list A0-A14, VREFINT and temperature only

### Requirement: Host and tools accept versions 1 to 6

The host library, UDP receiver, ADC check/skew tools and raw-UDP example SHALL
accept packet versions 1 to 6, validating the version-specific payload layout
and CRC. Versions 1 to 5 SHALL retain their existing layouts without a DIO
trailer; version 6 SHALL expose the 80-byte trailer. Unknown versions or
mismatched lengths SHALL be rejected.

#### Scenario: Version 5 capture remains readable

- **WHEN** a version 5 packet is decoded
- **THEN** it is accepted with no DIO data and the existing channel layout

#### Scenario: Version 6 packet is decoded

- **WHEN** a version 6 packet is decoded
- **THEN** the decoder returns the analog frames and the 40-word DIO trailer

#### Scenario: Invalid trailer size is refused

- **WHEN** a version 6 packet declares 1360 payload bytes instead of 1440
- **THEN** the decoder rejects it as invalid

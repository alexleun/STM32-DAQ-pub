# Spec Delta

## MODIFIED Requirements

### Requirement: Self-describing binary sample packet

Each data packet SHALL begin with a 28-byte little-endian header carrying magic
`DAQ1`, version, header length, flags, sequence, board timestamp, sample rate,
channel count, frame count, payload length and a CRC-16 of the payload. Version 4
packets SHALL carry seventeen channels (A0-A14, VREFINT, temperature) as 40-frame
blocks of unsigned 16-bit samples, and SHALL fit one Ethernet frame without
fragmentation.

#### Scenario: Host parses a packet

- **WHEN** the host receives a version 4 data packet
- **THEN** the magic is `DAQ1`, the channel count is 17, the frame count is 40,
  the payload length equals frames × channels × 2, and the payload CRC matches

#### Scenario: Host accepts a legacy packet

- **WHEN** the host receives a version 1, 2 or 3 data packet
- **THEN** the host decodes it with five, eight or eleven channels respectively
  and the frame count from the header

#### Scenario: Sequence continuity

- **WHEN** the host receives a continuous stream without loss
- **THEN** each packet's sequence number is exactly one greater than the previous
  packet's sequence number, modulo 2^32

#### Scenario: Corrupt packet is rejected

- **WHEN** a packet has a bad magic, inconsistent length, unknown version, or bad
  payload CRC
- **THEN** the host counts it as invalid and does not add it to the capture

#### Scenario: Packet size fits one Ethernet frame

- **WHEN** a version 4 packet is transmitted
- **THEN** the UDP datagram is 1388 bytes, below the Ethernet MTU, and is not
  IP-fragmented

### Requirement: Host capture tool validates the stream

The repository SHALL provide a host-side tool that sends `START`, receives and
validates packets, reports packet rate, sample rate, sequence gaps, and invalid
packets, and can write a CSV capture. The tool SHALL take the channel count,
frame count and channel labels from the packet header and SHALL accept versions
1 to 4. It SHALL send `STOP` on exit and return a non-zero exit code when no
valid packets arrive or validation fails.

#### Scenario: Successful capture

- **WHEN** the tool is run against a running board for a fixed duration
- **THEN** it reports a non-zero packet rate, the channel count from the packet
  header, and no invalid packets
- **AND** it writes a CSV file with one column per channel when requested

#### Scenario: No stream available

- **WHEN** the tool receives no valid packets within its timeout
- **THEN** it exits with a non-zero status and an explanatory message

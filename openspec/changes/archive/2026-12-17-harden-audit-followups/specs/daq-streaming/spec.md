# Spec Delta

## MODIFIED Requirements

### Requirement: Host and tools accept versions 1 to 6

The host library, UDP receiver, ADC check/skew tools and raw-UDP example SHALL
accept packet versions 1 to 6, validating the version-specific payload layout
and CRC. Versions 1 to 5 SHALL retain their existing layouts without a DIO
trailer; version 6 SHALL expose the 80-byte trailer. Unknown versions or
mismatched lengths SHALL be rejected, including both truncated and oversized
datagrams with trailing bytes; the accepted datagram length SHALL equal
`header_len + payload_bytes` exactly.

#### Scenario: Version 5 capture remains readable

- **WHEN** a version 5 packet is decoded
- **THEN** it is accepted with no DIO data and the existing channel layout

#### Scenario: Version 6 packet is decoded

- **WHEN** a version 6 packet is decoded
- **THEN** the decoder returns the analog frames and the 40-word DIO trailer

#### Scenario: Invalid trailer size is refused

- **WHEN** a version 6 packet declares 1360 payload bytes instead of 1440
- **THEN** the decoder rejects it as invalid

#### Scenario: Oversized datagram is refused

- **WHEN** a valid v4, v5 or v6 datagram has trailing bytes appended
- **THEN** the decoder rejects it as invalid

#### Scenario: Known-value binary fixtures decode

- **WHEN** a checked-in 1472-byte v6 fixture and legacy v5 fixture are decoded
- **THEN** their header fields, analog samples, DIO trailer and CRC match the known fixture values

## ADDED Requirements

### Requirement: UDP transmit outcome counters are separated

The firmware SHALL expose separate counters for simulated test skips, pbuf
allocation failures, UDP send failures and link-unavailable send attempts,
while preserving the existing legacy `skip` meaning. `link_unavailable` SHALL be
reported separately and SHALL NOT be added to legacy `skip` because that
behavior did not exist before. `STATUS` SHALL retain existing fields and add
optional breakdown fields without breaking existing hosts.

#### Scenario: Legacy skip total preserved

- **WHEN** simulated TX skip, pbuf allocation failure or UDP send failure occurs
- **THEN** the matching breakdown counter and legacy `skip` both increase
- **AND** the other breakdown counters do not change

#### Scenario: Link unavailable reported separately

- **WHEN** a stream is active but the link is down and a send attempt is refused
- **THEN** `link_unavailable` increases
- **AND** legacy `skip` is unchanged

#### Scenario: STATUS remains backward compatible

- **WHEN** a host sends `STATUS`
- **THEN** the reply still contains the existing fields including `skip`
- **AND** the new breakdown tokens are present and the reply is not truncated

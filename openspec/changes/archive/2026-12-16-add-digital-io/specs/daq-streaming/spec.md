# Spec Delta

## ADDED Requirements

### Requirement: Digital I/O commands on the UDP control plane

The UDP control plane on port 5000 SHALL accept the `DIO` commands defined by
`daq-digital-io` and return the specified reply to the sender. `DIO` commands
SHALL be accepted on both an idle board and an active stream. Changing
direction, output latch or pull SHALL NOT stop, restart or renumber the sample
stream, and an invalid `DIO` command SHALL leave the stream and digital outputs
unchanged.

#### Scenario: Change an output while streaming

- **WHEN** the host starts a stream and then sends `DIO DIR 0001` and `DIO OUT 0001`
- **THEN** the board acknowledges both commands
- **AND** sample packets continue with an unbroken sequence and zero invalid packets

#### Scenario: Read inputs while streaming

- **WHEN** the host sends `DIO READ` during an active stream
- **THEN** the board replies with the current pin sample
- **AND** `STATUS` shows streaming still active with increasing packet count

#### Scenario: Invalid DIO command while streaming

- **WHEN** the host sends `DIO OUT 10000` during a stream
- **THEN** the board replies `ERR DIO`
- **AND** the stream and the previous digital output state are unchanged

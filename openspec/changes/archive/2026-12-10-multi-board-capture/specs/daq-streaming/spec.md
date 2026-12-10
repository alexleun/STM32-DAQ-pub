# Spec Delta

## MODIFIED Requirements

### Requirement: UDP control plane

The board SHALL accept the case-insensitive IPv4/UDP commands `START`, `STOP`,
`STATUS`, `HELLO` (alias `INFO`), `RATE <hz>` and `START <port>` on port `5000`.
`START` streams to the sender, on port 5001 unless a port in 1024-65535 is given;
`STOP` ends the stream; `STATUS` summarises state; `HELLO` reports identity and
capabilities; `RATE` selects the trigger rate. Unknown commands return an error.

#### Scenario: Start streaming

- **WHEN** the host sends `START` to port 5000
- **THEN** the board replies with an acknowledgement containing the destination
  address and port 5001
- **AND** sample packets begin arriving at that destination

#### Scenario: Start with an explicit port

- **WHEN** the host sends `START 5002`
- **THEN** the board acknowledges port 5002
- **AND** sample packets arrive at the sender on port 5002

#### Scenario: Invalid data port is refused

- **WHEN** the host sends `START 0` or `START 70000`
- **THEN** the board replies with an error and does not change the stream

#### Scenario: Stop streaming

- **WHEN** the host sends `STOP` while streaming
- **THEN** the board acknowledges the command
- **AND** no new sample packets are sent after the acknowledgement

#### Scenario: Status query

- **WHEN** the host sends `STATUS`
- **THEN** the reply contains the streaming state, packet count, dropped and
  skipped packet count, channel count and the active sample rate

#### Scenario: Unknown command

- **WHEN** the host sends an unrecognized command
- **THEN** the board replies with an error indication
- **AND** the current streaming state is unchanged

#### Scenario: Rate change is accepted

- **WHEN** the host sends `RATE 5000` while not streaming
- **THEN** the board acknowledges with the accepted rate
- **AND** subsequent packets report a sample rate of 5000 Hz

#### Scenario: Rate change is refused while streaming

- **WHEN** the host sends `RATE 5000` during an active stream
- **THEN** the board replies with an error and the stream continues at the
  previous rate

#### Scenario: Unsupported rate is refused

- **WHEN** the host sends a rate outside the supported presets
- **THEN** the board replies with an error and the rate is unchanged

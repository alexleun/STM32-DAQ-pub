# Spec Delta

## ADDED Requirements

### Requirement: Generator commands do not disturb the stream

The UDP control plane SHALL accept the `SIG` commands while a stream is active,
and changing the generator SHALL NOT stop, restart or renumber the sample
stream. An invalid generator command SHALL leave the stream and the output
unchanged.

#### Scenario: Change frequency while streaming
- **WHEN** the host starts a stream and then sends `SIG FREQ 500`
- **THEN** the board acknowledges the change
- **AND** sample packets continue with an unbroken sequence

#### Scenario: Invalid command while streaming
- **WHEN** the host sends `SIG WAVE noise` during a stream
- **THEN** the board replies with an error
- **AND** the stream and the generated signal are unchanged

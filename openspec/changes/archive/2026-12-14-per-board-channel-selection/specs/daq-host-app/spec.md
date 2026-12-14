# Spec Delta

## MODIFIED Requirements

### Requirement: Persistent channel visibility

The application SHALL persist which channels are hidden separately for each board
address. A channel hidden on one board SHALL stay hidden for that board after a
restart and SHALL remain in its channel list; other boards SHALL be unaffected.
**View → Show all channels** SHALL make every channel visible on the active board.
Hiding SHALL NOT stop acquisition or recording.

#### Scenario: Hide unused channels

- **WHEN** the operator unchecks three channels on `192.168.1.51` and reconnects
  later
- **THEN** those three remain unchecked on `192.168.1.51` and are absent from its
  trend and value panel

#### Scenario: Restore all channels

- **WHEN** the operator selects the restore action on the active board
- **THEN** every channel of that board is visible again
- **AND** the other boards' selections are unchanged

#### Scenario: Two boards keep separate views

- **WHEN** the operator hides A0 on `192.168.1.51` and switches to
  `192.168.1.50`
- **THEN** A0 is still visible on `192.168.1.50`
- **AND** returning to `192.168.1.51` shows A0 hidden

## ADDED Requirements

### Requirement: Per-board recording selection

The application SHALL provide a Log selection for each channel, independent of
the view selection and persisted per board address. A recording SHALL contain only
the channels selected for logging on that board, in `HELLO` order. Every channel
SHALL be selected by default, and a recording SHALL be refused when the active
board has no channel selected.

#### Scenario: Select channels to log

- **WHEN** the operator logs only A0 and A2 on a board and records a session
- **THEN** the CSV header contains A0 and A2 only
- **AND** the other channels remain visible in the live view

#### Scenario: View and log are independent

- **WHEN** the operator hides A1 from the view but leaves it selected for logging
- **THEN** A1 is absent from the trend and value panel
- **AND** its column is present in the recording

#### Scenario: No channel selected

- **WHEN** the operator starts a recording with every channel deselected for
  logging
- **THEN** the request is refused with an explanatory message
- **AND** no session folder is created

#### Scenario: Two boards log different sets

- **WHEN** `192.168.1.50` logs all channels and `192.168.1.51` logs only A2 and A3
- **THEN** each session folder has its own CSV header and metadata
- **AND** one recording can be stopped without affecting the other

#### Scenario: Log selection survives a restart

- **WHEN** the application is reopened and the same board reconnects
- **THEN** its log selection is restored

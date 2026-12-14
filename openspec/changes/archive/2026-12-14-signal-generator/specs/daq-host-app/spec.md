# Spec Delta

## ADDED Requirements

### Requirement: Signal generator control from the window

The application SHALL provide a signal-generator dialog for the active board with
waveform, frequency, amplitude, offset and On/Off controls, and SHALL show the
resulting values in both DAC counts and nominal volts. The last-used settings
SHALL be remembered across restarts. The dialog SHALL report board errors without
closing, and changing the active tab SHALL retarget subsequent edits to that
board.

#### Scenario: Configure the output
- **WHEN** the operator selects `sine`, 1 kHz, 1 V peak and 1.65 V offset, then
  clicks On
- **THEN** the active board starts the signal and the dialog shows `state=on`
- **AND** PA4 carries the configured signal

#### Scenario: Invalid amplitude is refused
- **WHEN** the operator enters an amplitude and offset that exceed full scale
- **THEN** the dialog shows the board's error and stays open
- **AND** the previous output is unchanged

#### Scenario: Settings follow the active board
- **WHEN** the operator switches to another board's tab and reopens the dialog
- **THEN** the dialog reflects that board's current generator state
- **AND** edits apply only to that board

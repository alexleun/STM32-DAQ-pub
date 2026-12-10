# Spec Delta

## ADDED Requirements

### Requirement: Channel display labels

The application SHALL allow the operator to assign a free-text display label to
any channel. The label SHALL replace the channel name in the channel list, the
numeric panel and the trend legend, and SHALL persist across restarts, keyed to
the canonical channel name. Captured data SHALL continue to use the canonical
channel names.

#### Scenario: Label a channel

- **WHEN** the operator double-clicks a channel name and enters a label
- **THEN** that label appears in the channel list, the numeric panel and the
  trend legend

#### Scenario: Label survives a restart

- **WHEN** the application is closed and reopened and the same board is connected
- **THEN** the saved label is applied to the same canonical channel

#### Scenario: Capture remains canonical

- **WHEN** a labelled channel is recorded
- **THEN** the CSV header and the session metadata still use the canonical
  channel name

### Requirement: Temperature in engineering units

The application SHALL display the internal temperature channel in degrees
Celsius, derived from its raw count and a VDDA estimate based on the VREFINT
reading, using the datasheet-typical sensor transfer (0.76 V at 25 °C,
2.5 mV/°C). It SHALL allow the operator to set a constant offset that is
persisted and applied to every temperature readout.

#### Scenario: Room-temperature reading

- **WHEN** the board is at room temperature
- **THEN** the temperature readout is a plausible Celsius value rather than a
  raw ADC count

#### Scenario: Operator trims the offset

- **WHEN** the operator sets a temperature offset of +1.5 °C
- **THEN** all temperature readouts increase by 1.5 °C and the offset is kept for
  the next run

### Requirement: Restorable panels

The application SHALL provide a menu that hides and restores the channel list,
the value panel and the console. Hiding a panel SHALL NOT stop acquisition or an
active recording.

#### Scenario: Restore a closed panel

- **WHEN** the operator closes the value panel and then selects it in the View
  menu
- **THEN** the panel is shown again

#### Scenario: Hide a panel while recording

- **WHEN** the operator hides a panel during an active recording
- **THEN** the capture continues and the data stream is unaffected

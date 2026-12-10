# Spec Delta

## ADDED Requirements

### Requirement: Per-channel display conversion

The application SHALL allow the operator to set a linear display conversion for
any channel: a scale in engineering units per count, a zero offset, a unit
string and a decimal precision. The converted value SHALL replace the default
voltage in the channel list and the numeric panel and SHALL be persisted per
canonical channel. The trend SHALL remain in ADC counts so channels with
different units can share one plot.

#### Scenario: Sensor with its own scale

- **WHEN** the operator sets a channel to `scale = 0.0061 bar/count`,
  `offset = -2.0 bar`, unit `bar`
- **THEN** the channel list and value panel show the converted value in bar

#### Scenario: Conversion survives a restart

- **WHEN** the application is reopened and the board reconnects
- **THEN** the saved conversion is applied to the same canonical channel

#### Scenario: Reset to the default

- **WHEN** the operator clears a channel's conversion
- **THEN** the channel shows the scale and unit reported by the board

### Requirement: Persistent channel visibility

The application SHALL persist which channels are hidden. A channel hidden by the
operator SHALL stay hidden after a restart and SHALL remain in the channel list,
and the application SHALL provide an action that makes every channel visible
again. Hiding SHALL NOT stop acquisition or recording.

#### Scenario: Hide unused channels

- **WHEN** the operator unchecks three channels and reconnects later
- **THEN** those three remain unchecked and absent from the trend and value panel

#### Scenario: Restore all channels

- **WHEN** the operator selects the restore action
- **THEN** every channel is visible again

### Requirement: Resizable console

The application SHALL provide a draggable divider between the trend and the
console, SHALL persist the chosen console height, and SHALL still allow the
console to be hidden and restored from the View menu.

#### Scenario: Resize the console

- **WHEN** the operator drags the divider upward
- **THEN** the console grows and the trend shrinks
- **AND** the next start uses the same height

#### Scenario: Collapse and restore

- **WHEN** the operator hides the console from the View menu
- **THEN** the trend expands; selecting Console restores the previous height

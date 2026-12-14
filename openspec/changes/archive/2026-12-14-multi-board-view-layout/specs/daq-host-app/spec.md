# Spec Delta

## ADDED Requirements

### Requirement: Selectable multi-board layouts

The application SHALL provide **Tabs**, **Grid** and **Overlay** layouts for the
connected boards. Grid SHALL show one pane per board in an automatic or
operator-chosen 1..N column grid, with draggable row and column dividers, and
SHALL scale beyond two boards. Selecting a pane SHALL make its board active for
the channel list and value panel, and every pane SHALL keep updating while
another board is active. The layout and column count SHALL persist.

#### Scenario: Two boards side by side

- **WHEN** two boards are connected and the operator selects Grid
- **THEN** both trends are visible at the same time
- **AND** no tab switch is needed to watch either board

#### Scenario: More than two boards

- **WHEN** five boards are connected and Grid uses three columns
- **THEN** the panes are arranged in two rows without overlap
- **AND** every pane has a readable board label

#### Scenario: Active pane

- **WHEN** the operator clicks the `.51` pane in Grid while `.50` was active
- **THEN** the channel list and value panel show `.51`
- **AND** both panes continue to update

#### Scenario: Layout persists

- **WHEN** the operator selects Grid with two columns and closes the window
- **THEN** the next start uses Grid with two columns when boards reconnect

### Requirement: Overlay comparison

In Overlay the application SHALL plot one selected canonical channel from every
connected board in one trend, with a distinct colour/line style and legend entry
per board. The channel selector SHALL list the active board's channels, and a
board without that channel SHALL be omitted. The overlay SHALL use each board's
own capture-relative time until a shared clock is applied and SHALL state that
the boards are not sample-aligned. The selected overlay channel SHALL persist.

#### Scenario: Compare one channel

- **WHEN** the operator selects Overlay and A2 with two boards connected
- **THEN** two A2 curves appear with board-labelled legend entries

#### Scenario: Change the compared channel

- **WHEN** the operator changes the selector from A2 to A0
- **THEN** the curves and legend update to A0 for every board

#### Scenario: A board lacks the channel

- **WHEN** a board's channel list does not contain the selected name
- **THEN** it is omitted from the overlay without an error

#### Scenario: No false alignment claim

- **WHEN** boards are overlaid without a shared clock
- **THEN** the view states that each board starts at its own first block
- **AND** the operator can use Grid for a sample-honest comparison

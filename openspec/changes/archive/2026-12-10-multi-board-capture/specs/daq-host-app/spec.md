# Spec Delta

## ADDED Requirements

### Requirement: Multiple board sessions

The application SHALL connect to several boards at once, assigning each its own
local UDP data port and session, and SHALL provide one selectable view per board
with independent stream, recording and status. A board that disconnects SHALL NOT
interrupt the other sessions.

#### Scenario: Connect two boards

- **WHEN** the operator connects `192.168.1.50` and `192.168.1.51`
- **THEN** both appear in the device list and each can stream on its own port

#### Scenario: Record two boards

- **WHEN** recording is started on both boards
- **THEN** each board writes its own session folder with its own metadata

#### Scenario: One board drops

- **WHEN** one board stops answering during a two-board session
- **THEN** the other board keeps streaming and recording
- **AND** the lost board is shown as disconnected

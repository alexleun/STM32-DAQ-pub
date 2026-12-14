# Proposal

## Why

With two boards connected, the channel checkbox is a single view selection keyed
by canonical channel name, so hiding a channel on one board hides it on the
other. Recordings also always contain all 17 channels; there is no way to log a
different set per board. Operators need each board to keep its own view and its
own logging set, independently.

## What Changes

- Channel visibility becomes a per-board setting, persisted by board address.
  **View → Show all channels** restores the active board only.
- Each board gets an independent **Log** selection, separate from the view
  checkbox.
- A recording writes only the logged channels; the CSV header and row order
  follow `HELLO` order, not click order.
- `meta.json` keeps every channel descriptor with a `logged` flag and records
  the selected CSV column set.
- A recording is refused when no channel is selected for logging.
- Both selections persist per board address across restarts; a legacy global
  `channel_visible` map seeds a board with no saved selection.
- The CLI gains `daq capture --channels A0,A2,...`; without it all channels are
  logged.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-host-app`: per-board view persistence and a separate per-board recording
  selection.
- `daq-capture-session`: the CSV contains the selected channels and the
  metadata records the selection.

## Impact

- Host: `gui/config.py`, `gui/channels.py`, `gui/main_window.py`, `session.py`,
  `recorder.py`, `cli.py`.
- Tests: GUI two-board selection, session/recorder subset, CLI `--channels`.
- Docs: `HOST_APP.md`, capture format notes, screenshot.
- No firmware or protocol change; captures from older firmware work.

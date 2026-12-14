# Design

## Context

`MainWindow` keeps one `ChannelPanel` for all boards, `config.channel_visible` is
keyed only by canonical name, and `Session`/`CsvSink` always write every channel.
Each board already has its own trend, stream, session and recorder.

## Goals / Non-Goals

**Goals:** per-board view and log selections, independent of each other; subset
CSV; metadata that still explains every channel; persistence by board address.

**Non-Goals:** per-board channel labels or scaling (still global), a new packet
format, or reordering CSV columns by click order.

## Decisions

### D1. Config schema

Add `AppConfig.board_channels: dict[str, dict]`:

```json
{
  "192.168.1.51": {
    "visible": {"A0": false},
    "log": {"A5": false, "A6": false}
  }
}
```

Only non-default (`false`) entries are stored, so "all visible" and "all logged"
are empty maps. A board with no entry inherits the legacy global
`channel_visible` for its view and logs all channels. Channel labels and formats
remain global.

### D2. Selection lives with the board session

`BoardSession` gains `visible: dict[str, bool]` and `logged: dict[str, bool]`,
initialized in `connect_to` and read/written in `config.board_channels`. The
shared `ChannelPanel` is populated from the active session on every tab switch;
`_apply_visibility` and a new `_apply_log` use the session maps.

### D3. Two checkboxes, separate signals

`ChannelPanel` gets a second checkbox column: View, Log, colour, Channel, Value.
`visibility_changed` and a new `log_changed` emit independently. Both are
suppressed while the panel is rebuilt for a tab switch.

### D4. Recorder takes a channel mask

`Session.start(..., channels: list[str] | None = None)` resolves names against
`device.names`, keeps `HELLO` order, and computes `indices`. `meta.json` gets
`csv.indices` and `csv.columns` for the selected set; every descriptor carries
`logged: bool`. `CsvSink.open` reads `csv.indices` and `write` emits only those
indices, so the header and rows always agree.

`channels=None` keeps the old all-channel default for the CLI and tests. An
empty selection raises `SessionError` before a folder is created.

### D5. Recording uses the active board's selection

`MainWindow.start_recording` passes the canonical names whose log checkbox is
set. The metrics (`blocks`, `frames`) are unchanged; `frames` still counts
frames, not cells. `meta.json` remains the data dictionary for all channels.

### D6. CLI and compatibility

`daq capture --channels A0,A2` selects a subset; it defaults to all. Captures
written before this change are unchanged and remain valid; a reader uses
`meta.json`'s `csv.columns` rather than assuming 17 channels.

## Risks / Trade-offs

- **CSV schema varies with the selection** → `meta.json` always names the
  columns and flags; docs and tests use the metadata.
- **A user deselects every log channel** → refused before the session starts.
- **More columns in the channel dock** → compact headers `View`/`Log`, fixed
  widths, and the dock can be resized.
- **Legacy global visibility** → only seeds a board's first view; after any
  per-board change the new map wins.
- **Two boards with the same address** are not supported (existing limitation).

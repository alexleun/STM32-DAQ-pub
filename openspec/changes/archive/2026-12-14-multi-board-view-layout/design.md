# Design

## Context

The trend lives in one `QSplitter` slot and `_select_board` swaps the active
board's `TrendWidget` into it, so only one is visible. Each board already owns a
`TrendWidget` with its own buffer, and `_tick` redraws only the active one.

## Goals / Non-Goals

**Goals:** Tabs, Grid and Overlay; N boards without code changes; active-pane
channel/value binding; persistence; no recorder/session impact.

**Non-Goals:** sample-aligned overlay before shared-clock; per-pane channel/value
panels; dragging panes between grid cells; synchronised zoom across panes.

## Decisions

### D1. Board pane and view area

Add `gui/views.py`:

- `BoardPane(QWidget)` — a thin clickable header (`board address`, active
  highlight) above that board's `TrendWidget`. It emits `activated(board)` when
  the header is clicked. The header is hidden in Tabs mode because the tab bar
  already names the board.
- `BoardViewArea(QWidget)` — owns the panes and switches between:
  - Tabs: one active pane in a host layout (the tab bar stays in the toolbar).
  - Grid: all panes in nested `QSplitter`s.
  - Overlay: an `OverlayView`.
  - Placeholder when no board is connected.

`MainWindow` puts `view_area` in the splitter instead of a raw trend. It keeps
`self.trend` as the active board's trend for the existing numeric/format code but
no longer reparents it on every tab switch.

### D2. Grid layout and drag handles

`columns = configured or max(1, ceil(sqrt(n)))`, `rows = ceil(n / columns)`.
Build a vertical `QSplitter` whose children are horizontal `QSplitter`s, one per
row, each filled with panes (empty cells use a spacer widget). Both splitter
levels provide draggable dividers. Rebuild when boards are added/removed or the
column count changes. A single row uses its horizontal splitter directly.

This is O(N) and makes no assumption about two boards. Column choices 1..8 are
offered; Auto covers larger fleets.

### D3. Overlay

`OverlayView` holds a `pyqtgraph` plot, a channel combo and a legend. For each
connected board it reads that board's `TrendBuffer` (already updated by the
receive path), finds the selected canonical channel by name, and plots the
channel in a board-specific colour and dash pattern. Boards missing the channel
are skipped. The selector is populated from the active board's `HELLO` names and
retains its choice when possible.

The X axis per board is its own capture-relative time (`TrendBuffer.times`),
which starts at that board's first block. The view shows a short note that boards
are not sample-aligned until shared-clock. Y is fixed 0-4095, as in the trend.

### D4. Active board and redraw

Clicking a pane header calls `MainWindow._select_board(board)`, which updates the
channel list, values, console and status. In Tabs the active pane is shown; in
Grid the pane is highlighted but all panes stay visible. `_tick` asks the view
area to redraw every visible trend and the overlay instead of only the active
trend.

### D5. Persistence and N-board scaling

Add `AppConfig.view_mode` (`tabs`, `grid`, `overlay`), `grid_columns` (`0` =
auto) and `overlay_channel`. The View → Layout menu uses an exclusive action
group; **Grid columns** offers Auto and 1-8. The overlay combo updates
`overlay_channel`. All three persist on close. No list of boards is hard-coded;
adding a board adds one pane, removing it removes the pane.

### D6. Performance

Grid redraws every visible pane; each pane is the same widget that already draws
17 curves. Overlay draws one curve per board. The existing 200 ms UI timer and
per-pixel downsampling are retained. Tabs redraws only the active pane, so a
large fleet can stay in Tabs unless comparison is needed.

## Risks / Trade-offs

- **Overlay is not time-aligned** → the view says so; shared-clock will replace
  the per-board origin with a common tick.
- **Many panes can be CPU-heavy** → Tabs remains available; grid redraws only
  visible panes.
- **Dock width vs grid** → the channel/value docks stay shared; pane headers carry
  the board identity.
- **Config from older versions** → defaults are Tabs, Auto, first channel.
- **Panes must survive layout changes** → `BoardViewArea` detaches widgets before
  rebuilding and keeps them owned by their `BoardSession`.

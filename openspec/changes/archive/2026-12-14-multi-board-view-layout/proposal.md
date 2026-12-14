# Proposal

## Why

The tab model shows one board's trend at a time. Comparing two boards means
switching tabs, and there is no way to see them side by side or overlaid. The
fleet is expected to grow beyond two boards, so the view must scale with N.

## What Changes

- Add **View → Layout** with three modes:
  - **Tabs** — today's one-board-at-a-time view.
  - **Grid** — one pane per board, side by side in an auto or operator-chosen
    1..N column grid. Row and column dividers are draggable. Scales to any board
    count.
  - **Overlay** — one selected channel from every board in one plot, with a
    per-board colour/line style and legend.
- The active pane (click its header or its tab) drives the channel list and value
  panel. All panes keep updating in the background.
- Grid columns, layout mode and overlay channel persist across restarts.
- The overlay uses each board's own start time until the shared clock lands and
  says so in the view; side-by-side remains the sample-honest comparison.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-host-app`: adds selectable multi-board layouts and an overlay comparison
  mode; the existing per-board view/session behavior is unchanged.

## Impact

- Host GUI: new `gui/views.py` (board pane, view area, overlay), `main_window.py`
  menu and active-board wiring, `gui/config.py`, tests.
- Docs and screenshot: `HOST_APP.md`, `host-app.png`.
- No firmware, protocol, recorder or session changes.

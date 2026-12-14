# Tasks

## 1. View area

- [x] 1.1 Add `BoardPane` and `BoardViewArea` in `gui/views.py`; replace the raw trend slot with the view area, keep `self.trend` as the active trend, and remove the single-trend swap/replay from `_select_board`; verify the existing GUI tests pass
- [x] 1.2 Redraw all visible panes from `_tick` and keep the active board driving channels/values/console; verify a two-board tab switch still works

## 2. Grid

- [x] 2.1 Implement the nested-splitter grid with Auto and 1..8 columns, pane headers and active highlighting; verify two boards side by side and a five-board layout test using `BoardViewArea` shape calculation
- [x] 2.2 Add View → Layout (Tabs/Grid/Overlay), Grid columns, active-pane clicks and persistence in `AppConfig`; verify mode and columns survive a config round trip

## 3. Overlay

- [x] 3.1 Implement `OverlayView` with one selected channel across boards, board colours/dashes, legend, channel selector and the not-sample-aligned note; verify two simulated boards produce two curves and a channel change updates both
- [x] 3.2 Persist the overlay channel, populate the selector from the active board and skip boards lacking it; verify with a board whose channel list differs

## 4. Docs and bench

- [x] 4.1 Update `docs/HOST_APP.md` and regenerate the screenshot for Layout/Grid/Overlay; verify the image shows the layout menu or a grid
- [x] 4.2 Bench `.50` and `.51` in Grid and Overlay: both live, active pane switches the docks, overlay A2 shows both boards; verify no acquisition/recording impact
- [x] 4.3 Verify three-board scaling with simulators (grid shape/columns) without changing the production two-board path

## Workflow follow-up

- Archive the change and sync the public repository.

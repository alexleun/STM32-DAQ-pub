# Design

## Context

The live trend path is: UDP receiver thread decodes `SampleBlock`s, emits a
PySide6 signal, the main window appends values into a per-board `TrendBuffer`
(17 channels x 50,000 frames float32), and a 200 ms GUI timer calls
`TrendWidget.redraw()`, which calls `ordered()` and `curve.setData()` for each
curve. Baseline instrumentation at 200 ms showed `ordered()` ~0.6 ms once wrapped,
`setData()` 15-17 ms total, `redraw()` 27-31 ms, STATUS+DIO polling only
2.5-2.9 ms per 2 s slot, and block callback duration ~0.1 ms at 250/500 Hz.
The GUI could only paint about 4 fps regardless of timer interval and one core
was saturated.

## Goals / Non-Goals

**Goals:**

- Cut render work per frame without losing samples or transients.
- Keep the full-rate display buffer and existing receiver thread / Qt signal /
  persistent pyqtgraph curve / NumPy float32 ring architecture.
- Preserve every received block and its order when batching handoff.
- Provide repeatable before/after measurements and regression tests.

**Non-Goals:**

- Protocol, firmware, recording format, or timeline monitor changes.
- Moving STATUS/DIO polling off the GUI thread (not the measured bottleneck).
- Changing default refresh interval or adding a user-facing settings UI.
- Supporting more than the existing 50,000-frame display history.

## Decisions

### Mirrored ring for no-copy ordered views

`TrendBuffer` allocates `2 * capacity` elements and writes each append into both
the primary and mirrored half. `ordered()` always slices one contiguous range of
length `count`. Cost: about +3.8 MB per board for 17 channels x 50,000 frames
(times doubled as well). Benefit: `ordered()` drops from ~0.6 ms mean (max ~2 ms)
to ~0.01 ms and never allocates a copy on redraw. Per-channel rows remain
contiguous, although the 2D view has a doubled row stride; `peak_downsample`
handles that view directly.

### Peak downsampling to plot width

Each redraw clips to the visible 5 s window and calls `peak_downsample(times,
values, target)` where `target = max(600, min(1400, plot_width))`. Buckets use
`step = ceil(count / (target // 2))`; each bucket emits min and max with their
original sample timestamps in chronological order, plus a tail bucket. This
preserves narrow spikes while capping plotted points near one per pixel. The
helper returns copied display arrays only, never mutates the ring. A short
history (`count <= target`) returns all points as copies so callers cannot mutate
the ring through display data.

### Skip redundant and hidden work

`TrendBuffer.version` increments on every append. `TrendWidget` stores
`_drawn_version` and `_needs_redraw`; a redraw with no new data and no visibility
change returns immediately. Hidden curves are cleared once (only if currently
drawn) and skipped in redraws until shown, when a redraw is requested. The
overlay view caches `(channel, width, board_versions)` and uses the same
downsampler.

### 10 ms batched block delivery

Receiver callbacks still increment received metrics and enqueue `(board, block,
enqueue_time)` to a small daemon `_BlockBatcher`. Every 10 ms it drains the
queue into one list and emits one PySide6 signal; the Qt handler appends every
block in order, records batch callback duration, processed count, and
per-block latency. The receiver thread is never blocked on Qt and no sample is
dropped for an active board. Stop/disconnect clears pending UI handoff items
after the client is closed. Measured callback rate drops from 250-500 Hz to
52-62 Hz; this was kept because post-render measurements showed two-board
handoff pressure remained meaningful.

### Instrumentation

`stm32daq.gui.perf` provides dependency-free `TimingStat`, `RateMeter`,
`TrendMetrics`, and `GuiMetrics`. Timing uses `perf_counter`/`monotonic` around
existing paths and is always on; overhead is a few clock reads per redraw or
tick rather than per sample. The
benchmark script isolates config/capture locks in a temp directory and reports
process CPU as a percentage of one core. `MainWindow` gained optional
`refresh_ms`, `set_refresh_interval()`, `reset_performance_metrics()`, and
`perf_snapshot()`; defaults remain unchanged.

## Risks / Trade-offs

- Extra host RAM (~3.8 MB per board) for mirrored ring storage.
- At 50/100 ms refresh the UI intentionally renders more often and can saturate
  one core (~105%) with 17 curves; 200 ms default is the recommended live view.
- Batching adds up to ~10 ms average handoff latency but saves more event-loop
  overhead, especially with two boards.
- `ordered()` view aliases the ring; callers must consume synchronously (current
  redraw/downsample/overlay paths do). Tests assert no-copy view behavior.

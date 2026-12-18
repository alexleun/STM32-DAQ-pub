# Proposal

## Why

With one or two DAQ boards streaming 17 channels at 10 kHz each, the PySide6 GUI
saturates one CPU core (~103-106% of one core) and delivers blocks roughly
250-380 ms after receipt. The visible refresh stalls near 4 fps even when the
timer requests 5, 10, or 20 fps because each redraw copies the full 50,000-frame
ring after it wraps and calls `setData()` with up to 50,000 points for every
curve. The control path and block handoff are not the primary bottleneck, but a
second board doubles block callback pressure on the Qt event loop.

## What Changes

- Add always-on lightweight GUI timing/rate metrics covering actual refresh,
  `TrendBuffer.ordered()`, per-channel and total `setData()`, `TrendWidget.redraw()`,
  STATUS/DIO polling time, block callback rate/backlog/latency, and a benchmark
  script for one or two real boards at 200/100/50 ms refresh.
- Eliminate the full-buffer copy after ring wrap by mirroring the ring backing
  storage (doubling host RAM for the trend buffer only) and return views from
  `ordered()`.
- Reduce plotted points per curve with peak-preserving min/max downsampling over
  the visible 5 s window to roughly plot pixel width, keeping actual sample
  timestamps and the full-resolution ring buffer intact.
- Skip redundant redraws and hidden-channel `setData()` calls; apply the same
  downsampling/caching to the overlay view.
- Batch block delivery from the UDP receiver callback to the Qt thread on a
  10 ms cadence while preserving every block in order.
- Add regression tests and document the before/after measurements in
  `docs/GUI_PERFORMANCE.md`.

Non-goals: Protocol v6 wire changes, firmware changes, recording/CSV/meta.json
format changes, timeline-integrity monitoring changes, moving STATUS/DIO
polling to a worker (measured as not bottleneck), or changing the default
200 ms refresh interval or existing host GUI architecture.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-host-app`: live trend buffering/downsampling/redraw behavior, batched
  block delivery guarantees, and performance instrumentation/benchmarking.

## Impact

- Host GUI: `host/stm32daq/gui/perf.py`, `trend.py`, `views.py`,
  `main_window.py`.
- Host benchmark/tests: `host/scripts/bench_gui_perf.py`,
  `host/tests/test_gui_perf.py`, `host/tests/test_gui_trend.py`.
- Docs: `docs/GUI_PERFORMANCE.md`, `docs/HOST_APP.md`, `AGENTS.md`.
- No firmware, protocol, capture format, recording, or timeline logic changes.

# Tasks

## 1. Measure baseline

- [x] 1.1 Add always-on GUI performance metrics (`perf.py`, `TrendWidget`, `MainWindow`) and a real-board benchmark script for one/two boards at 200/100/50 ms refresh; capture baseline JSON for the full matrix and Windows spot checks

  Done: added `host/stm32daq/gui/perf.py`, instrumentation in `trend.py`/`main_window.py`, and `host/scripts/bench_gui_perf.py`. Baseline offscreen 200 ms 1 board: 102.7% of one core, 4.31 fps, redraw 27.18 ms, setData 15.60 ms, ordered 0.686 ms, block latency 293.9 ms mean, callback 259 Hz. Two-board 200 ms: 105.6% CPU, 3.44 fps, redraw 31.22 ms, latency 366.4 ms mean, backlog max 182. Polling was 2.5-2.9 ms per 2 s slot; not the bottleneck.

## 2. Optimize rendering and handoff

- [x] 2.1 Make `TrendBuffer` wrap-safe without full-buffer copies while keeping every sample in the ring; add peak-preserving plot-width downsampling and skip unchanged/hidden `setData()` calls in trend and overlay views

  Done: doubled mirrored ring backing; `ordered()` returns views (mean 0.01 ms). Added `peak_downsample` (bucket min/max with original timestamps, target 600-1400 points over the visible 5 s). Redraw skips unchanged buffer versions, clears hidden curves once, skips hidden curves on redraw; overlay caches state and downsamples too.

- [x] 2.2 Batch receiver-thread block delivery to the Qt thread at 10 ms while preserving every block in order, and record GUI callback rate/backlog/latency

  Done: added `_BlockBatcher` and `_on_blocks_gui`; 250/500 Hz callbacks become ~52-62 Hz batches with every block appended in order. The receiver thread and recording/timeline paths are unchanged.

## 3. Verify and document

- [x] 3.1 Add regression tests for wrap/no-copy ordering, peak downsampling, full-buffer retention, hidden/redundant setData skipping, batched delivery preserving every block, and metrics/refresh snapshots

  Done: expanded `host/tests/test_gui_trend.py` and `host/tests/test_gui_perf.py`; targeted GUI suites pass.

- [x] 3.2 Re-run the one/two-board 200/100/50 ms matrix and Windows spot checks after optimization; record methodology and before/after results in `docs/GUI_PERFORMANCE.md` and link from `docs/HOST_APP.md`

  Done: final offscreen matrix: 200 ms 1 board 53.1% CPU / 4.92 fps / 22.0 ms latency, 2 boards 66.8% / 4.92 fps / 30.3 ms; Windows 200 ms 1 board 104.5% -> 59.1% CPU, 2 boards 104.9% -> 79.7% CPU; 50/100 ms sustain 9-16 fps at higher CPU as expected. Documented in `docs/GUI_PERFORMANCE.md`.

- [x] 3.3 Run the full host test suite and OpenSpec validation, then archive this change and update the main spec

  Done: `python -m pytest host\tests` and `openspec validate` completed; change archived to update `openspec/specs/daq-host-app/spec.md`.

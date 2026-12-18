from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF
from support import make_block

from stm32daq.gui.trend import TrendBuffer, TrendWidget, peak_downsample


def feed(trend: TrendWidget, blocks: int, start: float = 0.0) -> None:
    for index in range(blocks):
        block = make_block(sequence=index, timestamp_ms=int((start + index * 0.004) * 1000))
        trend.append_block(start + index * 0.004, block)


def test_seventeen_curves_and_buffer(qapp) -> None:
    trend = TrendWidget()
    names = [f"A{index}" for index in range(15)] + ["VREF", "TEMP"]
    trend.configure(names, capacity=20_000)
    assert trend.curve_count == 17

    feed(trend, 500)  # 20 000 frames = 2 s
    trend.redraw()

    assert trend.buffer is not None
    assert trend.buffer.count == 20_000
    times, values = trend.buffer.ordered()
    assert times.size == 20_000
    assert values.shape == (17, 20_000)


def test_hidden_channel_is_not_drawn(qapp) -> None:
    trend = TrendWidget()
    trend.configure([f"A{index}" for index in range(17)])
    feed(trend, 10)

    trend.set_visible(3, False)
    trend.redraw()
    assert not trend.is_visible(3)
    x, _ = trend._curves[3].getData()
    assert x is None or len(x) == 0

    trend.set_visible(3, True)
    trend.redraw()
    x, _ = trend._curves[3].getData()
    assert x is not None and len(x) > 0


def test_pause_stops_redraw(qapp) -> None:
    trend = TrendWidget()
    trend.configure([f"A{index}" for index in range(17)])
    feed(trend, 50)
    trend.set_paused(True)
    trend.redraw()
    x, _ = trend._curves[0].getData()
    assert x is None or len(x) == 0  # never drawn while paused
    trend.set_paused(False)
    trend.redraw()
    x, _ = trend._curves[0].getData()
    assert x is not None and len(x) > 0


def test_ring_wrap_ordered_is_contiguous_without_copy() -> None:
    buffer = TrendBuffer(channels=2, capacity=8)
    buffer.append(
        0.0,
        0.1,
        np.array([[index, index + 100] for index in range(5)], dtype=np.float32),
    )
    buffer.append(
        0.5,
        0.1,
        np.array([[index + 10, index + 110] for index in range(5)], dtype=np.float32),
    )
    assert buffer.count == 8
    assert buffer.version == 2

    times, values = buffer.ordered()
    assert np.allclose(times, [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    assert values[0].tolist() == [2, 3, 4, 10, 11, 12, 13, 14]
    assert values[1].tolist() == [102, 103, 104, 110, 111, 112, 113, 114]
    assert times.flags.c_contiguous
    assert values[0].flags.c_contiguous
    assert values[1].flags.c_contiguous
    assert np.shares_memory(times, buffer.times)
    assert np.shares_memory(values, buffer.values)


def test_peak_downsample_preserves_extrema_and_actual_timestamps() -> None:
    rng = np.random.default_rng(4)
    times = np.arange(4000, dtype=np.float64) * 0.001
    values = rng.normal(size=(2, 4000)).astype(np.float32)
    values[0, 1234] = 99.0
    values[1, 3210] = -42.0

    x, y = peak_downsample(times, values, 400)

    assert x.shape == y.shape
    assert x.shape[0] == 2
    assert 0 < x.shape[1] <= 402
    assert np.all(np.diff(x, axis=1) >= 0)
    for row in range(2):
        high = int(values[row].argmax())
        low = int(values[row].argmin())
        assert values[row, high] in y[row]
        assert values[row, low] in y[row]
        assert times[high] in x[row]
        assert times[low] in x[row]
    assert 99.0 in y[0] and 1.234 in x[0]
    assert -42.0 in y[1] and 3.21 in x[1]


def test_peak_downsample_short_history_returns_full_copy() -> None:
    times = np.arange(10, dtype=np.float64)
    values = np.arange(20, dtype=np.float32).reshape(2, 10)

    x, y = peak_downsample(times, values, 100)

    assert x.shape == (2, 10)
    assert y.shape == (2, 10)
    assert np.array_equal(y, values)
    assert np.array_equal(x[0], times)
    assert np.array_equal(x[1], times)
    assert not np.shares_memory(y, values)


def test_trend_keeps_full_buffer_but_draws_downsampled_peaks(qapp) -> None:
    trend = TrendWidget()
    names = ["A0", "A1"]
    trend.configure(names, capacity=5000)
    for index in range(100):
        block = make_block(sequence=index, timestamp_ms=index * 4, channels=2)
        trend.append_block(index * 0.004, block)
    trend.redraw()

    assert trend.buffer is not None
    assert trend.buffer.count == 4000
    times, values = trend.buffer.ordered()
    assert times.size == 4000
    for index, curve in enumerate(trend._curves):
        x, y = curve.getData()
        assert x is not None and y is not None
        assert 0 < len(x) < times.size
        assert y.min() == values[index].min()
        assert y.max() == values[index].max()

    trend.set_visible(1, False)
    hidden_x, _ = trend._curves[1].getData()
    assert hidden_x is None or len(hidden_x) == 0
    trend.metrics.reset()
    trend.redraw()  # unchanged buffer and state: no work at all
    snapshot = trend.metrics.snapshot()
    assert snapshot["ordered"]["count"] == 0
    assert snapshot["redraw"]["count"] == 0
    assert snapshot["set_data_total"]["count"] == 0

    trend.append_block(1.0, make_block(sequence=100, timestamp_ms=400, channels=2))
    trend.redraw()
    snapshot = trend.metrics.snapshot()
    assert snapshot["redraw"]["count"] == 1
    assert snapshot["set_data_total"]["count"] == 1
    assert [entry["count"] for entry in snapshot["set_data_channels"]] == [1, 0]
    assert trend.buffer.count == 4040


def test_manual_blank_view_resumes_follow(qapp) -> None:
    trend = TrendWidget(window_s=0.1)
    trend.configure(["A0"], capacity=500)
    for index in range(50):
        trend.append_block(
            index * 0.004,
            make_block(sequence=index, timestamp_ms=index * 4, channels=1),
        )
    trend.redraw()
    assert trend._follow

    trend._on_manual_range()
    trend.plot.setXRange(0.0, 0.04, padding=0)
    assert not trend._follow
    trend.append_block(0.2, make_block(sequence=50, timestamp_ms=200, channels=1))
    trend.redraw()  # fixed view is now older than the visible window
    assert trend._follow
    view_x = trend.plot.getViewBox().viewRange()[0]
    assert view_x[1] >= trend.buffer.latest_time - 1e-6

    # A manual view that still contains live samples stays put.
    trend._on_manual_range()
    latest = trend.buffer.latest_time
    trend.plot.setXRange(max(0.0, latest - 0.05), latest + 0.01, padding=0)
    trend.append_block(0.21, make_block(sequence=51, timestamp_ms=210, channels=1))
    trend.redraw()
    assert not trend._follow


def test_manual_view_outside_signal_y_range_restores_full_scale(qapp) -> None:
    trend = TrendWidget()
    trend.configure(["A0"], capacity=500)
    trend.append_block(0.0, make_block(sequence=0, timestamp_ms=0, frames=4, channels=1))
    trend.redraw()
    trend._on_manual_range()
    latest = trend.buffer.latest_time
    trend.plot.setXRange(max(0.0, latest - 0.1), latest + 0.01, padding=0)
    trend.plot.setYRange(3900, 4000, padding=0)
    trend.append_block(0.01, make_block(sequence=1, timestamp_ms=10, frames=4, channels=1))
    trend.redraw()
    view_y = trend.plot.getViewBox().viewRange()[1]
    assert view_y[0] == 0.0
    assert view_y[1] == 4095.0


def test_cursor_readout(qapp) -> None:
    trend = TrendWidget()
    trend.configure([f"A{index}" for index in range(17)])
    feed(trend, 250)
    trend.redraw()

    view = trend.plot.getViewBox()
    point = view.mapViewToScene(QPointF(0.5, 1000.0))
    trend._on_mouse_moved(point)

    assert "cursor:" in trend._cursor_label.text()
    assert "A0" in trend._cursor_label.text()

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF
from support import make_block

from stm32daq.gui.trend import TrendWidget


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

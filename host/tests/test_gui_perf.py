from __future__ import annotations

import threading
import time

from support import make_block

from stm32daq.gui.config import AppConfig
from stm32daq.gui.main_window import BoardSession, MainWindow, _BlockBatcher
from stm32daq.gui.perf import GuiMetrics, TrendMetrics
from stm32daq.gui.trend import TrendWidget


def test_trend_metrics_record_redraw_setdata_and_ordered(qapp) -> None:
    metrics = TrendMetrics()
    trend = TrendWidget(metrics=metrics)
    trend.configure(["A0", "A1"])
    for index in range(10):
        trend.append_block(index * 0.004, make_block(sequence=index, channels=2))
    trend.redraw()

    snapshot = metrics.snapshot()
    assert snapshot["ordered"]["count"] == 1
    assert snapshot["redraw"]["count"] == 1
    assert snapshot["set_data_total"]["count"] == 1
    assert snapshot["set_data_total"]["mean_ms"] > 0.0
    assert len(snapshot["set_data_channels"]) == 2
    assert [entry["name"] for entry in snapshot["set_data_channels"]] == ["A0", "A1"]
    assert all(entry["count"] == 1 for entry in snapshot["set_data_channels"])
    assert snapshot["redraw_rate"]["count"] == 1

    metrics.reset()
    reset = metrics.snapshot()
    assert reset["redraw"]["count"] == 0
    assert reset["set_data_channels"][0]["count"] == 0


def test_gui_metrics_block_backlog_latency_and_reset() -> None:
    metrics = GuiMetrics()
    t0 = time.monotonic()
    metrics.record_block_received(t0)
    metrics.record_block_received(t0 + 0.001)
    assert metrics.snapshot()["blocks"]["backlog"] == 2
    metrics.record_block_gui(enqueued_at=t0, duration_s=0.002, now=t0 + 0.005)
    metrics.record_block_gui(enqueued_at=t0 + 0.001, duration_s=0.001, now=t0 + 0.006)
    snapshot = metrics.snapshot()["blocks"]
    assert snapshot["received"] == 2
    assert snapshot["processed"] == 2
    assert snapshot["gui_calls"] == 2
    assert snapshot["backlog"] == 0
    assert snapshot["backlog_max"] == 2
    assert snapshot["latency"]["count"] == 2
    assert snapshot["latency"]["max_ms"] >= 4.9
    metrics.record_poll(0.003, 0.001, 0.002)
    window = metrics.snapshot()
    assert window["poll_status"]["count"] == 1
    assert window["poll_status_request"]["count"] == 1
    assert window["poll_dio_request"]["count"] == 1

    metrics.reset()
    empty = metrics.snapshot()
    assert empty["blocks"]["received"] == 0
    assert empty["blocks"]["backlog_max"] == 0
    assert empty["poll_status"]["count"] == 0


def test_window_exposes_refresh_interval_and_perf_snapshot(qapp) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1"),
        control_port=0,
        data_port=5011,
        refresh_ms=50,
    )
    try:
        assert window.refresh_ms == 50
        assert window._ui_timer.interval() == 50
        window.set_refresh_interval(100)
        assert window._ui_timer.interval() == 100
        snapshot = window.perf_snapshot()
        assert snapshot["refresh_ms"] == 100
        assert "refresh" in snapshot["window"]
        assert "blocks" in snapshot["window"]
        assert snapshot["trends"] == {}
    finally:
        window.close()


def test_block_batcher_preserves_every_item_in_order() -> None:
    received: list[int] = []
    done = threading.Event()
    emit_calls = 0

    def emit(batch) -> None:
        nonlocal emit_calls
        emit_calls += 1
        received.extend(batch)
        if len(received) >= 120:
            done.set()

    batcher = _BlockBatcher(emit, interval_ms=10)
    try:
        for index in range(120):
            batcher.submit(index)
        assert done.wait(2.0)
        assert received == list(range(120))
        assert emit_calls < 120
    finally:
        batcher.stop()
        batcher.submit(999)  # ignored after stop
        time.sleep(0.03)
    assert received == list(range(120))


def test_batched_gui_delivery_appends_every_block_and_measures_latency(qapp) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1"),
        control_port=0,
        data_port=5012,
    )
    trend = TrendWidget()
    trend.configure(["A0", "A1"])
    entry = BoardSession(
        board="127.0.0.1",
        control_port=0,
        data_port=5012,
        client=None,  # type: ignore[arg-type]
        session=None,  # type: ignore[arg-type]
        interpreter=None,  # type: ignore[arg-type]
        info=None,
        trend=trend,
    )
    window.boards["127.0.0.1"] = entry
    window.active_board = "127.0.0.1"
    try:
        t0 = window.metrics.record_block_received()
        t1 = window.metrics.record_block_received()
        batch = [
            ("127.0.0.1", make_block(sequence=1, timestamp_ms=1000, channels=2), t0),
            ("127.0.0.1", make_block(sequence=2, timestamp_ms=1004, channels=2), t1),
        ]
        window._on_blocks_gui(batch)

        assert trend.buffer is not None
        assert trend.buffer.count == 80
        assert entry.last_block is not None
        assert entry.last_block.sequence == 2
        assert window._last_block is entry.last_block
        blocks = window.metrics.snapshot()["blocks"]
        assert blocks["received"] == 2
        assert blocks["processed"] == 2
        assert blocks["backlog"] == 0
        assert blocks["gui_calls"] == 1
        assert blocks["callback"]["count"] == 1
        assert blocks["latency"]["count"] == 2
    finally:
        window.boards.clear()
        window.close()

"""Multi-board view layouts: Grid scaling and Overlay comparison."""
from __future__ import annotations

import time

import pytest
from PySide6.QtWidgets import QSplitter
from support import make_block

from stm32daq.gui.config import AppConfig, load
from stm32daq.gui.main_window import MainWindow
from stm32daq.gui.trend import TrendWidget
from stm32daq.gui.views import BoardViewArea, OverlayView
from stm32daq.sim import Simulator

BOARD_A = "127.0.0.1"
BOARD_B = "127.0.0.2"


def pump(app, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture()
def window(qapp, tmp_path):
    window = MainWindow(
        AppConfig(board=BOARD_A, capture_root=str(tmp_path)),
        control_port=0,
        data_port=5101,
    )
    yield window
    window.close()


@pytest.fixture()
def simulators():
    sim_a = Simulator(host="0.0.0.0", control_port=0).start()
    sim_b = Simulator(host="0.0.0.0", control_port=0).start()
    yield sim_a, sim_b
    sim_a.stop()
    sim_b.stop()


def connect_both(window: MainWindow, simulators) -> None:
    sim_a, sim_b = simulators
    assert window.connect_to(BOARD_A, control_port=sim_a.control_port, data_port=5101)
    assert window.connect_to(BOARD_B, control_port=sim_b.control_port, data_port=5102)


def test_grid_shape() -> None:
    assert BoardViewArea.grid_shape(0) == (0, 0)
    assert BoardViewArea.grid_shape(1) == (1, 1)
    assert BoardViewArea.grid_shape(2) == (1, 2)
    assert BoardViewArea.grid_shape(5) == (2, 3)
    assert BoardViewArea.grid_shape(5, 3) == (2, 3)
    assert BoardViewArea.grid_shape(6, 2) == (3, 2)
    assert BoardViewArea.grid_shape(10) == (3, 4)


def test_grid_scales_to_five_panes(qapp) -> None:
    area = BoardViewArea()
    for index in range(5):
        area.add_board(f"10.0.0.{index}", TrendWidget())
    area.set_mode("grid")
    area.set_columns(3)

    assert len(area.panes) == 5
    assert BoardViewArea.grid_shape(5, area.columns) == (2, 3)
    outer = area.host_layout.itemAt(0).widget()
    assert isinstance(outer, QSplitter)
    assert outer.count() == 2
    for row in range(outer.count()):
        assert isinstance(outer.widget(row), QSplitter)
    for pane in area.panes.values():
        assert not pane.isHidden()
        assert pane.header.isVisible() is False  # offscreen window, header shown
        assert not pane.header.isHidden()


def test_window_grid_and_overlay(window: MainWindow, simulators, qapp) -> None:
    connect_both(window, simulators)

    window._set_view_mode("grid")
    assert window.view_area.mode == "grid"
    assert not window.view_area.panes[BOARD_A].isHidden()
    assert not window.view_area.panes[BOARD_B].isHidden()
    assert not window.view_area.panes[BOARD_A].header.isHidden()

    window._set_grid_columns(2)
    assert window.config.grid_columns == 2

    window.view_area.panes[BOARD_A].header.clicked.emit()
    qapp.processEvents()
    assert window.active_board == BOARD_A

    window._set_view_mode("tabs")
    assert window.view_area.mode == "tabs"
    assert window.view_area.host_layout.itemAt(0).widget() is window.view_area.panes[BOARD_A]

    assert window.start_stream()
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.start_stream()
    pump(qapp, 0.6)

    window._set_view_mode("overlay")
    assert window.view_area.stack.currentWidget() is window.view_area.overlay
    pump(qapp, 0.6)
    overlay = window.view_area.overlay
    assert len(overlay._curves) == 2
    assert overlay.channel() == "A0"
    for curve in overlay._curves.values():
        times, _values = curve.getData()
        assert times is not None and len(times) > 0

    overlay.combo.setCurrentText("A2")
    pump(qapp, 0.5)
    assert overlay.channel() == "A2"
    assert window.config.overlay_channel == "A2"


def test_overlay_downsamples_and_skips_unchanged_updates(qapp) -> None:
    trend = TrendWidget()
    trend.configure(["A0", "A1"], capacity=5000)
    for index in range(100):
        trend.append_block(
            index * 0.004,
            make_block(sequence=index, timestamp_ms=index * 4, channels=2),
        )
    overlay = OverlayView()
    overlay.set_names(["A0", "A1"])
    overlay.resize(900, 500)
    boards = [("10.0.0.1", trend, ["A0", "A1"])]
    overlay.update_boards(boards)

    curve = overlay._curves["10.0.0.1"]
    x, y = curve.getData()
    assert x is not None and y is not None
    assert 0 < len(x) < trend.buffer.count
    _times, values = trend.buffer.ordered()
    assert y.min() == values[0].min()
    assert y.max() == values[0].max()

    calls: list[int] = []
    original = curve.setData

    def counting(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    curve.setData = counting
    overlay.update_boards(boards)
    assert calls == []

    trend.append_block(1.0, make_block(sequence=100, timestamp_ms=400, channels=2))
    overlay.update_boards(boards)
    assert len(calls) == 1


def test_layout_settings_persist(window: MainWindow, simulators, qapp) -> None:
    connect_both(window, simulators)
    window._set_view_mode("grid")
    window._set_grid_columns(2)
    window.view_area.overlay.combo.setCurrentText("A2")
    window.close()

    config = load()
    assert config.view_mode == "grid"
    assert config.grid_columns == 2
    assert config.overlay_channel == "A2"

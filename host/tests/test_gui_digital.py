from __future__ import annotations

import time
from dataclasses import replace

from stm32daq.gui.config import AppConfig
from stm32daq.gui.digital import DigitalPanel
from stm32daq.gui.main_window import MainWindow
from stm32daq.sim import Simulator

BOARD_A = "127.0.0.1"
BOARD_B = "127.0.0.2"


def pump(app, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)


def test_panel_formats_word() -> None:
    panel = DigitalPanel()
    panel.set_word(0x0105)
    assert panel.available
    assert panel.word_text() == "DIO 0x0105"
    assert panel.bit_text(0) == "D0 1"
    assert panel.bit_text(1) == "D1 0"
    assert panel.bit_text(2) == "D2 1"
    assert panel.bit_text(8) == "D8 1"
    panel.set_unavailable()
    assert not panel.available
    assert "unavailable" in panel.message_text()


def test_demo_mode_updates_digital_panel(qapp, tmp_path) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5350,
    )
    try:
        assert window.start_demo()
        assert window.start_stream()
        pump(qapp, 0.4)
        assert window.digital.available
        window.simulator.set_dio_inputs(0x0101, 0x0101)
        pump(qapp, 0.6)
        assert window.digital.word_text() == "DIO 0x0101"
        assert window.digital.bit_text(0) == "D0 1"
        assert window.digital.bit_text(8) == "D8 1"
        assert window.digital.bit_text(1) == "D1 0"
    finally:
        window.close()


def test_panel_follows_board_switch(qapp, tmp_path) -> None:
    sim_a = Simulator(host="0.0.0.0", control_port=0).start()
    sim_b = Simulator(host="0.0.0.0", control_port=0).start()
    sim_a.set_dio_inputs(0x0001, 0x0001)
    sim_b.set_dio_inputs(0x0002, 0x0002)
    window = MainWindow(
        AppConfig(board=BOARD_A, capture_root=str(tmp_path)),
        control_port=0,
        data_port=5351,
    )
    try:
        assert window.connect_to(BOARD_A, control_port=sim_a.control_port, data_port=5351)
        assert window.connect_to(BOARD_B, control_port=sim_b.control_port, data_port=5352)
        assert window.active_board == BOARD_B
        assert window.start_stream()
        window.tabs.setCurrentIndex(0)
        qapp.processEvents()
        assert window.start_stream()
        pump(qapp, 0.5)

        window.tabs.setCurrentIndex(1)
        qapp.processEvents()
        pump(qapp, 0.3)
        assert window.digital.word_text() == "DIO 0x0002"

        window.tabs.setCurrentIndex(0)
        qapp.processEvents()
        pump(qapp, 0.3)
        assert window.digital.word_text() == "DIO 0x0001"
    finally:
        window.close()
        sim_a.stop()
        sim_b.stop()


def test_legacy_stream_shows_unavailable(qapp, tmp_path) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5353,
    )
    try:
        assert window.start_demo()
        entry = window.boards[window.active_board]
        entry.info = replace(entry.info, proto=5)
        window._update_digital_panel()
        assert not window.digital.available
        assert "unavailable" in window.digital.message_text()
    finally:
        window.close()


def test_digital_dock_restore_and_recording_unaffected(qapp, tmp_path) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5354,
    )
    try:
        assert window.start_demo()
        window.show()
        qapp.processEvents()
        window.digital_dock.close()
        qapp.processEvents()
        assert window.digital_dock.isHidden()
        window.digital_dock.toggleViewAction().trigger()
        qapp.processEvents()
        assert not window.digital_dock.isHidden()

        assert window.start_recording("digital-dock")
        pump(qapp, 0.3)
        window.digital_dock.close()
        pump(qapp, 0.3)
        summary = window._stop_recording()
        assert summary["counts"]["blocks"] > 0
    finally:
        window.close()

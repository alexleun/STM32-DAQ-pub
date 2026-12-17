"""Two boards in one window: tabs, independent streams, captures and disconnects."""
from __future__ import annotations

import csv
import json
import time

import pytest
from PySide6.QtCore import Qt

from stm32daq.gui.config import AppConfig
from stm32daq.gui.main_window import MainWindow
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
    # Bind on all loopback addresses so 127.0.0.1 and 127.0.0.2 reach their own
    # control plane, mimicking two boards on the same LAN.
    sim_a = Simulator(host="0.0.0.0", control_port=0).start()
    sim_b = Simulator(host="0.0.0.0", control_port=0).start()
    yield sim_a, sim_b
    sim_a.stop()
    sim_b.stop()


def connect_both(window: MainWindow, simulators) -> bool:
    sim_a, sim_b = simulators
    first = window.connect_to(BOARD_A, control_port=sim_a.control_port, data_port=5101)
    second = window.connect_to(BOARD_B, control_port=sim_b.control_port, data_port=5102)
    return first and second


def test_two_boards_get_tabs_and_stream_independently(
    window: MainWindow, simulators, qapp
) -> None:
    assert connect_both(window, simulators)

    assert window.tabs.count() == 2
    assert window.active_board == BOARD_B
    assert window.boards[BOARD_A].data_port == 5101
    assert window.boards[BOARD_B].data_port == 5102

    assert window.start_stream()
    pump(qapp, 0.8)

    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    assert window.active_board == BOARD_A
    assert window.start_stream()
    pump(qapp, 0.8)

    assert window.boards[BOARD_A].client.snapshot().packets > 0
    assert window.boards[BOARD_B].client.snapshot().packets > 0
    assert window._last_block is not None

    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.active_board == BOARD_B
    # Switching back replays the recent blocks instead of an empty plot.
    assert window._last_block is not None


def test_two_boards_record_independent_sessions(
    window: MainWindow, simulators, qapp
) -> None:
    assert connect_both(window, simulators)
    assert window.start_stream()
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    assert window.start_stream()
    pump(qapp, 0.4)

    assert window.start_recording("board-a")
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.start_recording("board-b")
    pump(qapp, 1.2)

    folder_a = window.boards[BOARD_A].session.folder
    folder_b = window.boards[BOARD_B].session.folder
    assert folder_a is not None and folder_b is not None
    assert folder_a != folder_b

    window._stop_recording()
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    window._stop_recording()

    meta_a = json.loads((folder_a / "meta.json").read_text(encoding="utf-8"))
    meta_b = json.loads((folder_b / "meta.json").read_text(encoding="utf-8"))
    assert meta_a["board"]["address"] == BOARD_A
    assert meta_b["board"]["address"] == BOARD_B
    assert meta_a["run"]["name"] == "board-a"
    assert meta_b["run"]["name"] == "board-b"
    assert meta_a["status"] == "complete"
    assert meta_b["status"] == "complete"


def test_boards_keep_independent_view_and_log(
    window: MainWindow, simulators, qapp
) -> None:
    assert connect_both(window, simulators)
    names_a = list(window.boards[BOARD_A].info.names)
    names_b = list(window.boards[BOARD_B].info.names)

    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    window.channels.item(0, 0).setCheckState(Qt.Unchecked)  # A0 not viewed on A
    window.channels.item(1, 1).setCheckState(Qt.Unchecked)  # A1 not logged on A
    assert not window.channels.is_visible(0)
    assert not window.numeric.is_visible(0)
    assert not window.channels.is_logged(1)

    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.channels.is_visible(0)
    assert window.channels.is_logged(1)
    window.channels.item(2, 0).setCheckState(Qt.Unchecked)  # A2 not viewed on B
    window.channels.item(3, 1).setCheckState(Qt.Unchecked)  # A3 not logged on B

    assert window.config.board_channels[BOARD_A] == {
        "visible": {"A0": False},
        "log": {"A1": False},
    }
    assert window.config.board_channels[BOARD_B] == {
        "visible": {"A2": False},
        "log": {"A3": False},
    }

    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    assert not window.channels.is_visible(0)
    assert not window.channels.is_logged(1)
    assert window.channels.is_visible(2)
    assert window.channels.is_logged(3)

    assert window.start_stream()
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.start_stream()
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    assert window.start_recording("selected-a")
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.start_recording("selected-b")
    pump(qapp, 0.8)

    folder_a = window.boards[BOARD_A].session.folder
    folder_b = window.boards[BOARD_B].session.folder
    window._stop_recording()
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    window._stop_recording()

    with open(folder_a / "data.csv", encoding="utf-8", newline="") as handle:
        header_a = next(csv.reader(handle))
    with open(folder_b / "data.csv", encoding="utf-8", newline="") as handle:
        header_b = next(csv.reader(handle))
    assert header_a == ["time_s", "sequence", "frame", "tick", *[n for n in names_a if n != "A1"], "DIO"]
    assert header_b == ["time_s", "sequence", "frame", "tick", *[n for n in names_b if n != "A3"], "DIO"]

    meta_a = json.loads((folder_a / "meta.json").read_text(encoding="utf-8"))
    meta_b = json.loads((folder_b / "meta.json").read_text(encoding="utf-8"))
    assert [c["name"] for c in meta_a["channels"] if c["logged"]] == [
        n for n in names_a if n != "A1"
    ]
    assert [c["name"] for c in meta_b["channels"] if c["logged"]] == [
        n for n in names_b if n != "A3"
    ]


def test_disconnecting_one_board_leaves_the_other_running(
    window: MainWindow, simulators, qapp
) -> None:
    assert connect_both(window, simulators)
    assert window.start_stream()
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    assert window.start_stream()
    pump(qapp, 0.6)

    assert window.disconnect_board(BOARD_A)

    assert window.tabs.count() == 1
    assert BOARD_A not in window.boards
    assert window.active_board == BOARD_B

    before = window.boards[BOARD_B].client.snapshot().packets
    pump(qapp, 0.6)
    after = window.boards[BOARD_B].client.snapshot().packets
    assert after > before
    assert window.boards[BOARD_B].client.snapshot().invalid == 0

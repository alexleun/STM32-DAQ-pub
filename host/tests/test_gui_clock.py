"""Clock menu: roles, arming and the clock-fault warning in the window."""
from __future__ import annotations

import time

import pytest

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
        data_port=5401,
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
    assert window.connect_to(BOARD_A, control_port=sim_a.control_port, data_port=5401)
    assert window.connect_to(BOARD_B, control_port=sim_b.control_port, data_port=5402)


def test_roles_and_arm_show_offsets(window: MainWindow, simulators, qapp) -> None:
    connect_both(window, simulators)

    # The second connection leaves board B active.
    assert window.active_board == BOARD_B
    window._set_clock_role("master")
    assert window.boards[BOARD_B].clock_role == "master"

    window.tabs.setCurrentIndex(0)
    qapp.processEvents()
    assert window.active_board == BOARD_A
    window._set_clock_role("slave")
    assert window.boards[BOARD_A].clock_role == "slave"

    assert window.start_stream()
    window.tabs.setCurrentIndex(1)
    qapp.processEvents()
    assert window.start_stream()
    pump(qapp, 0.5)

    assert window.arm_sync()
    pump(qapp, 0.8)
    assert window._arm_state is None

    master = window.boards[BOARD_B]
    slave = window.boards[BOARD_A]
    assert master.clock_armed and slave.clock_armed
    assert master.clock_offset == 0
    assert slave.clock_offset is not None
    assert slave.clock_master == BOARD_B
    assert "offset=" in window._labels["offset"].text()
    assert "clock=master" in window._labels["clock"].text()


def test_clock_fault_is_flagged(window: MainWindow, simulators, qapp) -> None:
    connect_both(window, simulators)
    window.tabs.setCurrentIndex(0)
    qapp.processEvents()

    original = window.boards[BOARD_A].client.status

    def faulted() -> dict[str, str]:
        return {
            "link": "up",
            "stream": "on",
            "skip": "0",
            "clock": "slave",
            "tick": "42",
            "fault": "sync-clock",
        }

    window.boards[BOARD_A].client.status = faulted  # type: ignore[method-assign]
    try:
        window._poll_status()
        qapp.processEvents()
        assert "c0392b" in window._labels["clock"].styleSheet()
        assert window.tabs.tabText(0).endswith("!")
        assert BOARD_A in window._clock_warned
    finally:
        window.boards[BOARD_A].client.status = original  # type: ignore[method-assign]

    window._poll_status()
    qapp.processEvents()
    assert window._labels["clock"].styleSheet() == ""
    assert not window.tabs.tabText(0).endswith("!")


def test_demo_mode_accepts_a_role(window: MainWindow, qapp) -> None:
    assert window.start_demo()
    assert window.client is not None
    window._set_clock_role("master")
    pump(qapp, 0.2)
    assert window.boards[window.active_board].clock_role == "master"
    assert window._role_actions["master"].isChecked()

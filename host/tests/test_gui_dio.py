from __future__ import annotations

import re

from stm32daq.client import DaqError
from stm32daq.gui.config import AppConfig
from stm32daq.gui.dio import DioDialog, parse_dio_status
from stm32daq.gui.main_window import MainWindow
from stm32daq.sim import Simulator

BOARD_A = "127.0.0.1"
BOARD_B = "127.0.0.2"


class FakeBoard:
    def __init__(self) -> None:
        self.dir = 0
        self.out = 0
        self.pull = "down"
        self.ext_mask = 0
        self.ext_value = 0
        self.calls: list[str] = []
        self.reject: set[str] = set()

    def pins(self) -> int:
        pins = 0
        for bit in range(16):
            mask = 1 << bit
            if self.dir & mask:
                if self.out & mask:
                    pins |= mask
            elif self.ext_mask & mask:
                if self.ext_value & mask:
                    pins |= mask
            elif self.pull == "up":
                pins |= mask
        return pins

    def status(self) -> str:
        return (
            f"DIO dir={self.dir:04x} out={self.out:04x} "
            f"in={self.pins():04x} pull={self.pull}"
        )

    @staticmethod
    def _mask(text: str) -> int | None:
        if not re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{1,4}", text):
            return None
        return int(text, 16)

    def __call__(self, command: str) -> str:
        command = command.strip()
        self.calls.append(command)
        if command == "status":
            return self.status()
        if command == "read":
            return f"DIO in={self.pins():04x}"
        if command == "reset":
            self.dir = 0
            self.out = 0
            self.pull = "down"
            return "OK " + self.status()
        parts = command.split()
        if len(parts) != 2:
            return "ERR DIO"
        action, argument = parts[0].lower(), parts[1]
        if action in self.reject:
            return "ERR DIO"
        if action in ("dir", "out", "set", "clr"):
            mask = self._mask(argument)
            if mask is None:
                return "ERR DIO"
            if action == "dir":
                self.dir = mask
            elif action == "out":
                self.out = mask
            elif action == "set":
                self.out |= mask
            else:
                self.out &= (~mask) & 0xFFFF
        elif action == "pull":
            mode = argument.lower()
            if mode not in ("down", "up", "none"):
                return "ERR DIO"
            self.pull = mode
        else:
            return "ERR DIO"
        return "OK " + self.status()


def test_parse_status() -> None:
    fields = parse_dio_status("OK DIO dir=0001 out=0003 in=0003 pull=up")
    assert fields == {"dir": "0001", "out": "0003", "in": "0003", "pull": "up"}


def test_dialog_loads_and_applies(qapp) -> None:
    board = FakeBoard()
    dialog = DioDialog(board)
    assert dialog.state() == {"dir": 0, "out": 0, "pins": 0, "pull": "down"}
    assert board.calls == ["status"]

    dialog.direction[0].setCurrentIndex(1)
    dialog.output[0].setChecked(True)
    assert dialog.commands() == ["out 0001", "dir 0001", "pull down"]
    assert dialog.apply()
    assert board.calls[1:4] == ["out 0001", "dir 0001", "pull down"]
    assert board.calls[4] == "status"
    assert board.dir == 1 and board.out == 1
    assert dialog.pins[0].text() == "1"
    assert dialog.state()["dir"] == 1


def test_read_button_updates_pins(qapp) -> None:
    board = FakeBoard()
    dialog = DioDialog(board)
    board.ext_mask = 0x0100
    board.ext_value = 0x0100
    assert dialog.read()
    assert "read" in board.calls
    assert dialog.pins[8].text() == "1"
    board.ext_value = 0
    assert dialog.read()
    assert dialog.pins[8].text() == "0"


def test_board_error_keeps_dialog_and_refreshes(qapp) -> None:
    board = FakeBoard()
    dialog = DioDialog(board)
    dialog.show()
    try:
        board.reject = {"out"}
        dialog.direction[0].setCurrentIndex(1)
        dialog.output[0].setChecked(True)
        assert not dialog.apply()
        assert "ERR DIO" in dialog._status.text()
        assert dialog.isVisible()
        assert board.dir == 0 and board.out == 0
        assert dialog.direction[0].currentIndex() == 0
        assert not dialog.output[0].isChecked()
    finally:
        dialog.close()


def test_reset_restores_safe_state(qapp) -> None:
    board = FakeBoard()
    board.dir = 0x00FF
    board.out = 0x0005
    board.pull = "up"
    dialog = DioDialog(board)
    assert dialog.state()["dir"] == 0x00FF
    assert dialog.reset()
    assert board.dir == 0 and board.out == 0 and board.pull == "down"
    assert dialog.state() == {"dir": 0, "out": 0, "pins": 0, "pull": "down"}
    assert dialog._status.text() == "reset"


def test_dialog_reports_sender_error(qapp) -> None:
    board = FakeBoard()
    dialog = DioDialog(board)

    def fail(command: str) -> str:
        raise DaqError("ERR DIO")

    dialog.send = fail
    assert not dialog.apply()
    assert "ERR DIO" in dialog._status.text()


def test_window_dialog_retargets_on_board_switch(qapp, tmp_path) -> None:
    sim_a = Simulator(host="0.0.0.0", control_port=0).start()
    sim_b = Simulator(host="0.0.0.0", control_port=0).start()
    window = MainWindow(
        AppConfig(board=BOARD_A, capture_root=str(tmp_path)),
        control_port=0,
        data_port=5451,
    )
    try:
        assert window.connect_to(BOARD_A, control_port=sim_a.control_port, data_port=5451)
        assert window.connect_to(BOARD_B, control_port=sim_b.control_port, data_port=5452)
        assert window.active_board == BOARD_B
        window._open_dio()
        dialog = window._dio_dialog
        assert dialog is not None
        dialog.direction[0].setCurrentIndex(1)
        dialog.output[0].setChecked(True)
        assert dialog.apply()
        assert window.boards[BOARD_B].client.dio_status().direction == 0x0001
        assert window.boards[BOARD_A].client.dio_status().direction == 0x0000

        window.tabs.setCurrentIndex(0)
        qapp.processEvents()
        assert window.active_board == BOARD_A
        assert dialog.state()["dir"] == 0x0000
        dialog.set_sender(window.client.dio)
        dialog.direction[1].setCurrentIndex(1)
        dialog.output[1].setChecked(True)
        assert dialog.apply()
        assert window.boards[BOARD_A].client.dio_status().direction == 0x0002

        window.tabs.setCurrentIndex(1)
        qapp.processEvents()
        assert dialog.state()["dir"] == 0x0001
    finally:
        if window._dio_dialog is not None:
            window._dio_dialog.close()
        window.close()
        sim_a.stop()
        sim_b.stop()


def test_demo_mode_dialog_uses_simulator(qapp, tmp_path) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5461,
    )
    try:
        assert window.start_demo()
        window._open_dio()
        dialog = window._dio_dialog
        assert dialog is not None
        dialog.direction[0].setCurrentIndex(1)
        dialog.output[0].setChecked(True)
        assert dialog.apply()
        assert dialog.state()["dir"] == 1
        assert dialog.state()["pins"] & 1
    finally:
        if window._dio_dialog is not None:
            window._dio_dialog.close()
        window.close()


def test_status_bar_shows_active_board_dio(qapp, tmp_path) -> None:
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(tmp_path)),
        control_port=0,
        data_port=5471,
    )
    try:
        assert window._labels["dio"].text() == "dio=-"
        assert window.start_demo()
        window._poll_status()
        qapp.processEvents()
        assert window._labels["dio"].text() == (
            "dio dir=0000 out=0000 in=0000 pull=down"
        )
        window._open_dio()
        dialog = window._dio_dialog
        assert dialog is not None
        dialog.direction[0].setCurrentIndex(1)
        dialog.output[0].setChecked(True)
        assert dialog.apply()
        qapp.processEvents()
        assert window._labels["dio"].text() == (
            "dio dir=0001 out=0001 in=0001 pull=down"
        )
    finally:
        if window._dio_dialog is not None:
            window._dio_dialog.close()
        window.close()

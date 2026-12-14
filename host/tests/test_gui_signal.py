from __future__ import annotations

from PySide6.QtWidgets import QDialog

from stm32daq.gui import main_window
from stm32daq.gui.config import AppConfig
from stm32daq.gui.main_window import MainWindow
from stm32daq.gui.signal import SignalDialog, parse_sig_status

STATUS = "SIG state=off wave=sine freq=1000.000 amp=1241 offset=2048"


class FakeSender:
    def __init__(self, status: str = STATUS) -> None:
        self.calls: list[str] = []
        self.status = status

    def __call__(self, command: str) -> str:
        self.calls.append(command)
        if not command:
            return self.status
        return "OK " + self.status


def test_parse_status() -> None:
    fields = parse_sig_status(STATUS)
    assert fields["state"] == "off"
    assert fields["wave"] == "sine"
    assert fields["freq"] == "1000.000"
    assert fields["amp"] == "1241"
    assert fields["offset"] == "2048"


def test_dialog_loads_and_edits(qapp) -> None:
    sender = FakeSender()
    dialog = SignalDialog(sender)
    assert dialog.wave.currentText() == "sine"
    assert dialog.freq.value() == 1000.0
    assert dialog.amp.value() == 1241
    assert dialog.offset.value() == 2048

    dialog.wave.setCurrentText("triangle")
    dialog.freq.setValue(250.0)
    dialog.amp.setValue(1500)
    dialog.offset.setValue(1800)
    dialog.on.setChecked(True)
    assert dialog.commands() == [
        "SIG WAVE triangle",
        "SIG FREQ 250.000",
        "SIG AMP 1500",
        "SIG OFFSET 1800",
        "SIG ON",
    ]


def test_apply_sends_each_command(qapp) -> None:
    sender = FakeSender()
    dialog = SignalDialog(sender)
    assert dialog.apply()
    assert sender.calls[1:6] == [
        "SIG WAVE sine",
        "SIG FREQ 1000.000",
        "SIG AMP 1241",
        "SIG OFFSET 2048",
        "SIG OFF",
    ]


def test_apply_reports_an_error(qapp) -> None:
    sender = FakeSender()
    dialog = SignalDialog(sender)

    def fail(command: str) -> str:
        if command.startswith("SIG AMP"):
            return "ERR SIG amp 0-2047 and offset +/- amp within 0-4095"
        return sender(command)

    dialog.send = fail
    assert not dialog.apply()
    assert "ERR SIG amp" in dialog._status.text()


def test_window_action_persists_settings(qapp, monkeypatch) -> None:
    window = MainWindow(AppConfig(board="127.0.0.1"), control_port=0, data_port=5001)
    try:
        assert window.start_demo()
        captured: dict = {}

        class FakeDialog:
            def __init__(self, send, state=None, parent=None) -> None:
                captured["send"] = send
                captured["state"] = state

            def exec(self) -> int:
                return QDialog.Accepted

            def state(self) -> dict:
                return {
                    "wave": "triangle",
                    "freq": 250.0,
                    "amp": 1500,
                    "offset": 1800,
                }

        monkeypatch.setattr(main_window, "SignalDialog", FakeDialog)
        window._open_signal()

        assert window.config.sig_wave == "triangle"
        assert window.config.sig_freq == 250.0
        assert window.config.sig_amp == 1500
        assert window.config.sig_offset == 1800
        assert captured["state"]["wave"] == "sine"
        assert captured["send"]("").startswith("SIG state=")
    finally:
        window.close()

"""Signal-generator dialog for the active board's PA4 output."""
from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)

from ..client import DaqError

WAVES = ("sine", "triangle", "ramp", "square", "saw", "dc")
VDDA = 3.3


def parse_sig_status(text: str) -> dict[str, str]:
    """Split "SIG state=on wave=sine freq=1000.000 ..." into a dict."""
    fields: dict[str, str] = {}
    for token in text.split():
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value
    return fields


class SignalDialog(QDialog):
    """Edit the signal generator and apply each change to the board."""

    def __init__(
        self,
        send: Callable[[str], str],
        *,
        state: dict | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Signal generator (PA4)")
        self.send = send
        self._status = QLabel("")
        self._status.setWordWrap(True)

        self.wave = QComboBox()
        self.wave.addItems(list(WAVES))
        self.freq = QDoubleSpinBox()
        self.freq.setRange(1.0, 10000.0)
        self.freq.setDecimals(3)
        self.freq.setSingleStep(1.0)
        self.freq.setSuffix(" Hz")
        self.amp = QSpinBox()
        self.amp.setRange(0, 2047)
        self.amp.setSuffix(" counts")
        self.offset = QSpinBox()
        self.offset.setRange(0, 4095)
        self.offset.setSuffix(" counts")
        self.on = QCheckBox("Output on")
        self.volts = QLabel("")

        form = QFormLayout()
        form.addRow("Waveform", self.wave)
        form.addRow("Frequency", self.freq)
        form.addRow("Peak amplitude", self.amp)
        form.addRow("Offset", self.offset)
        form.addRow("", self.on)
        form.addRow("Nominal volts", self.volts)

        buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Apply).clicked.connect(self.apply)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._status)
        layout.addWidget(buttons)

        if state:
            self.set_state(state)
        self.amp.valueChanged.connect(self._update_volts)
        self.offset.valueChanged.connect(self._update_volts)
        self._update_volts()
        self.refresh()

    # -- state -------------------------------------------------------------

    def set_state(self, state: dict) -> None:
        wave = str(state.get("wave", "sine"))
        index = self.wave.findText(wave)
        if index >= 0:
            self.wave.setCurrentIndex(index)
        try:
            self.freq.setValue(float(state.get("freq", 1000.0)))
            self.amp.setValue(int(state.get("amp", 1241)))
            self.offset.setValue(int(state.get("offset", 2048)))
            self.on.setChecked(bool(state.get("on", False)))
        except (TypeError, ValueError):
            pass
        self._update_volts()

    def state(self) -> dict:
        return {
            "wave": self.wave.currentText(),
            "freq": self.freq.value(),
            "amp": self.amp.value(),
            "offset": self.offset.value(),
            "on": self.on.isChecked(),
        }

    def refresh(self) -> None:
        try:
            reply = self.send("")
        except DaqError as exc:
            self._set_status(f"ERR {exc}", error=True)
            return
        fields = parse_sig_status(reply)
        if "state" not in fields:
            self._set_status(reply or "the board did not answer SIG", error=True)
            return
        self.blockSignals(True)
        try:
            index = self.wave.findText(fields.get("wave", "sine"))
            if index >= 0:
                self.wave.setCurrentIndex(index)
            try:
                self.freq.setValue(float(fields.get("freq", "1000.0")))
                self.amp.setValue(int(fields.get("amp", "1241")))
                self.offset.setValue(int(fields.get("offset", "2048")))
            except ValueError:
                pass
            self.on.setChecked(fields.get("state") == "on")
        finally:
            self.blockSignals(False)
        self._update_volts()
        self._set_status("", error=False)

    # -- commands ----------------------------------------------------------

    def commands(self) -> list[str]:
        """Arguments for DaqClient.sig(), which prefixes "SIG " itself."""
        return [
            f"WAVE {self.wave.currentText()}",
            f"FREQ {self.freq.value():.3f}",
            f"AMP {self.amp.value()}",
            f"OFFSET {self.offset.value()}",
            "ON" if self.on.isChecked() else "OFF",
        ]

    def apply(self) -> bool:
        for command in self.commands():
            try:
                reply = self.send(command)
            except DaqError as exc:
                self._set_status(f"ERR {exc}", error=True)
                return False
            if reply.startswith("ERR"):
                self._set_status(reply, error=True)
                return False
        self.refresh()
        self._set_status("applied", error=False)
        return True

    # -- helpers -----------------------------------------------------------

    def _update_volts(self) -> None:
        amp_v = self.amp.value() * VDDA / 4095.0
        offset_v = self.offset.value() * VDDA / 4095.0
        self.volts.setText(f"{amp_v:.2f} V peak, {offset_v:.2f} V offset")

    def _set_status(self, text: str, *, error: bool) -> None:
        self._status.setText(text)
        self._status.setStyleSheet("color: #c0392b;" if error else "color: #2e7d32;")

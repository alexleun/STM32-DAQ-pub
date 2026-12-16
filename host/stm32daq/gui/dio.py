"""Digital I/O dialog for the active board's 16-bit DIO port."""
from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ..client import DaqError

PULL_MODES = ("down", "up", "none")


def parse_dio_status(text: str) -> dict[str, str]:
    """Split "DIO dir=0000 out=0000 in=0000 pull=down" into a dict."""
    fields: dict[str, str] = {}
    for token in text.split():
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value
    return fields


def _error_text(exc: DaqError) -> str:
    text = str(exc)
    return text if text.startswith("ERR") else f"ERR {text}"


class DioDialog(QDialog):
    """Show DIO0-DIO15 and apply direction, output and pull changes."""

    def __init__(
        self,
        send: Callable[[str], str],
        *,
        parent=None,
        on_changed: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Digital I/O (DIO0-DIO15, PE0-PE15)")
        self.send = send
        self.on_changed = on_changed
        self._status = QLabel("")
        self._status.setWordWrap(True)

        self.direction: list[QComboBox] = []
        self.output: list[QCheckBox] = []
        self.pins: list[QLabel] = []
        self.pull = QComboBox()
        self.pull.addItems(list(PULL_MODES))

        grid = QGridLayout()
        grid.addWidget(QLabel("Line"), 0, 0)
        grid.addWidget(QLabel("Direction"), 0, 1)
        grid.addWidget(QLabel("Output"), 0, 2)
        grid.addWidget(QLabel("Pin"), 0, 3)
        for bit in range(16):
            combo = QComboBox()
            combo.addItems(["In", "Out"])
            out_box = QCheckBox()
            pin_label = QLabel("0")
            pin_label.setMinimumWidth(20)
            grid.addWidget(QLabel(f"DIO{bit} (PE{bit})"), bit + 1, 0)
            grid.addWidget(combo, bit + 1, 1)
            grid.addWidget(out_box, bit + 1, 2)
            grid.addWidget(pin_label, bit + 1, 3)
            self.direction.append(combo)
            self.output.append(out_box)
            self.pins.append(pin_label)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Input pull"))
        controls.addWidget(self.pull)
        controls.addStretch(1)
        self.read_button = QPushButton("Read")
        self.read_button.clicked.connect(self.read)
        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset)
        controls.addWidget(self.read_button)
        controls.addWidget(self.reset_button)

        buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Apply).clicked.connect(self.apply)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(grid)
        layout.addLayout(controls)
        layout.addWidget(self._status)
        layout.addWidget(buttons)

        self.refresh()

    # -- sender / state ----------------------------------------------------

    def set_sender(self, send: Callable[[str], str]) -> None:
        self.send = send

    def _fields(self) -> dict[str, str]:
        try:
            reply = self.send("status")
        except DaqError as exc:
            raise DaqError(_error_text(exc)) from exc
        if reply.startswith("ERR"):
            raise DaqError(reply)
        fields = parse_dio_status(reply)
        if not all(key in fields for key in ("dir", "out", "in", "pull")):
            raise DaqError(f"bad DIO status reply: {reply}")
        return fields

    def _apply_fields(self, fields: dict[str, str]) -> None:
        try:
            dir_mask = int(fields["dir"], 16) & 0xFFFF
            out_mask = int(fields["out"], 16) & 0xFFFF
            in_mask = int(fields["in"], 16) & 0xFFFF
            pull = fields["pull"]
        except (KeyError, ValueError) as exc:
            raise DaqError("bad DIO status fields") from exc

        self.blockSignals(True)
        try:
            for bit in range(16):
                self.direction[bit].setCurrentIndex(1 if dir_mask & (1 << bit) else 0)
                self.output[bit].setChecked(bool(out_mask & (1 << bit)))
                self.pins[bit].setText("1" if in_mask & (1 << bit) else "0")
            index = self.pull.findText(pull)
            if index >= 0:
                self.pull.setCurrentIndex(index)
        finally:
            self.blockSignals(False)

    def refresh(self) -> bool:
        try:
            fields = self._fields()
            self._apply_fields(fields)
        except DaqError as exc:
            self._set_status(_error_text(exc), error=True)
            return False
        self._set_status("", error=False)
        return True

    def _refresh_quiet(self) -> None:
        try:
            fields = self._fields()
            self._apply_fields(fields)
        except DaqError:
            pass

    def state(self) -> dict:
        dir_mask = 0
        out_mask = 0
        pins = 0
        for bit in range(16):
            if self.direction[bit].currentIndex() == 1:
                dir_mask |= 1 << bit
            if self.output[bit].isChecked():
                out_mask |= 1 << bit
            if self.pins[bit].text().strip() == "1":
                pins |= 1 << bit
        return {
            "dir": dir_mask,
            "out": out_mask,
            "pins": pins,
            "pull": self.pull.currentText(),
        }

    # -- commands ----------------------------------------------------------

    def commands(self) -> list[str]:
        """Arguments for DaqClient.dio(), which prefixes "DIO " itself."""
        state = self.state()
        return [
            f"out {state['out']:04x}",
            f"dir {state['dir']:04x}",
            f"pull {state['pull']}",
        ]

    def _handle_error(self, message: str) -> bool:
        self._refresh_quiet()
        self._set_status(message, error=True)
        return False

    def apply(self) -> bool:
        for command in self.commands():
            try:
                reply = self.send(command)
            except DaqError as exc:
                return self._handle_error(_error_text(exc))
            if reply.startswith("ERR"):
                return self._handle_error(reply)
        self.refresh()
        self._set_status("applied", error=False)
        self._notify_changed()
        return True

    def read(self) -> bool:
        try:
            reply = self.send("read")
        except DaqError as exc:
            return self._handle_error(_error_text(exc))
        if reply.startswith("ERR"):
            return self._handle_error(reply)
        fields = parse_dio_status(reply)
        try:
            in_mask = int(fields["in"], 16) & 0xFFFF
        except (KeyError, ValueError):
            return self._handle_error(f"bad DIO read reply: {reply}")
        for bit in range(16):
            self.pins[bit].setText("1" if in_mask & (1 << bit) else "0")
        self._set_status("read", error=False)
        self._notify_changed()
        return True

    def reset(self) -> bool:
        try:
            reply = self.send("reset")
        except DaqError as exc:
            return self._handle_error(_error_text(exc))
        if reply.startswith("ERR"):
            return self._handle_error(reply)
        self.refresh()
        self._set_status("reset", error=False)
        self._notify_changed()
        return True

    # -- helpers -----------------------------------------------------------

    def _notify_changed(self) -> None:
        if self.on_changed is not None:
            self.on_changed()

    def _set_status(self, text: str, *, error: bool) -> None:
        self._status.setText(text)
        self._status.setStyleSheet("color: #c0392b;" if error else "color: #2e7d32;")

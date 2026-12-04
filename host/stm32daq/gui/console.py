"""In-window console running the shared command interpreter."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..interp import Interpreter


class ConsolePane(QWidget):
    def __init__(self, interpreter: Interpreter | None = None, parent=None) -> None:
        super().__init__(parent)
        self.interpreter = interpreter
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(2000)
        self.output.setStyleSheet(
            "font-family: Consolas, 'Courier New', monospace; font-size: 9pt;"
        )
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("type help")
        self.entry.returnPressed.connect(self._on_return)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self.output, 1)
        layout.addWidget(self.entry)

        self._history: list[str] = []
        self._history_index = 0
        self.entry.installEventFilter(self)

    def set_interpreter(self, interpreter: Interpreter | None) -> None:
        self.interpreter = interpreter

    def append(self, text: str) -> None:
        for line in str(text).splitlines() or [""]:
            self.output.appendPlainText(line)

    def run_command(self, text: str) -> str:
        text = text.strip()
        self.append(f"> {text}")
        if not text:
            return ""
        self._history.append(text)
        self._history_index = len(self._history)
        if self.interpreter is None:
            reply = "ERR not connected"
        else:
            try:
                reply = self.interpreter.execute(text)
            except Exception as exc:  # never let the console take the window down
                reply = f"ERR {exc}"
        if reply:
            self.append(reply)
        return reply

    def _on_return(self) -> None:
        text = self.entry.text()
        self.entry.clear()
        self.run_command(text)

    def eventFilter(self, source, event) -> bool:  # noqa: N802 (Qt naming)
        from PySide6.QtCore import QEvent, Qt

        if source is self.entry and event.type() == QEvent.KeyPress:
            key = event.key()
            if key == Qt.Key_Up and self._history:
                self._history_index = max(0, self._history_index - 1)
                self.entry.setText(self._history[self._history_index])
                return True
            if key == Qt.Key_Down and self._history:
                self._history_index = min(len(self._history), self._history_index + 1)
                text = (
                    self._history[self._history_index]
                    if self._history_index < len(self._history)
                    else ""
                )
                self.entry.setText(text)
                return True
        return super().eventFilter(source, event)

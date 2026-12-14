"""Numeric panel: one compact row per channel."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget


class NumericPanel(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 6, 8, 6)
        self._layout.setSpacing(1)
        self._names: list[str] = []
        self._scales: list[int] = []
        self._value_labels: list[QLabel] = []
        self._name_labels: list[QLabel] = []
        self._rows: list[QWidget] = []
        self._visible: list[bool] = []

    def configure(
        self,
        names: tuple[str, ...] | list[str],
        scales: list[int] | None = None,
    ) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        self._names = list(names)
        self._scales = list(scales) if scales is not None else [811] * len(names)
        self._value_labels = []
        self._name_labels = []
        self._rows = []
        self._visible = [True] * len(self._names)

        name_font = QFont()
        name_font.setPointSize(9)
        value_font = QFont("Consolas")
        value_font.setPointSize(10)
        value_font.setBold(True)

        for index, name in enumerate(self._names):
            row = QWidget(self)
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(4)

            label = QLabel(name)
            label.setFont(name_font)
            label.setStyleSheet("color: #555;")

            value = QLabel("-")
            value.setFont(value_font)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)

            line.addWidget(label)
            line.addStretch(1)
            line.addWidget(value)
            self._layout.addWidget(row)

            self._name_labels.append(label)
            self._value_labels.append(value)
            self._rows.append(row)

        self._layout.addStretch(1)

    def set_values(self, values: list[int]) -> None:
        if len(values) != len(self._value_labels):
            return
        for index, raw in enumerate(values):
            scale = self._scales[index]
            if scale:
                self._value_labels[index].setText(f"{raw * scale / 1e6:.3f} V")
            else:
                self._value_labels[index].setText(str(raw))

    def set_value_text(self, index: int, text: str) -> None:
        if 0 <= index < len(self._value_labels):
            self._value_labels[index].setText(text)

    def set_name(self, index: int, name: str) -> None:
        if 0 <= index < len(self._name_labels):
            self._name_labels[index].setText(name)

    def set_visible(self, index: int, visible: bool) -> None:
        if 0 <= index < len(self._rows):
            self._visible[index] = visible
            self._rows[index].setVisible(visible)

    def is_visible(self, index: int) -> bool:
        return self._visible[index] if 0 <= index < len(self._visible) else False

    def value_text(self, index: int) -> str:
        return self._value_labels[index].text()

    @property
    def channel_count(self) -> int:
        return len(self._value_labels)

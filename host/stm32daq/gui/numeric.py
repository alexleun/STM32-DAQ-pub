"""Numeric panel: big, readable current values for every channel."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGridLayout, QLabel, QWidget


class NumericPanel(QWidget):
    def __init__(self, parent=None, *, columns: int = 3) -> None:
        super().__init__(parent)
        self._columns = columns
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(8, 8, 8, 8)
        self._layout.setHorizontalSpacing(18)
        self._layout.setVerticalSpacing(10)
        self._names: list[str] = []
        self._scales: list[int] = []
        self._value_labels: list[QLabel] = []
        self._name_labels: list[QLabel] = []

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

        for index, name in enumerate(self._names):
            row, column = divmod(index, self._columns)
            block = QWidget(self)
            inner = QGridLayout(block)
            inner.setContentsMargins(0, 0, 0, 0)
            inner.setSpacing(0)

            label = QLabel(name)
            label.setStyleSheet("color: #555; font-size: 10pt;")
            value = QLabel("-")
            font = QFont("Consolas")
            font.setPointSize(16)
            font.setBold(True)
            value.setFont(font)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)

            inner.addWidget(label, 0, 0)
            inner.addWidget(value, 1, 0)
            self._layout.addWidget(block, row, column)

            self._name_labels.append(label)
            self._value_labels.append(value)

    def set_values(self, values: list[int]) -> None:
        if len(values) != len(self._value_labels):
            return
        for index, raw in enumerate(values):
            scale = self._scales[index]
            if scale:
                self._value_labels[index].setText(f"{raw * scale / 1e6:.3f} V")
            else:
                self._value_labels[index].setText(str(raw))

    def value_text(self, index: int) -> str:
        return self._value_labels[index].text()

    @property
    def channel_count(self) -> int:
        return len(self._value_labels)

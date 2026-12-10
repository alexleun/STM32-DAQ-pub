"""Channel list with visibility, colour and live value."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from .trend import COLORS


class ChannelPanel(QTableWidget):
    visibility_changed = Signal(int, bool)
    rename_requested = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(0, 4, parent)
        self.setHorizontalHeaderLabels(["", "", "Channel", "Value"])
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionMode(QTableWidget.NoSelection)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.Fixed)
        self.setColumnWidth(0, 24)
        self.setColumnWidth(1, 18)
        self.setColumnWidth(3, 78)
        self._names: list[str] = []
        self._units: list[str] = []
        self._scales: list[int] = []
        self._building = False
        self.itemChanged.connect(self._on_item_changed)
        self.cellDoubleClicked.connect(self._on_double_click)

    def configure(
        self,
        names: tuple[str, ...] | list[str],
        units: tuple[str, ...] | list[str] | None = None,
        scales: list[int] | None = None,
    ) -> None:
        self._building = True
        self.setRowCount(0)
        self._names = list(names)
        self._units = list(units) if units is not None else ["V"] * len(names)
        self._scales = list(scales) if scales is not None else [811] * len(names)
        self.setRowCount(len(self._names))

        for row, name in enumerate(self._names):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            check.setCheckState(Qt.Checked)
            check.setData(Qt.UserRole, row)
            self.setItem(row, 0, check)

            swatch = QTableWidgetItem("")
            swatch.setBackground(QColor(COLORS[row % len(COLORS)]))
            self.setItem(row, 1, swatch)

            label = QTableWidgetItem(name)
            label.setToolTip("Double-click to give this channel a display name")
            self.setItem(row, 2, label)

            value = QTableWidgetItem("-")
            value.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(row, 3, value)

        self._building = False

    def set_values(self, values: list[int]) -> None:
        if len(values) != len(self._names):
            return
        self._building = True
        for row, value in enumerate(values):
            item = self.item(row, 3)
            if item is None:
                continue
            scale = self._scales[row]
            if scale:
                item.setText(f"{value * scale / 1e6:.3f} V")
            else:
                item.setText(str(value))
        self._building = False

    def is_visible(self, row: int) -> bool:
        item = self.item(row, 0)
        return item is not None and item.checkState() == Qt.Checked

    def set_visible(self, row: int, visible: bool) -> None:
        item = self.item(row, 0)
        if item is not None:
            item.setCheckState(Qt.Checked if visible else Qt.Unchecked)

    def set_display_name(self, row: int, name: str) -> None:
        item = self.item(row, 2)
        if item is not None:
            item.setText(name)

    def set_value_text(self, row: int, text: str) -> None:
        item = self.item(row, 3)
        if item is not None:
            item.setText(text)

    def _on_double_click(self, row: int, column: int) -> None:
        if column == 2 and 0 <= row < len(self._names):
            self.rename_requested.emit(row)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._building or item.column() != 0:
            return
        self.visibility_changed.emit(item.row(), item.checkState() == Qt.Checked)

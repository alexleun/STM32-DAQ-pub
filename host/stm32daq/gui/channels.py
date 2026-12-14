"""Channel list with view/log checkboxes, colour and live value."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem

from .trend import COLORS


class ChannelPanel(QTableWidget):
    visibility_changed = Signal(int, bool)
    log_changed = Signal(int, bool)
    rename_requested = Signal(int)

    def __init__(self, parent=None) -> None:
        super().__init__(0, 5, parent)
        self.setHorizontalHeaderLabels(["View", "Log", "", "Channel", "Value"])
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setSelectionMode(QTableWidget.NoSelection)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.setColumnWidth(0, 38)
        self.setColumnWidth(1, 34)
        self.setColumnWidth(2, 10)
        self.setColumnWidth(4, 70)
        self.horizontalHeaderItem(0).setToolTip("Show this channel in the trend and value panel")
        self.horizontalHeaderItem(1).setToolTip("Include this channel in new recordings")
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
            for column in (0, 1):
                check = QTableWidgetItem()
                check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                check.setCheckState(Qt.Checked)
                check.setData(Qt.UserRole, row)
                self.setItem(row, column, check)

            swatch = QTableWidgetItem("")
            swatch.setBackground(QColor(COLORS[row % len(COLORS)]))
            self.setItem(row, 2, swatch)

            label = QTableWidgetItem(name)
            label.setToolTip("Double-click to give this channel a display name")
            self.setItem(row, 3, label)

            value = QTableWidgetItem("-")
            value.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(row, 4, value)

        self._building = False

    def set_values(self, values: list[int]) -> None:
        if len(values) != len(self._names):
            return
        self._building = True
        for row, value in enumerate(values):
            item = self.item(row, 4)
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
        self._set_checked(row, 0, visible)

    def is_logged(self, row: int) -> bool:
        item = self.item(row, 1)
        return item is not None and item.checkState() == Qt.Checked

    def set_logged(self, row: int, logged: bool) -> None:
        self._set_checked(row, 1, logged)

    def _set_checked(self, row: int, column: int, checked: bool) -> None:
        item = self.item(row, column)
        if item is None:
            return
        was_building = self._building
        self._building = True
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self._building = was_building

    def set_display_name(self, row: int, name: str) -> None:
        item = self.item(row, 3)
        if item is not None:
            item.setText(name)

    def set_value_text(self, row: int, text: str) -> None:
        item = self.item(row, 4)
        if item is not None:
            item.setText(text)

    def _on_double_click(self, row: int, column: int) -> None:
        if column == 3 and 0 <= row < len(self._names):
            self.rename_requested.emit(row)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._building or item.column() not in (0, 1):
            return
        checked = item.checkState() == Qt.Checked
        if item.column() == 0:
            self.visibility_changed.emit(item.row(), checked)
        else:
            self.log_changed.emit(item.row(), checked)

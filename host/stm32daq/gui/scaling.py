"""Per-channel display conversion editor."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..units import ChannelFormat


class ChannelScalingDialog(QDialog):
    """Edit a linear conversion per channel; blank/invalid fields use defaults."""

    def __init__(
        self,
        names: list[str],
        overrides: dict[str, ChannelFormat],
        defaults: dict[str, ChannelFormat],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Channel scaling")
        self.resize(620, 520)
        self.names = list(names)
        self.overrides = dict(overrides)
        self.defaults = dict(defaults)

        self.table = QTableWidget(len(self.names), 6)
        self.table.setHorizontalHeaderLabels(
            ["Channel", "Scale", "Offset", "Unit", "Decimals", ""]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)

        for row, name in enumerate(self.names):
            fmt = self.overrides.get(name, self.defaults[name])
            label = QTableWidgetItem(name)
            label.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 0, label)
            self._set_row(row, fmt)

            button = QPushButton("Default")
            button.clicked.connect(lambda _=False, r=row: self._reset_row(r))
            self.table.setCellWidget(row, 5, button)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table, 1)
        layout.addWidget(buttons)

    def _set_row(self, row: int, fmt: ChannelFormat) -> None:
        self.table.setItem(row, 1, QTableWidgetItem(f"{fmt.scale:.10g}"))
        self.table.setItem(row, 2, QTableWidgetItem(f"{fmt.offset:.6g}"))
        self.table.setItem(row, 3, QTableWidgetItem(fmt.unit))
        self.table.setItem(row, 4, QTableWidgetItem(str(fmt.decimals)))

    def _reset_row(self, row: int) -> None:
        self._set_row(row, self.defaults[self.names[row]])

    def result_formats(self) -> dict[str, ChannelFormat]:
        """Return only channels whose format differs from the board default."""
        result: dict[str, ChannelFormat] = {}
        for row, name in enumerate(self.names):
            default = self.defaults[name]
            try:
                scale = float(self.table.item(row, 1).text())
            except (AttributeError, ValueError):
                scale = default.scale
            try:
                offset = float(self.table.item(row, 2).text())
            except (AttributeError, ValueError):
                offset = default.offset
            unit_item = self.table.item(row, 3)
            unit = unit_item.text().strip() if unit_item is not None else default.unit
            if not unit:
                unit = default.unit
            try:
                decimals = int(self.table.item(row, 4).text())
            except (AttributeError, ValueError):
                decimals = default.decimals
            decimals = max(0, min(6, decimals))

            fmt = ChannelFormat(scale, offset, unit, decimals)
            if fmt != default:
                result[name] = fmt
        return result

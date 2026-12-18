"""Multi-board view area: Tabs, Grid and Overlay."""
from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .trend import (
    COLORS,
    PLOT_BG,
    PLOT_FG,
    PLOT_GRID,
    TrendWidget,
    peak_downsample,
)

STYLES = [
    Qt.SolidLine,
    Qt.DashLine,
    Qt.DotLine,
    Qt.DashDotLine,
    Qt.DashDotDotLine,
]


class _PaneHeader(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        self.clicked.emit()
        super().mousePressEvent(event)


class BoardPane(QWidget):
    """One board's trend with a clickable header."""

    activated = Signal(str)

    def __init__(self, board: str, trend: TrendWidget, parent=None) -> None:
        super().__init__(parent)
        self.board = board
        self.trend = trend
        self.header = _PaneHeader(board)
        self.header.setToolTip("Click to make this board active")
        self.header.setFixedHeight(20)
        self.header.clicked.connect(lambda: self.activated.emit(self.board))
        self.header.installEventFilter(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(trend, 1)
        self.set_active(False)

    def eventFilter(self, source, event) -> bool:  # noqa: N802 (Qt naming)
        if source is self.header and event.type() == QEvent.MouseButtonDblClick:
            self.activated.emit(self.board)
        return super().eventFilter(source, event)

    def set_active(self, active: bool) -> None:
        if active:
            self.header.setStyleSheet(
                "padding: 2px 6px; background: #1a73e8; color: white; "
                "font-weight: bold;"
            )
        else:
            self.header.setStyleSheet(
                "padding: 2px 6px; background: #e8edf3; color: #333;"
            )

    def set_header_visible(self, visible: bool) -> None:
        self.header.setVisible(visible)


class OverlayView(QWidget):
    """One canonical channel from every board in a single plot."""

    channel_changed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._names: list[str] = []
        self._board_key: tuple | None = None
        self._data_key: tuple | None = None
        self._curves: dict[str, pg.PlotDataItem] = {}

        self.combo = QComboBox()
        self.combo.setMinimumWidth(120)
        self.combo.currentTextChanged.connect(self._on_channel)
        self.note = QLabel(
            "Each board starts at its own first block; boards are not "
            "sample-aligned until the shared clock."
        )
        self.note.setWordWrap(True)

        self.plot = pg.PlotWidget()
        self._apply_theme()
        self.plot.setYRange(0, 4095, padding=0)
        self.plot.getViewBox().enableAutoRange(axis="y", enable=False)

        top = QHBoxLayout()
        top.addWidget(QLabel("Channel"))
        top.addWidget(self.combo)
        top.addWidget(self.note, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(top)
        layout.addWidget(self.plot, 1)

    def _apply_theme(self) -> None:
        self.plot.setBackground(PLOT_BG)
        self.plot.showGrid(x=True, y=True, alpha=0.18)
        self.plot.setLabel("bottom", "time", units="s", color=PLOT_FG)
        self.plot.setLabel("left", "counts", color=PLOT_FG)
        for axis_name in ("left", "bottom"):
            axis = self.plot.getAxis(axis_name)
            axis.setPen(pg.mkPen(PLOT_GRID))
            axis.setTextPen(pg.mkPen(PLOT_FG))

    def _add_legend(self) -> None:
        legend = self.plot.addLegend(offset=(10, 10))
        if hasattr(legend, "setLabelTextColor"):
            legend.setLabelTextColor(PLOT_FG)
        legend.setBrush(pg.mkBrush(15, 20, 26, 210))
        legend.setPen(pg.mkPen(PLOT_GRID))

    def set_names(self, names: tuple[str, ...] | list[str]) -> None:
        names = list(names)
        if names == self._names:
            return
        current = self.combo.currentText()
        self._names = names
        self._board_key = None
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItems(names)
        index = self.combo.findText(current)
        self.combo.setCurrentIndex(index if index >= 0 else 0)
        selected = self.combo.currentText()
        self.combo.blockSignals(False)
        if selected and selected != current:
            self.channel_changed.emit(selected)

    def set_channel(self, name: str) -> None:
        if not name:
            return
        index = self.combo.findText(name)
        if index >= 0 and self.combo.currentIndex() != index:
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(index)
            self.combo.blockSignals(False)
            self._board_key = None

    def channel(self) -> str:
        return self.combo.currentText()

    def _on_channel(self, name: str) -> None:
        self._board_key = None
        self.channel_changed.emit(name)

    def _rebuild(self, boards: list[tuple[str, TrendWidget, list[str]]]) -> None:
        self.plot.clear()
        self._curves = {}
        self._apply_theme()
        self._add_legend()
        channel = self.combo.currentText()
        for index, (board, _trend, _names) in enumerate(boards):
            curve = self.plot.plot(
                [],
                [],
                name=f"{board} {channel}",
                pen=pg.mkPen(
                    COLORS[index % len(COLORS)],
                    width=2,
                    style=STYLES[index % len(STYLES)],
                ),
            )
            curve.setDownsampling(auto=True, method="peak")
            curve.setClipToView(True)
            self._curves[board] = curve
        self._board_key = self._key(boards)
        self._data_key = None

    @staticmethod
    def _key(boards: list[tuple[str, TrendWidget, list[str]]]) -> tuple:
        return tuple((board, tuple(names)) for board, _trend, names in boards)

    def update_boards(self, boards: list[tuple[str, TrendWidget, list[str]]]) -> None:
        if not boards:
            self.plot.clear()
            self._curves = {}
            self._board_key = self._key(boards)
            self._data_key = None
            return
        if self._key(boards) != self._board_key:
            self._rebuild(boards)

        channel = self.combo.currentText()
        width = max(640, int(self.plot.width()))
        versions = tuple(
            (
                board,
                trend.buffer.version if trend.buffer is not None else 0,
            )
            for board, trend, _names in boards
        )
        state_key = (channel, width, versions)
        if state_key == self._data_key:
            return
        self._data_key = state_key

        target = max(600, min(1400, width))
        latest = 0.0
        for board, trend, names in boards:
            curve = self._curves.get(board)
            if curve is None:
                continue
            if channel not in names or trend.buffer is None:
                curve.setData([], [])
                continue
            index = names.index(channel)
            times, values = trend.buffer.ordered()
            if times.size == 0:
                curve.setData([], [])
                continue
            latest_time = float(times[-1])
            first = int(np.searchsorted(times, latest_time - 5.0, side="left"))
            if first > 0:
                first -= 1
            display_x, display_y = peak_downsample(
                times[first:], values[index:index + 1, first:], target
            )
            curve.setData(display_x[0], display_y[0])
            latest = max(latest, latest_time)

        if latest > 0.0:
            self.plot.setXRange(max(0.0, latest - 5.0), latest + 0.05, padding=0)


class BoardViewArea(QWidget):
    """Hosts the board panes in Tabs, Grid or Overlay mode."""

    activated = Signal(str)
    channel_changed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.panes: dict[str, BoardPane] = {}
        self.active: str | None = None
        self.mode = "tabs"
        self.columns = 0

        self.host = QWidget()
        self.host_layout = QVBoxLayout(self.host)
        self.host_layout.setContentsMargins(0, 0, 0, 0)
        self.host_layout.setSpacing(0)

        self.overlay = OverlayView()
        self.overlay.channel_changed.connect(self.channel_changed.emit)

        self.empty = QLabel("Connect a board to see its trend.")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setStyleSheet("color: #666; padding: 20px;")

        self.stack = QStackedWidget()
        self.stack.addWidget(self.host)
        self.stack.addWidget(self.overlay)
        self.stack.addWidget(self.empty)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self._rebuild()

    # -- boards -------------------------------------------------------------

    def add_board(self, board: str, trend: TrendWidget) -> None:
        pane = self.panes.get(board)
        if pane is None:
            pane = BoardPane(board, trend)
            pane.activated.connect(self.activated.emit)
            self.panes[board] = pane
        if self.active is None:
            self.active = board
        self._rebuild()

    def remove_board(self, board: str) -> None:
        pane = self.panes.pop(board, None)
        if pane is not None:
            pane.setParent(None)
            pane.deleteLater()
        if self.active == board:
            self.active = next(iter(self.panes), None)
        self._rebuild()

    def clear(self) -> None:
        for pane in self.panes.values():
            pane.setParent(None)
            pane.deleteLater()
        self.panes.clear()
        self.active = None
        self.overlay.set_names([])
        self._rebuild()

    def set_active(self, board: str) -> None:
        if board not in self.panes:
            return
        self.active = board
        for name, pane in self.panes.items():
            pane.set_active(name == board)
        if self.mode == "tabs":
            self._rebuild()

    def set_mode(self, mode: str) -> None:
        self.mode = mode if mode in ("tabs", "grid", "overlay") else "tabs"
        self._rebuild()

    def set_columns(self, columns: int) -> None:
        self.columns = max(0, int(columns))
        if self.mode == "grid":
            self._rebuild()

    def set_names(self, names: tuple[str, ...] | list[str]) -> None:
        self.overlay.set_names(names)

    def set_overlay_channel(self, name: str) -> None:
        self.overlay.set_channel(name)

    # -- rendering ----------------------------------------------------------

    @staticmethod
    def grid_shape(count: int, columns: int = 0) -> tuple[int, int]:
        if count <= 0:
            return (0, 0)
        if 1 <= columns <= count:
            cols = columns
        else:
            cols = max(1, math.ceil(math.sqrt(count)))
        rows = math.ceil(count / cols)
        return rows, cols

    def _rebuild(self) -> None:
        self._clear_host()
        if not self.panes:
            self.stack.setCurrentWidget(self.empty)
            return
        if self.mode == "overlay":
            self.stack.setCurrentWidget(self.overlay)
            return
        self.stack.setCurrentWidget(self.host)
        if self.mode == "tabs":
            pane = self.panes.get(self.active) or next(iter(self.panes.values()))
            for item in self.panes.values():
                item.set_header_visible(False)
            self.host_layout.addWidget(pane)
            return

        ordered = list(self.panes.values())
        rows, cols = self.grid_shape(len(ordered), self.columns)
        for pane in ordered:
            pane.set_header_visible(True)
            pane.set_active(pane.board == self.active)

        row_widgets: list[QSplitter] = []
        for row_index in range(rows):
            row = QSplitter(Qt.Horizontal)
            for column in range(cols):
                index = row_index * cols + column
                if index < len(ordered):
                    row.addWidget(ordered[index])
                else:
                    spacer = QWidget()
                    spacer.setMinimumWidth(1)
                    row.addWidget(spacer)
            row.setSizes([1] * cols)
            row_widgets.append(row)

        if len(row_widgets) == 1:
            self.host_layout.addWidget(row_widgets[0])
        else:
            outer = QSplitter(Qt.Vertical)
            for row in row_widgets:
                outer.addWidget(row)
            outer.setSizes([1] * len(row_widgets))
            self.host_layout.addWidget(outer)

    def _clear_host(self) -> None:
        for pane in self.panes.values():
            self.host_layout.removeWidget(pane)
            pane.setParent(None)
        while self.host_layout.count():
            item = self.host_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def redraw(self, boards: list[tuple[str, TrendWidget, list[str]]]) -> None:
        if self.mode == "overlay":
            self.overlay.update_boards(boards)
            return
        if not self.panes:
            return
        if self.mode == "tabs":
            pane = self.panes.get(self.active) or next(iter(self.panes.values()))
            pane.trend.redraw()
            return
        for pane in self.panes.values():
            pane.trend.redraw()

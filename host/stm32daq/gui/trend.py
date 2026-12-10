"""Trend view: a rolling buffer per channel and a pyqtgraph plot.

Display downsampling keeps each pixel's minimum and maximum, so short transients
stay visible instead of being skipped by index.
"""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

COLORS = [
    "#4fc3f7", "#ff6b6b", "#69db7c", "#ffa94d", "#b197fc", "#f783ac",
    "#ffd43b", "#74c0fc", "#63e6be", "#e599f7", "#ffec99", "#a9e34b",
    "#ff8787", "#8ce99a", "#d0bfff", "#ffc078", "#99e9f2",
]

# Dark instrument-style plot so thin traces stay readable.
PLOT_BG = "#0f141a"
PLOT_FG = "#c9d1d9"
PLOT_GRID = "#8b98a5"


class TrendBuffer:
    """Fixed-capacity ring shared by all channels of one connection."""

    def __init__(self, channels: int, capacity: int = 50_000) -> None:
        self.capacity = capacity
        self.channels = channels
        self.times = np.zeros(capacity, dtype=np.float64)
        self.values = np.zeros((channels, capacity), dtype=np.float32)
        self.head = 0
        self.count = 0

    def append(self, start: float, step: float, values: np.ndarray) -> None:
        frames = values.shape[0]
        if frames == 0:
            return
        if frames > self.capacity:
            values = values[-self.capacity:]
            start = start + (frames - self.capacity) * step
            frames = self.capacity
        indices = (np.arange(frames) + self.head) % self.capacity
        self.times[indices] = start + np.arange(frames) * step
        self.values[:, indices] = values.T
        self.head = (self.head + frames) % self.capacity
        self.count = min(self.capacity, self.count + frames)

    def ordered(self) -> tuple[np.ndarray, np.ndarray]:
        if self.count == 0:
            return np.empty(0), np.empty((self.channels, 0))
        start = (self.head - self.count) % self.capacity
        if start + self.count <= self.capacity:
            return self.times[start:start + self.count], self.values[:, start:start + self.count]
        first = self.capacity - start
        times = np.concatenate((self.times[start:], self.times[: self.count - first]))
        values = np.concatenate(
            (self.values[:, start:], self.values[:, : self.count - first]), axis=1
        )
        return times, values

    @property
    def latest_time(self) -> float:
        if self.count == 0:
            return 0.0
        return float(self.times[(self.head - 1) % self.capacity])


class TrendWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, *, window_s: float = 5.0) -> None:
        super().__init__(parent)
        self.window_s = window_s
        self.buffer: TrendBuffer | None = None
        self._curves: list[pg.PlotDataItem] = []
        self._names: list[str] = []
        self._visible: list[bool] = []
        self._paused = False
        self._follow = True
        self._legend = None

        self.plot = pg.PlotWidget()
        self._apply_theme()
        # 12-bit counts: a fixed 0..4095 scale is correct and much cheaper to
        # draw than auto-ranging 17 curves on every frame.
        self.plot.setYRange(0, 4095, padding=0)
        self.plot.getViewBox().enableAutoRange(axis="y", enable=False)
        self._add_legend()

        self._cursor_line = pg.InfiniteLine(
            angle=90, movable=False, pen=pg.mkPen("#9aa4ad", width=1)
        )
        self.plot.addItem(self._cursor_line, ignoreBounds=True)
        self._cursor_label = QLabel("cursor: -")
        self._cursor_label.setStyleSheet(f"color: {PLOT_FG};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.plot, 1)
        layout.addWidget(self._cursor_label)

        self.plot.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self.plot.getViewBox().sigRangeChangedManually.connect(self._on_manual_range)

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
        self._legend = legend

    # -- configuration -----------------------------------------------------

    def configure(self, names: tuple[str, ...] | list[str], capacity: int | None = None) -> None:
        self.plot.clear()
        self._apply_theme()
        self.plot.setYRange(0, 4095, padding=0)
        self.plot.getViewBox().enableAutoRange(axis="y", enable=False)
        self._add_legend()
        self._cursor_line = pg.InfiniteLine(
            angle=90, movable=False, pen=pg.mkPen("#9aa4ad", width=1)
        )
        self.plot.addItem(self._cursor_line, ignoreBounds=True)
        self._names = list(names)
        self._curves = []
        self._visible = [True] * len(names)
        self.buffer = TrendBuffer(len(names), capacity=capacity or 50_000)
        self._paused = False
        self._follow = True
        self._cursor_label.setText("cursor: -")
        self._view_times: np.ndarray | None = None
        self._view_values: np.ndarray | None = None

        for index, name in enumerate(self._names):
            curve = self.plot.plot(
                [],
                [],
                name=name,
                pen=pg.mkPen(COLORS[index % len(COLORS)], width=1.5),
            )
            curve.setDownsampling(auto=True, method="peak")
            curve.setClipToView(True)
            self._curves.append(curve)

    def append_block(self, start_s: float, block) -> None:
        if self.buffer is None:
            return
        values = np.asarray(block.values, dtype=np.float32)
        self.buffer.append(start_s, 1.0 / block.sample_rate_hz, values)

    # -- display -----------------------------------------------------------

    def redraw(self) -> None:
        if self.buffer is None or self._paused:
            return
        times, values = self.buffer.ordered()
        if times.size == 0:
            return
        self._view_times, self._view_values = times, values
        for index, curve in enumerate(self._curves):
            if self._visible[index]:
                curve.setData(times, values[index])
            else:
                curve.setData([], [])
        if self._follow:
            latest = float(times[-1])
            self.plot.setXRange(max(0.0, latest - self.window_s), latest + 0.05, padding=0)

    def set_visible(self, index: int, visible: bool) -> None:
        if 0 <= index < len(self._visible):
            self._visible[index] = visible
            if not visible and index < len(self._curves):
                self._curves[index].setData([], [])

    def set_name(self, index: int, name: str) -> None:
        if not 0 <= index < len(self._names):
            return
        self._names[index] = name
        legend = self._legend
        if legend is not None and index < len(self._curves):
            label = legend.getLabel(self._curves[index])
            if label is not None:
                label.setText(name)

    def is_visible(self, index: int) -> bool:
        return bool(self._visible[index]) if 0 <= index < len(self._visible) else False

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        if not paused:
            self._follow = True

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def curve_count(self) -> int:
        return len(self._curves)

    def latest_values(self) -> list[int]:
        if self.buffer is None or self.buffer.count == 0:
            return [0] * len(self._names)
        index = (self.buffer.head - 1) % self.buffer.capacity
        return [int(self.buffer.values[channel, index]) for channel in range(len(self._names))]

    # -- interaction -------------------------------------------------------

    def _on_manual_range(self) -> None:
        self._follow = False

    def _on_mouse_moved(self, position) -> None:
        if self.buffer is None or self.buffer.count == 0:
            return
        if self._view_times is None or self._view_values is None or self._view_times.size == 0:
            return
        view = self.plot.getViewBox()
        if not view.sceneBoundingRect().contains(position):
            return
        point = view.mapSceneToView(position)
        self._cursor_line.setPos(point.x())
        times, values = self._view_times, self._view_values
        index = int(np.searchsorted(times, point.x()))
        index = max(0, min(index, len(times) - 1))
        for channel, visible in enumerate(self._visible):
            if visible:
                self._cursor_label.setText(
                    f"cursor: {times[index]:.3f} s   {self._names[channel]} = "
                    f"{values[channel, index]:.0f}"
                )
                break

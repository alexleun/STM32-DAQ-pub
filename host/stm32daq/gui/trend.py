"""Trend view: a rolling buffer per channel and a pyqtgraph plot.

Display downsampling keeps each pixel's minimum and maximum, so short transients
stay visible instead of being skipped by index.
"""
from __future__ import annotations

import time

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .perf import TrendMetrics

COLORS = [
    "#4fc3f7", "#ff6b6b", "#69db7c", "#ffa94d", "#b197fc", "#f783ac",
    "#ffd43b", "#74c0fc", "#63e6be", "#e599f7", "#ffec99", "#a9e34b",
    "#ff8787", "#8ce99a", "#d0bfff", "#ffc078", "#99e9f2",
]

# Dark instrument-style plot so thin traces stay readable.
PLOT_BG = "#0f141a"
PLOT_FG = "#c9d1d9"
PLOT_GRID = "#8b98a5"


def peak_downsample(
    times: np.ndarray,
    values: np.ndarray,
    target_points: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return peak-preserving display arrays for ``values`` (channels x n).

    The ring buffer keeps every received sample; this helper only reduces the
    per-channel points handed to pyqtgraph. Each bucket emits its min and max
    with the actual sample timestamps, preserving transients.
    """
    channels, count = values.shape
    target = max(2, int(target_points))
    if count == 0:
        return (
            np.empty((channels, 0), dtype=np.float64),
            np.empty((channels, 0), dtype=np.float32),
        )
    if count <= target:
        x = np.broadcast_to(np.asarray(times, dtype=np.float64), (channels, count)).copy()
        return x, np.asarray(values, dtype=np.float32).copy()

    buckets = max(1, target // 2)
    step = max(1, int(np.ceil(count / buckets)))
    main_buckets = count // step
    tail = count - main_buckets * step
    out_columns = 2 * (main_buckets + (1 if tail else 0))
    if out_columns == 0:
        x = np.broadcast_to(np.asarray(times, dtype=np.float64), (channels, count)).copy()
        return x, np.asarray(values, dtype=np.float32).copy()

    x = np.empty((channels, out_columns), dtype=np.float64)
    y = np.empty((channels, out_columns), dtype=np.float32)
    times64 = np.asarray(times, dtype=np.float64)

    if main_buckets:
        used = main_buckets * step
        blocks = np.asarray(values[:, :used], dtype=np.float32).reshape(
            channels, main_buckets, step
        )
        tblocks = times64[:used].reshape(main_buckets, step)
        vmin = blocks.min(axis=2)
        vmax = blocks.max(axis=2)
        amin = blocks.argmin(axis=2)
        amax = blocks.argmax(axis=2)
        bucket_idx = np.arange(main_buckets)[None, :]
        xmin = tblocks[bucket_idx, amin]
        xmax = tblocks[bucket_idx, amax]
        first = amin <= amax
        columns = 2 * main_buckets
        x[:, 0:columns:2] = np.where(first, xmin, xmax)
        x[:, 1:columns:2] = np.where(first, xmax, xmin)
        y[:, 0:columns:2] = np.where(first, vmin, vmax)
        y[:, 1:columns:2] = np.where(first, vmax, vmin)

    if tail:
        used = main_buckets * step
        tail_values = np.asarray(values[:, used:], dtype=np.float32)
        tail_times = times64[used:]
        vmin = tail_values.min(axis=1)
        vmax = tail_values.max(axis=1)
        amin = tail_values.argmin(axis=1)
        amax = tail_values.argmax(axis=1)
        xmin = tail_times[amin]
        xmax = tail_times[amax]
        first = amin <= amax
        column = 2 * main_buckets
        x[:, column] = np.where(first, xmin, xmax)
        x[:, column + 1] = np.where(first, xmax, xmin)
        y[:, column] = np.where(first, vmin, vmax)
        y[:, column + 1] = np.where(first, vmax, vmin)

    return x, y


class TrendBuffer:
    """Fixed-capacity ring shared by all channels of one connection.

    Storage is mirrored in a doubled backing array so ``ordered()`` returns
    views over the full history without copying when the ring wraps.
    """

    def __init__(self, channels: int, capacity: int = 50_000) -> None:
        self.capacity = capacity
        self.channels = channels
        self.times = np.zeros(capacity * 2, dtype=np.float64)
        self.values = np.zeros((channels, capacity * 2), dtype=np.float32)
        self.head = 0
        self.count = 0
        self.version = 0

    def append(self, start: float, step: float, values: np.ndarray) -> None:
        frames = values.shape[0]
        if frames == 0:
            return
        if frames > self.capacity:
            values = values[-self.capacity:]
            start = start + (frames - self.capacity) * step
            frames = self.capacity
        indices = (np.arange(frames) + self.head) % self.capacity
        stamps = start + np.arange(frames) * step
        self.times[indices] = stamps
        self.times[indices + self.capacity] = stamps
        values_t = values.T
        self.values[:, indices] = values_t
        self.values[:, indices + self.capacity] = values_t
        self.head = (self.head + frames) % self.capacity
        self.count = min(self.capacity, self.count + frames)
        self.version += 1

    def ordered(self) -> tuple[np.ndarray, np.ndarray]:
        if self.count == 0:
            return np.empty(0), np.empty((self.channels, 0))
        start = (self.head - self.count) % self.capacity
        return (
            self.times[start:start + self.count],
            self.values[:, start:start + self.count],
        )

    @property
    def latest_time(self) -> float:
        if self.count == 0:
            return 0.0
        return float(self.times[(self.head - 1) % self.capacity])


class TrendWidget(QWidget):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        window_s: float = 5.0,
        metrics: TrendMetrics | None = None,
    ) -> None:
        super().__init__(parent)
        self.window_s = window_s
        self.metrics = metrics or TrendMetrics()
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
        self.metrics.configure_channels(self._names)
        self._curves = []
        self._visible = [True] * len(names)
        self._drawn = [False] * len(names)
        self._needs_redraw = True
        self._drawn_version = -1
        self.buffer = TrendBuffer(len(names), capacity=capacity or 50_000)
        self._paused = False
        self._follow = True
        self._cursor_label.setText("cursor: -")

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

    def _target_points(self) -> int:
        width = int(self.plot.width())
        if width <= 0:
            width = 640
        return max(600, min(1400, width))

    def redraw(self) -> None:
        if self.buffer is None or self._paused:
            return
        if not self._needs_redraw and self.buffer.version == self._drawn_version:
            return
        redraw_start = time.perf_counter()
        ordered_start = time.perf_counter()
        times, values = self.buffer.ordered()
        self.metrics.ordered.add(time.perf_counter() - ordered_start)
        if times.size == 0:
            self._needs_redraw = False
            self._drawn_version = self.buffer.version
            return
        latest = float(times[-1])
        first = int(np.searchsorted(times, latest - self.window_s, side="left"))
        if first > 0:
            first -= 1
        display_x, display_y = peak_downsample(
            times[first:], values[:, first:], self._target_points()
        )
        set_data_total = 0.0
        for index, curve in enumerate(self._curves):
            if self._visible[index]:
                started = time.perf_counter()
                curve.setData(display_x[index], display_y[index])
                elapsed = time.perf_counter() - started
                self.metrics.record_set_data(index, elapsed)
                set_data_total += elapsed
                self._drawn[index] = True
            elif self._drawn[index]:
                started = time.perf_counter()
                curve.setData([], [])
                elapsed = time.perf_counter() - started
                self.metrics.record_set_data(index, elapsed)
                set_data_total += elapsed
                self._drawn[index] = False
        self.metrics.set_data_total.add(set_data_total)
        if not self._follow:
            view_x, view_y = self.plot.getViewBox().viewRange()
            visible_start = float(times[first])
            if view_x[1] < visible_start or view_x[0] > latest:
                self._follow = True
            rows = [
                index
                for index, visible in enumerate(self._visible)
                if visible and index < display_y.shape[0]
            ]
            if rows:
                y_low = min(float(display_y[index].min()) for index in rows)
                y_high = max(float(display_y[index].max()) for index in rows)
                if view_y[1] < y_low or view_y[0] > y_high:
                    self.plot.setYRange(0, 4095, padding=0)
        if self._follow:
            self.plot.setXRange(max(0.0, latest - self.window_s), latest + 0.05, padding=0)
        self.metrics.redraw.add(time.perf_counter() - redraw_start)
        self.metrics.redraw_rate.mark(redraw_start)
        self._needs_redraw = False
        self._drawn_version = self.buffer.version

    def set_visible(self, index: int, visible: bool) -> None:
        if 0 <= index < len(self._visible):
            if self._visible[index] == visible:
                return
            self._visible[index] = visible
            if visible:
                self._needs_redraw = True
            elif index < len(self._curves) and self._drawn[index]:
                self._curves[index].setData([], [])
                self._drawn[index] = False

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
            self._needs_redraw = True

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
        view = self.plot.getViewBox()
        if not view.sceneBoundingRect().contains(position):
            return
        point = view.mapSceneToView(position)
        self._cursor_line.setPos(point.x())
        times, values = self.buffer.ordered()
        if times.size == 0:
            return
        index = int(np.searchsorted(times, point.x()))
        index = max(0, min(index, len(times) - 1))
        for channel, visible in enumerate(self._visible):
            if visible:
                self._cursor_label.setText(
                    f"cursor: {times[index]:.3f} s   {self._names[channel]} = "
                    f"{values[channel, index]:.0f}"
                )
                break

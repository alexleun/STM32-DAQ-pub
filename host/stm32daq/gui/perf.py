"""Lightweight GUI performance instrumentation.

The metrics are intentionally dependency-free and cheap enough to keep enabled
in normal runs: timing uses ``perf_counter`` around the existing redraw, block
handoff and status-polling paths. The benchmark script snapshots these values
without touching protocol, recording or acquisition code.
"""
from __future__ import annotations

import threading
import time
from collections import deque


class TimingStat:
    """Count/total/max/last accumulator for small elapsed-time measurements."""

    __slots__ = ("count", "total_s", "max_s", "last_s")

    def __init__(self) -> None:
        self.count = 0
        self.total_s = 0.0
        self.max_s = 0.0
        self.last_s = 0.0

    def reset(self) -> None:
        self.count = 0
        self.total_s = 0.0
        self.max_s = 0.0
        self.last_s = 0.0

    def add(self, seconds: float) -> None:
        elapsed = max(0.0, float(seconds))
        self.count += 1
        self.total_s += elapsed
        self.last_s = elapsed
        if elapsed > self.max_s:
            self.max_s = elapsed

    def snapshot(self) -> dict:
        mean_s = self.total_s / self.count if self.count else 0.0
        return {
            "count": self.count,
            "total_ms": round(self.total_s * 1000.0, 4),
            "mean_ms": round(mean_s * 1000.0, 4),
            "max_ms": round(self.max_s * 1000.0, 4),
            "last_ms": round(self.last_s * 1000.0, 4),
        }


class RateMeter:
    """Recent event timestamps for actual event rate and interval gaps."""

    def __init__(self, maxlen: int = 1024) -> None:
        self.maxlen = maxlen
        self._times: deque[float] = deque(maxlen=maxlen)

    def reset(self) -> None:
        self._times.clear()

    def mark(self, now: float | None = None) -> None:
        self._times.append(time.monotonic() if now is None else float(now))

    def snapshot(self) -> dict:
        if not self._times:
            return {
                "count": 0,
                "fps": 0.0,
                "mean_interval_ms": 0.0,
                "max_gap_ms": 0.0,
            }
        if len(self._times) == 1:
            return {
                "count": 1,
                "fps": 0.0,
                "mean_interval_ms": 0.0,
                "max_gap_ms": 0.0,
            }
        first = self._times[0]
        last = self._times[-1]
        span = last - first
        count = len(self._times)
        mean_interval = span / (count - 1) if span > 0 else 0.0
        max_gap = 0.0
        previous = first
        for current in list(self._times)[1:]:
            gap = current - previous
            if gap > max_gap:
                max_gap = gap
            previous = current
        return {
            "count": count,
            "fps": round((count - 1) / span, 3) if span > 0 else 0.0,
            "mean_interval_ms": round(mean_interval * 1000.0, 4),
            "max_gap_ms": round(max_gap * 1000.0, 4),
        }


class TrendMetrics:
    """Per-TrendWidget ordered()/setData()/redraw() measurements."""

    def __init__(self) -> None:
        self.ordered = TimingStat()
        self.redraw = TimingStat()
        self.set_data_total = TimingStat()
        self.redraw_rate = RateMeter()
        self._channel_names: list[str] = []
        self.set_data_channels: list[TimingStat] = []

    def configure_channels(self, names: tuple[str, ...] | list[str]) -> None:
        self._channel_names = list(names)
        self.set_data_channels = [TimingStat() for _ in self._channel_names]
        self.reset()

    def reset(self) -> None:
        self.ordered.reset()
        self.redraw.reset()
        self.set_data_total.reset()
        self.redraw_rate.reset()
        self.set_data_channels = [TimingStat() for _ in self._channel_names]

    def record_set_data(self, index: int, seconds: float) -> None:
        while len(self.set_data_channels) <= index:
            self.set_data_channels.append(TimingStat())
        self.set_data_channels[index].add(seconds)

    def snapshot(self) -> dict:
        channels = []
        for index, stat in enumerate(self.set_data_channels):
            name = (
                self._channel_names[index]
                if index < len(self._channel_names)
                else str(index)
            )
            item = stat.snapshot()
            item["name"] = name
            channels.append(item)
        return {
            "ordered": self.ordered.snapshot(),
            "redraw": self.redraw.snapshot(),
            "redraw_rate": self.redraw_rate.snapshot(),
            "set_data_total": self.set_data_total.snapshot(),
            "set_data_channels": channels,
        }


class GuiMetrics:
    """MainWindow refresh, status-polling and block handoff measurements."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.refresh = RateMeter()
        self.tick = TimingStat()
        self.poll_status = TimingStat()
        self.poll_status_request = TimingStat()
        self.poll_dio_request = TimingStat()
        self.block_callbacks = RateMeter(maxlen=4096)
        self.block_latency = TimingStat()
        self.block_callback = TimingStat()
        self._block_received = 0
        self._block_processed = 0
        self._block_gui_calls = 0
        self._block_backlog_max = 0

    def reset(self) -> None:
        with self._lock:
            self._block_received = 0
            self._block_processed = 0
            self._block_gui_calls = 0
            self._block_backlog_max = 0
            self.block_callbacks.reset()
            self.block_latency.reset()
            self.block_callback.reset()
        self.refresh.reset()
        self.tick.reset()
        self.poll_status.reset()
        self.poll_status_request.reset()
        self.poll_dio_request.reset()

    def record_refresh(self, now: float | None = None) -> None:
        self.refresh.mark(now)

    def record_tick(self, seconds: float) -> None:
        self.tick.add(seconds)

    def record_poll(self, total_s: float, status_s: float, dio_s: float) -> None:
        self.poll_status.add(total_s)
        if status_s > 0.0:
            self.poll_status_request.add(status_s)
        if dio_s > 0.0:
            self.poll_dio_request.add(dio_s)

    def record_block_received(self, now: float | None = None) -> float:
        stamp = time.monotonic() if now is None else float(now)
        with self._lock:
            self._block_received += 1
            backlog = self._block_received - self._block_processed
            if backlog > self._block_backlog_max:
                self._block_backlog_max = backlog
        return stamp

    def record_block_gui(
        self,
        *,
        processed_count: int = 1,
        enqueued_at: float | list[float] | tuple[float, ...] | None = None,
        duration_s: float | None = None,
        now: float | None = None,
    ) -> None:
        stamp = time.monotonic() if now is None else float(now)
        stamps = (
            list(enqueued_at)
            if isinstance(enqueued_at, (list, tuple))
            else ([] if enqueued_at is None else [enqueued_at])
        )
        with self._lock:
            self._block_gui_calls += 1
            self._block_processed += max(0, int(processed_count))
            for queued_at in stamps:
                self.block_latency.add(stamp - float(queued_at))
            if duration_s is not None:
                self.block_callback.add(duration_s)
            self.block_callbacks.mark(stamp)

    def snapshot(self) -> dict:
        with self._lock:
            block = {
                "received": self._block_received,
                "processed": self._block_processed,
                "gui_calls": self._block_gui_calls,
                "backlog": self._block_received - self._block_processed,
                "backlog_max": self._block_backlog_max,
                "callback_rate": self.block_callbacks.snapshot(),
                "latency": self.block_latency.snapshot(),
                "callback": self.block_callback.snapshot(),
            }
        return {
            "refresh": self.refresh.snapshot(),
            "tick": self.tick.snapshot(),
            "poll_status": self.poll_status.snapshot(),
            "poll_status_request": self.poll_status_request.snapshot(),
            "poll_dio_request": self.poll_dio_request.snapshot(),
            "blocks": block,
        }

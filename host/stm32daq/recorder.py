"""Recorder: session files behind a sink interface.

The recorder runs on its own thread so neither the socket receive path nor the
UI wait on disk. Data is never dropped silently: a full queue is counted and
surfaced. The default sink writes full-rate CSV plus the ``meta.json`` that makes
the CSV interpretable; a binary sink can be added without touching callers.
"""
from __future__ import annotations

import csv
import json
import os
import queue
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Protocol

from . import __version__
from .client import SampleBlock


class RecorderError(RuntimeError):
    """Raised when a session cannot be created or written."""


MIN_FREE_BYTES = 100 * 1024 * 1024


class Sink(Protocol):
    folder: Path

    def open(self, meta: dict) -> None: ...
    def set_anchor(self, t0_board_ms: int, started_at: float) -> None: ...
    def write(self, time_s: float, block: SampleBlock) -> None: ...
    def event(self, time_s: float, text: str) -> None: ...
    def close(self, final_meta: dict) -> None: ...


def _stamp(started_at: float) -> str:
    return datetime.fromtimestamp(started_at).strftime("%Y-%m-%d_%H%M%S")


def make_session_folder(root: Path, started_at: float, board: str) -> Path:
    base = f"{_stamp(started_at)}_{board}"
    candidate = root / base
    suffix = 2
    while candidate.exists():
        candidate = root / f"{base}_{suffix}"
        suffix += 1
    return candidate


def check_free_space(path: Path, minimum: int = MIN_FREE_BYTES) -> None:
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(path).free
    if free < minimum:
        raise RecorderError(
            f"not enough free space at {path}: {free / 1024 / 1024:.0f} MB available, "
            f"{minimum / 1024 / 1024:.0f} MB required"
        )


class CsvSink:
    """Writes data.csv, meta.json and events.log for one session."""

    def __init__(self, root: Path, *, flush_interval: float = 1.0) -> None:
        self.root = Path(root)
        self.flush_interval = flush_interval
        self.folder: Path | None = None
        self.meta: dict = {}
        self._data = None
        self._events = None
        self._indices: list[int] = []
        self._has_tick = False
        self._has_dio = False
        self._last_flush = 0.0
        self._lock = threading.Lock()

    def open(self, meta: dict) -> None:
        check_free_space(self.root)
        self.meta = json.loads(json.dumps(meta))  # deep copy
        started_at = _parse_started(meta["started_at"])
        self.folder = make_session_folder(self.root, started_at, meta["board"]["address"])
        self.folder.mkdir(parents=True, exist_ok=False)

        self._data = open(self.folder / "data.csv", "w", encoding="utf-8", newline="")
        self._events = open(self.folder / "events.log", "w", encoding="utf-8", newline="")

        columns = meta.get("csv", {}).get("columns") or ["time_s", "sequence", "frame"]
        csv_meta = meta.get("csv", {})
        self._has_tick = "tick" in columns
        self._has_dio = "DIO" in columns
        indices = csv_meta.get("indices")
        if indices is None:
            fixed = (4 if self._has_tick else 3) + (1 if self._has_dio else 0)
            rows = len(csv_meta.get("columns", [])) - fixed
            if rows <= 0:
                rows = int(meta.get("board", {}).get("channels", 0))
            indices = range(max(0, rows))
        self._indices = [int(index) for index in indices]
        csv.writer(self._data).writerow(columns)
        self._data.flush()
        self._write_meta()

    def set_anchor(self, t0_board_ms: int, started_at: float) -> None:
        self.meta["t0_board_ms"] = int(t0_board_ms)
        self.meta["started_at"] = datetime.fromtimestamp(started_at).astimezone().isoformat(
            timespec="seconds"
        )
        self._write_meta()

    def write(self, time_s: float, block: SampleBlock) -> None:
        assert self._data is not None
        step = 1.0 / block.sample_rate_hz
        first_tick = None
        if self._has_tick and block.sync_tick is not None:
            first_tick = block.sync_tick - block.frames + 1
        lines = []
        for index, frame in enumerate(block.values):
            values = ",".join(str(frame[channel]) for channel in self._indices)
            row = f"{time_s + index * step:.4f},{block.sequence},{index}"
            if self._has_tick:
                tick = "" if first_tick is None else str((first_tick + index) & 0xFFFFFFFF)
                row += f",{tick}"
            row += f",{values}"
            if self._has_dio:
                if block.dio is not None and index < len(block.dio):
                    row += f",{block.dio[index]:04x}"
                else:
                    row += ","
            lines.append(row + "\n")
        self._data.write("".join(lines))

        now = time.monotonic()
        if now - self._last_flush >= self.flush_interval:
            self._data.flush()
            self._last_flush = now

    def event(self, time_s: float, text: str) -> None:
        assert self._events is not None
        self._events.write(f"{time_s:.4f} {text}\n")
        self._events.flush()

    def close(self, final_meta: dict) -> None:
        if self._data is not None:
            self._data.flush()
            self._data.close()
            self._data = None
        if self._events is not None:
            self._events.flush()
            self._events.close()
            self._events = None
        self.meta.update(final_meta)
        self._write_meta()

    def _write_meta(self) -> None:
        assert self.folder is not None
        with self._lock:
            self.meta["app"] = {"name": "stm32daq", "version": __version__}
            temporary = self.folder / "meta.json.tmp"
            temporary.write_text(json.dumps(self.meta, indent=2), encoding="utf-8")
            os.replace(temporary, self.folder / "meta.json")


def _parse_started(value: str) -> float:
    return datetime.fromisoformat(value).timestamp()


class Recorder:
    """Owns a sink and a writer thread."""

    def __init__(self, sink: Sink, *, queue_size: int = 8192) -> None:
        self.sink = sink
        self.queue: queue.Queue = queue.Queue(maxsize=queue_size)
        self.lost = 0
        self.blocks = 0
        self.frames = 0
        self._thread: threading.Thread | None = None
        self._closed = False

    @property
    def folder(self) -> Path:
        return self.sink.folder

    def open(self, meta: dict) -> None:
        self.sink.open(meta)
        self._thread = threading.Thread(target=self._run, name="daq-recorder", daemon=True)
        self._thread.start()

    def set_anchor(self, t0_board_ms: int, started_at: float) -> None:
        self._put(("anchor", t0_board_ms, started_at))

    def submit(self, time_s: float, block: SampleBlock) -> None:
        self._put(("block", time_s, block))

    def event(self, time_s: float, text: str) -> None:
        self._put(("event", time_s, text))

    def _put(self, item: tuple) -> None:
        if self._closed:
            return
        try:
            self.queue.put_nowait(item)
        except queue.Full:
            self.lost += 1

    def _run(self) -> None:
        while True:
            item = self.queue.get()
            try:
                if item is None:
                    break
                kind = item[0]
                if kind == "block":
                    self.sink.write(item[1], item[2])
                    self.blocks += 1
                    self.frames += len(item[2].values)
                elif kind == "event":
                    self.sink.event(item[1], item[2])
                elif kind == "anchor":
                    self.sink.set_anchor(item[1], item[2])
            finally:
                self.queue.task_done()

    def close(self, final_meta: dict) -> dict:
        if self._closed:
            return final_meta
        self._closed = True
        if self._thread is not None:
            self.queue.put(None)
            self._thread.join(timeout=10.0)
            self._thread = None
        final = dict(final_meta)
        final["recorder"] = {"blocks": self.blocks, "frames": self.frames, "lost": self.lost}
        self.sink.close(final)
        return final

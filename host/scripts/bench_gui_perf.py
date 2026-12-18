"""Measure live GUI waveform performance with one or two real DAQ boards.

Examples:
    python host\\scripts\\bench_gui_perf.py --boards 192.168.1.50 --seconds 8
    python host\\scripts\\bench_gui_perf.py --boards 192.168.1.50 192.168.1.51 \\
        --refresh-ms 100 --seconds 8
    python host\\scripts\\bench_gui_perf.py --boards 192.168.1.50 --offscreen

The window runs the normal Qt event loop and live trend path. Metrics come from
the always-on lightweight instrumentation in stm32daq.gui.perf:
actual refresh FPS, TrendBuffer.ordered(), per-channel/total setData(),
TrendWidget.redraw(), STATUS/DIO polling blocking time, block callback rate and
backlog, plus process CPU time.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

if "--offscreen" in sys.argv:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
else:
    os.environ.setdefault("QT_QPA_PLATFORM", "windows")

HOST_ROOT = Path(__file__).resolve().parents[1]
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

# Keep benchmark config/lock isolated from the operator's real files.
_bench_tmp = Path(tempfile.mkdtemp(prefix="stm32daq-gui-bench-"))
os.environ.setdefault("STM32DAQ_CONFIG", str(_bench_tmp / "config.json"))
os.environ.setdefault("STM32DAQ_LOCK", str(_bench_tmp / "capture.lock"))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from stm32daq.gui.config import AppConfig  # noqa: E402
from stm32daq.gui.main_window import MainWindow  # noqa: E402


def _aggregate(snapshot: dict, seconds: float) -> dict:
    trends = snapshot.get("trends", {})
    window = snapshot.get("window", {})
    blocks = window.get("blocks", {})
    return {
        "boards": len(trends),
        "ordered_mean_ms": round(
            sum(t["ordered"]["mean_ms"] for t in trends.values()), 4
        ),
        "set_data_mean_ms": round(
            sum(t["set_data_total"]["mean_ms"] for t in trends.values()), 4
        ),
        "redraw_mean_ms": round(
            sum(t["redraw"]["mean_ms"] for t in trends.values()), 4
        ),
        "redraw_fps_total": round(
            sum(t["redraw_rate"]["fps"] for t in trends.values()), 3
        ),
        "blocks_received_hz": round(
            blocks.get("received", 0) / seconds if seconds > 0 else 0.0, 3
        ),
        "blocks_processed_hz": round(
            blocks.get("processed", 0) / seconds if seconds > 0 else 0.0, 3
        ),
        "block_gui_calls_hz": round(
            blocks.get("gui_calls", 0) / seconds if seconds > 0 else 0.0, 3
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--boards",
        nargs="+",
        default=["192.168.1.50"],
        help="board IPv4 address(es); pass two for a two-board run",
    )
    parser.add_argument("--seconds", type=float, default=8.0, help="measurement duration")
    parser.add_argument("--warmup", type=float, default=1.5, help="warmup before measuring")
    parser.add_argument("--refresh-ms", type=int, default=200, help="GUI refresh interval")
    parser.add_argument("--control-port", type=int, default=5000)
    parser.add_argument("--data-port", type=int, default=5001, help="first local UDP data port")
    parser.add_argument("--offscreen", action="store_true", help="use Qt offscreen platform")
    parser.add_argument("--output", help="optional JSON output path")
    args = parser.parse_args(argv)

    if len(args.boards) > 2:
        parser.error("this benchmark supports one or two boards")
    if args.seconds <= 0 or args.warmup < 0:
        parser.error("--seconds must be positive and --warmup non-negative")

    app = QApplication([sys.argv[0]])
    window = MainWindow(
        AppConfig(board=args.boards[0], capture_root=str(_bench_tmp / "captures")),
        control_port=args.control_port,
        data_port=args.data_port,
        refresh_ms=args.refresh_ms,
    )
    window.resize(1280, 800)
    window.show()

    connected: list[str] = []
    for index, board in enumerate(args.boards):
        if not window.connect_to(
            board,
            data_port=args.data_port + index,
            control_port=args.control_port,
        ):
            window.close()
            print(f"error: could not connect to {board}", file=sys.stderr)
            return 1
        connected.append(board)

    for entry in window.boards.values():
        reply = entry.interpreter.execute("stream start")
        if not reply.startswith("OK"):
            window._disconnect_client()
            window.close()
            print(f"error: stream start failed for {entry.board}: {reply}", file=sys.stderr)
            return 1

    state: dict = {}

    def begin_measure() -> None:
        window.reset_performance_metrics()
        state["wall0"] = time.perf_counter()
        state["cpu0"] = time.process_time()

    def finish() -> None:
        state["wall1"] = time.perf_counter()
        state["cpu1"] = time.process_time()
        snapshot = window.perf_snapshot()
        seconds = max(0.0, state["wall1"] - state["wall0"])
        cpu_seconds = max(0.0, state["cpu1"] - state["cpu0"])
        result = {
            "platform": app.platformName(),
            "refresh_ms": args.refresh_ms,
            "configured_refresh_fps": round(1000.0 / args.refresh_ms, 3),
            "seconds": round(seconds, 4),
            "boards": connected,
            "cpu_seconds": round(cpu_seconds, 4),
            "cpu_percent_one_core": round(
                (cpu_seconds / seconds * 100.0) if seconds > 0 else 0.0, 3
            ),
            "window": snapshot["window"],
            "trends": snapshot["trends"],
            "aggregate": _aggregate(snapshot, seconds),
        }
        state["result"] = result
        for entry in window.boards.values():
            try:
                entry.client.stop()
            except Exception:
                pass
        window._disconnect_client()
        window.close()
        app.quit()

    QTimer.singleShot(int(args.warmup * 1000), begin_measure)
    QTimer.singleShot(int((args.warmup + args.seconds) * 1000), finish)
    app.exec()

    result = state.get("result")
    if result is None:
        window.close()
        print("error: benchmark did not complete", file=sys.stderr)
        return 1
    text = json.dumps(result, indent=2)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

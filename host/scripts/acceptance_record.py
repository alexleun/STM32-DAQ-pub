"""Acceptance: record from a real board through the window's own code paths.

Runs the GUI offscreen so it can be automated, but everything below the widgets
is what the operator uses: connect, stream, record, mark, stop.

    python host\\scripts\\acceptance_record.py --board 192.168.1.51 --seconds 1800
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HOST_ROOT = Path(__file__).resolve().parents[1]
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from stm32daq.gui.config import AppConfig  # noqa: E402
from stm32daq.gui.main_window import MainWindow  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Acceptance recording through the GUI")
    parser.add_argument("--board", default="192.168.1.51")
    parser.add_argument("--seconds", type=float, default=1800.0)
    parser.add_argument("--out", default=None)
    parser.add_argument("--run-name", default="acceptance")
    args = parser.parse_args(argv)

    app = QApplication([sys.argv[0]])
    window = MainWindow(
        AppConfig(board=args.board, capture_root=args.out or ""),
        control_port=5000,
        data_port=5001,
    )
    window.resize(1280, 800)
    window.show()

    if not window.connect_to(args.board):
        print("FAIL: cannot connect", file=sys.stderr)
        return 1
    if not window.start_recording(args.run_name, operator="bench", note="30-minute acceptance"):
        print("FAIL: cannot record", file=sys.stderr)
        return 1

    folder = window.session.folder
    assert folder is not None
    print(f"recording -> {folder}", flush=True)

    started = time.monotonic()
    worst_stall = 0.0
    next_report = 60.0
    while True:
        elapsed = time.monotonic() - started
        if elapsed >= args.seconds:
            break
        tick = time.monotonic()
        app.processEvents()
        worst_stall = max(worst_stall, time.monotonic() - tick)
        if elapsed >= next_report:
            stats = window.client.snapshot()
            print(
                f"{elapsed:7.1f}s  blocks={stats.packets} pps={stats.pps:.1f} "
                f"invalid={stats.invalid} lost={stats.lost}",
                flush=True,
            )
            next_report += 60.0
        time.sleep(0.01)

    summary = window._stop_recording()
    stats = window.client.snapshot()
    window.close()

    counts = summary.get("counts", {})
    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        rows = sum(1 for _ in csv.reader(handle)) - 1
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))

    print()
    print(f"folder       : {folder}")
    print(f"blocks       : {counts.get('blocks', 0)}")
    print(f"frames       : {counts.get('frames', 0)}")
    print(f"csv rows     : {rows}")
    print(f"invalid      : {counts.get('invalid_packets', 0)}")
    print(f"lost         : {counts.get('lost_packets', 0)}")
    print(f"duration     : {summary.get('duration_s', 0.0):.1f} s")
    print(f"rate         : {stats.rate_hz} Hz")
    print(f"worst ui tick: {worst_stall * 1000:.0f} ms")
    print(f"meta status  : {meta.get('status')}")
    print(f"meta channels: {len(meta.get('channels', []))}")
    print(f"meta t0      : {meta.get('t0_board_ms')}")

    ok = (
        rows == counts.get("frames", -1)
        and counts.get("invalid_packets", 1) == 0
        and meta.get("status") == "complete"
        and len(meta.get("channels", [])) == 17
        and worst_stall < 0.5
    )
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Acceptance: the window survives a stream interruption and resumes.

Run this against a board, then make the board stop and resume sending (for
example `debug linkdown` / `debug linkup` on the serial console) during the
window. The script prints a one-second timeline and passes when it sees a silent
second followed by a recovered one.

    python host\\scripts\\acceptance_recovery.py --board 192.168.1.51 --seconds 40
"""
from __future__ import annotations

import argparse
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
    parser = argparse.ArgumentParser(description="Acceptance: interruption and recovery")
    parser.add_argument("--board", default="192.168.1.51")
    parser.add_argument("--seconds", type=float, default=40.0)
    args = parser.parse_args(argv)

    app = QApplication([sys.argv[0]])
    window = MainWindow(AppConfig(board=args.board), control_port=5000, data_port=5001)
    window.resize(1000, 700)
    window.show()
    if not window.connect_to(args.board):
        print("FAIL: cannot connect", file=sys.stderr)
        return 1
    if not window.start_stream():
        print("FAIL: cannot start the stream", file=sys.stderr)
        return 1

    silent_seen = False
    recovered = False
    previous = 0
    started = time.monotonic()
    while time.monotonic() - started < args.seconds:
        time.sleep(1.0)
        app.processEvents()
        stats = window.client.snapshot()
        per_second = stats.packets - previous
        previous = stats.packets
        if per_second == 0:
            silent_seen = True
        elif silent_seen:
            recovered = True
            if recovered:
                print("recovery observed; ending the watch early", flush=True)
                break
        print(
            f"{time.monotonic() - started:5.0f}s  packets/s={per_second:4d} "
            f"silent={stats.silent_s:5.2f}s connected={stats.connected}",
            flush=True,
        )

    window._disconnect_client()
    window.close()

    print(f"silent period seen: {silent_seen}")
    print(f"recovered: {recovered}")
    ok = silent_seen and recovered
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

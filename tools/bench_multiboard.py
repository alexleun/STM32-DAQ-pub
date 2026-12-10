"""Two-board bench check: stream and record both boards in one window.

Run offscreen, like the GUI tests, so no window has to stay on screen.
"""
import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TMP = Path(tempfile.gettempdir())
os.environ.setdefault("STM32DAQ_CONFIG", str(TMP / "opencode" / "bench-mb-config.json"))
os.environ.setdefault("STM32DAQ_LOCK", str(TMP / "opencode" / "bench-mb.lock"))

from PySide6.QtWidgets import QApplication

from stm32daq.gui.config import AppConfig
from stm32daq.gui.main_window import MainWindow

BOARDS = [("192.168.1.50", 5001), ("192.168.1.51", 5002)]


def pump(app, seconds, status=None):
    deadline = time.monotonic() + seconds
    next_report = time.monotonic()
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
        if status is not None and time.monotonic() >= next_report:
            next_report += 30.0
            print(status(), flush=True)


def select_board(window: MainWindow, board: str) -> None:
    for row in range(window.tabs.count()):
        if window.tabs.tabData(row) == board:
            window.tabs.setCurrentIndex(row)
            QApplication.processEvents()
            return


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--out", default=str(TMP / "opencode" / "mb-captures"))
    args = parser.parse_args()

    app = QApplication([])
    window = MainWindow(
        AppConfig(board=BOARDS[0][0], capture_root=args.out), control_port=5000
    )
    try:
        for board, port in BOARDS:
            if not window.connect_to(board, data_port=port):
                print(f"FAIL connect {board}", flush=True)
                return 1
            print(f"connected {board} on local UDP {port}", flush=True)

        # Start both streams and both recordings.
        for board, _port in BOARDS:
            select_board(window, board)
            if not window.start_stream():
                print(f"FAIL stream {board}", flush=True)
                return 1
            if not window.start_recording(f"bench-{board}"):
                print(f"FAIL record {board}", flush=True)
                return 1
            print(f"streaming+recording {board}", flush=True)

        def status() -> str:
            parts = []
            for board, _port in BOARDS:
                entry = window.boards[board]
                stats = entry.client.snapshot()
                parts.append(
                    f"{board} pps={stats.pps:.0f} lost={stats.lost} "
                    f"invalid={stats.invalid} elapsed={entry.session.elapsed_s:.1f}s"
                )
            return " | ".join(parts)

        pump(app, args.seconds, status)

        sessions = {
            board: window.boards[board].session.folder for board, _ in BOARDS
        }
        summaries = {}
        for board, _port in BOARDS:
            select_board(window, board)
            summaries[board] = window._stop_recording()

        failed = False
        for board, _port in BOARDS:
            entry = window.boards[board]
            stats = entry.client.snapshot()
            summary = summaries[board]
            counts = summary.get("counts", {})
            folder = sessions[board]
            print(
                f"RESULT {board} folder={folder} blocks={counts.get('blocks', 0)} "
                f"frames={counts.get('frames', 0)} "
                f"invalid={counts.get('invalid_packets', 0)} "
                f"lost={counts.get('lost_packets', 0)} "
                f"pps={stats.pps:.1f} duration={summary.get('duration_s', 0):.1f}s",
                flush=True,
            )
            if counts.get("invalid_packets", 0) or counts.get("blocks", 0) == 0:
                failed = True
            if folder is None or not (folder / "meta.json").exists():
                failed = True

        folders = set(sessions.values())
        if len(folders) != 2 or None in folders:
            print(f"FAIL folders are not independent: {folders}", flush=True)
            failed = True
        print("BENCH:", "FAIL" if failed else "PASS", flush=True)
        return 1 if failed else 0
    finally:
        window.close()
        app.processEvents()


if __name__ == "__main__":
    sys.exit(main())

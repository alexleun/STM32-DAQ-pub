"""Render the window in demo mode and save a screenshot.

Used for the documentation and the README; it needs no board:

    python host\\scripts\\screenshot.py docs\\images\\host-app.png
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

HOST_ROOT = Path(__file__).resolve().parents[1]
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from stm32daq.gui.config import AppConfig  # noqa: E402
from stm32daq.gui.main_window import MainWindow  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    target = Path(argv[0] if argv else "host-app.png")
    target.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication([sys.argv[0]])
    window = MainWindow(AppConfig(board="127.0.0.1"), control_port=0, data_port=5001)
    window.resize(1280, 800)
    window.show()
    if not window.start_demo():
        return 1
    window.start_stream()

    deadline = time.monotonic() + 6.0
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    window.trend.redraw()
    app.processEvents()

    saved = window.grab().save(str(target))
    window.close()
    print(f"{'saved' if saved else 'failed'}: {target}")
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())

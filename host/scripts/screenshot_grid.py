"""Render the window in Grid mode with two demo boards.

    python host\\scripts\\screenshot_grid.py docs\\images\\host-app-grid.png
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")
TMP = Path(tempfile.gettempdir()) / "opencode" / "screenshot-grid"
TMP.mkdir(parents=True, exist_ok=True)
os.environ["STM32DAQ_CONFIG"] = str(TMP / "config.json")
os.environ["STM32DAQ_LOCK"] = str(TMP / "lock")

HOST_ROOT = Path(__file__).resolve().parents[1]
if str(HOST_ROOT) not in sys.path:
    sys.path.insert(0, str(HOST_ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from stm32daq.gui.config import AppConfig  # noqa: E402
from stm32daq.gui.main_window import MainWindow  # noqa: E402
from stm32daq.sim import Simulator  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    target = Path(argv[0] if argv else "host-app-grid.png")
    target.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication([sys.argv[0]])
    sim_a = Simulator(host="0.0.0.0", control_port=0, data_port=5001).start()
    sim_b = Simulator(host="0.0.0.0", control_port=0, data_port=5002).start()
    window = MainWindow(
        AppConfig(board="127.0.0.1", capture_root=str(TMP)), control_port=0, data_port=5001
    )
    try:
        window.resize(1280, 800)
        window.show()
        if not window.connect_to(
            "127.0.0.1", control_port=sim_a.control_port, data_port=5001
        ):
            return 1
        if not window.connect_to(
            "127.0.0.2", control_port=sim_b.control_port, data_port=5002
        ):
            return 1
        window._set_view_mode("grid")
        window._set_grid_columns(2)
        window.start_stream()
        window.tabs.setCurrentIndex(0)
        app.processEvents()
        window.start_stream()

        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        window.view_area.redraw(window._overlay_boards())
        app.processEvents()
        saved = window.grab().save(str(target))
        print(f"{'saved' if saved else 'failed'}: {target}")
        return 0 if saved else 1
    finally:
        window.close()
        sim_a.stop()
        sim_b.stop()


if __name__ == "__main__":
    raise SystemExit(main())

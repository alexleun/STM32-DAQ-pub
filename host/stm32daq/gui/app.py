"""Application entry point for the window."""
from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from ..pidlock import LockError, PidLock
from .config import load
from .main_window import MainWindow


def run(
    *,
    board: str | None = None,
    control_port: int = 5000,
    data_port: int = 5001,
    smoke_seconds: float = 0.0,
) -> int:
    if smoke_seconds <= 0 and "--smoke" in sys.argv:
        index = sys.argv.index("--smoke")
        try:
            smoke_seconds = float(sys.argv[index + 1]) if index + 1 < len(sys.argv) else 3.0
        except ValueError:
            smoke_seconds = 3.0

    application = QApplication.instance() or QApplication([sys.argv[0]])
    application.setApplicationName("STM32-DAQ")

    lock = PidLock()
    try:
        lock.acquire()
    except LockError as exc:
        QMessageBox.critical(None, "STM32-DAQ", str(exc))
        return 1

    config = load()
    if board:
        config.board = board
    config.data_port = data_port

    window = MainWindow(config, control_port=control_port, data_port=data_port)
    window.show()
    if smoke_seconds > 0:
        QTimer.singleShot(int(smoke_seconds * 1000), window.close)
    try:
        return int(application.exec())
    finally:
        lock.release()

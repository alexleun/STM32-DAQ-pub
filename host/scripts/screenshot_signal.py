"""Render the signal-generator dialog for the documentation.

    python host\\scripts\\screenshot_signal.py docs\\images\\signal-generator.png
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

from stm32daq.gui.signal import SignalDialog  # noqa: E402

STATUS = "SIG state=off wave=sine freq=1000.000 amp=1241 offset=2048"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    target = Path(argv[0] if argv else "signal-generator.png")
    target.parent.mkdir(parents=True, exist_ok=True)

    app = QApplication([sys.argv[0]])
    dialog = SignalDialog(lambda command: STATUS if not command else "OK " + STATUS)
    dialog.resize(460, 260)
    dialog.show()
    deadline = time.monotonic() + 0.4
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    saved = dialog.grab().save(str(target))
    dialog.close()
    print(f"{'saved' if saved else 'failed'}: {target}")
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())

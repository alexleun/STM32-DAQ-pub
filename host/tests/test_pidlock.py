from __future__ import annotations

import os
from pathlib import Path

import pytest

from stm32daq.pidlock import LockError, PidLock


def test_second_acquirer_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "capture.lock"
    first = PidLock(path)
    first.acquire()
    try:
        with pytest.raises(LockError, match="another capture"):
            PidLock(path).acquire()
    finally:
        first.release()

    second = PidLock(path)
    second.acquire()
    second.release()
    assert not path.exists()


def test_stale_lock_is_replaced(tmp_path: Path) -> None:
    path = tmp_path / "capture.lock"
    path.write_text("999999\n", encoding="ascii")

    lock = PidLock(path)
    lock.acquire()
    assert path.read_text(encoding="ascii").strip() == str(os.getpid())
    lock.release()


def test_live_owner_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "capture.lock"
    path.write_text(f"{os.getpid()}\n", encoding="ascii")

    with pytest.raises(LockError, match=str(os.getpid())):
        PidLock(path).acquire()

"""Single-owner lock for the UDP data port.

Only one process can usefully receive samples on port 5001, so the window and a
CLI capture take the same lock. A lock file left behind by a crashed process is
detected by its PID and replaced.
"""
from __future__ import annotations

import os
from pathlib import Path

from .paths import lock_path


class LockError(RuntimeError):
    """Raised when another live process owns the capture port."""


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        process_query_limited_information = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(
            process_query_limited_information, False, pid
        )
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class PidLock:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else lock_path()
        self.pid = os.getpid()
        self._held = False

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                owner = self._read_owner()
                if owner is not None and _pid_alive(owner):
                    raise LockError(
                        f"another capture is running (pid {owner}); close it first"
                    ) from None
                try:
                    self.path.unlink()
                except OSError as exc:
                    raise LockError(f"cannot remove stale lock {self.path}: {exc}") from exc
                continue
            with os.fdopen(descriptor, "w", encoding="ascii") as handle:
                handle.write(f"{self.pid}\n")
            self._held = True
            return
        raise LockError(f"cannot acquire {self.path}")

    def release(self) -> None:
        if not self._held:
            return
        self._held = False
        if self._read_owner() == self.pid:
            try:
                self.path.unlink()
            except OSError:
                pass

    def _read_owner(self) -> int | None:
        try:
            text = self.path.read_text(encoding="ascii").strip()
        except OSError:
            return None
        try:
            return int(text.splitlines()[0])
        except (ValueError, IndexError):
            return None

    def __enter__(self) -> "PidLock":
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()

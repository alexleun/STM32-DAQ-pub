"""Where the application keeps its files.

Config lives in ``%APPDATA%`` and logs in ``%LOCALAPPDATA%`` so the exe folder
can stay read-only. Captures default to the user's Documents folder.
"""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "STM32DAQ"


def appdata_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def localappdata_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return appdata_dir() / "config.json"


def log_dir() -> Path:
    path = localappdata_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def lock_path() -> Path:
    override = os.environ.get("STM32DAQ_LOCK")
    return Path(override) if override else appdata_dir() / "capture.lock"


def default_capture_root() -> Path:
    documents = Path.home() / "Documents"
    return documents / "STM32-DAQ" / "captures"


def resolve_capture_root(value: str | None = None) -> Path:
    if value:
        path = Path(value).expanduser()
    else:
        path = default_capture_root()
    path.mkdir(parents=True, exist_ok=True)
    return path

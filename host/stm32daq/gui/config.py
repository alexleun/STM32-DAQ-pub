from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from ..paths import config_path


@dataclass
class AppConfig:
    board: str = "192.168.1.50"
    data_port: int = 5001
    operator: str = ""
    capture_root: str = ""
    geometry: str = ""
    window_state: str = ""


def config_file() -> Path:
    override = os.environ.get("STM32DAQ_CONFIG")
    return Path(override) if override else config_path()


def load() -> AppConfig:
    path = config_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppConfig()
    allowed = {field.name for field in fields(AppConfig)}
    return AppConfig(**{key: value for key, value in data.items() if key in allowed})


def save(config: AppConfig) -> None:
    path = config_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(config), indent=2), encoding="utf-8")

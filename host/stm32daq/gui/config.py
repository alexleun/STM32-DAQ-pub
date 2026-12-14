from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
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
    channel_names: dict[str, str] = field(default_factory=dict)
    temp_offset_c: float = 0.0
    channel_formats: dict[str, dict] = field(default_factory=dict)
    channel_visible: dict[str, bool] = field(default_factory=dict)
    board_channels: dict[str, dict] = field(default_factory=dict)
    splitter_sizes: list[int] = field(default_factory=list)
    sig_wave: str = "sine"
    sig_freq: float = 1000.0
    sig_amp: int = 1241
    sig_offset: int = 2048
    view_mode: str = "tabs"
    grid_columns: int = 0
    overlay_channel: str = ""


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

from __future__ import annotations

from stm32daq.gui.config import AppConfig, config_file, load, save


def test_config_round_trip(tmp_path) -> None:
    config = AppConfig(
        board="192.168.1.51",
        operator="alex",
        capture_root=str(tmp_path),
        channel_names={"A0": "Pump inlet", "A1": "Bearing"},
        temp_offset_c=1.5,
        channel_formats={"A0": {"scale": 0.0061, "offset": -2.0, "unit": "bar", "decimals": 2}},
        channel_visible={"A2": False},
        board_channels={"192.168.1.51": {"visible": {"A0": False}, "log": {"A1": False}}},
        splitter_sizes=[500, 160],
        sig_wave="triangle",
        sig_freq=250.0,
        sig_amp=1500,
        sig_offset=1800,
        view_mode="grid",
        grid_columns=2,
        overlay_channel="A2",
    )
    save(config)

    loaded = load()
    assert loaded.board == "192.168.1.51"
    assert loaded.operator == "alex"
    assert loaded.capture_root == str(tmp_path)
    assert loaded.channel_names == {"A0": "Pump inlet", "A1": "Bearing"}
    assert loaded.temp_offset_c == 1.5
    assert loaded.channel_formats["A0"]["unit"] == "bar"
    assert loaded.channel_visible == {"A2": False}
    assert loaded.board_channels["192.168.1.51"]["log"] == {"A1": False}
    assert loaded.splitter_sizes == [500, 160]
    assert loaded.sig_wave == "triangle"
    assert loaded.sig_freq == 250.0
    assert loaded.sig_amp == 1500
    assert loaded.sig_offset == 1800
    assert loaded.view_mode == "grid"
    assert loaded.grid_columns == 2
    assert loaded.overlay_channel == "A2"


def test_missing_config_uses_defaults(tmp_path) -> None:
    path = config_file()
    if path.exists():
        path.unlink()
    assert load().board == "192.168.1.50"


def test_malformed_config_is_ignored() -> None:
    config_file().write_text("{not json", encoding="utf-8")
    assert load().board == "192.168.1.50"

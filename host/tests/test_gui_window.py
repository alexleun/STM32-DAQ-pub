from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import pytest

from stm32daq.client import ClientStats
from stm32daq.gui.config import AppConfig, load
from stm32daq.gui.main_window import MainWindow


def pump(app, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture()
def window(qapp):
    window = MainWindow(AppConfig(board="127.0.0.1"), control_port=0, data_port=5001)
    window.resize(1000, 700)
    yield window
    window._disconnect_client()
    if window.simulator is not None:
        window.simulator.stop()
        window.simulator = None
    window.close()


def test_window_builds_and_saves_geometry(qapp) -> None:
    window = MainWindow(AppConfig(board="127.0.0.1"), control_port=0, data_port=5001)
    window.resize(1000, 700)
    assert window.act_record.text() == "Record"
    assert window.channels.rowCount() == 0

    window.save_settings()
    window.close()

    config = load()
    assert config.geometry
    assert config.window_state


def test_demo_streams_and_updates_dashboard(window: MainWindow, qapp) -> None:
    assert window.start_demo()
    assert window.client is not None
    assert window.trend.curve_count == 17
    assert window.channels.rowCount() == 17
    assert window.numeric.channel_count == 17

    assert window.start_stream()
    pump(qapp, 1.5)
    qapp.processEvents()

    assert window._last_block is not None
    stats = window.client.snapshot()
    assert stats.packets > 10
    assert stats.invalid == 0
    assert window._labels["pps"].text() != "pps=0"
    assert window._labels["rate"].text() == "rate=10000"
    assert window._labels["vref"].text().startswith("vref=")
    assert window._labels["vref"].text() != "vref=-"
    assert window._labels["temp"].text().endswith("C")
    assert window.numeric.value_text(16).endswith("°C")


def test_invalid_packets_raise_a_visible_warning(window: MainWindow) -> None:
    clean = ClientStats(
        packets=10,
        frames=400,
        invalid=0,
        lost=0,
        pps=250.0,
        rate_hz=10000,
        silent_s=0.0,
        link_up=True,
        board_tx=10,
        connected=True,
    )
    window._apply_stats(clean)
    assert window._labels["invalid"].text() == "invalid=0"
    assert window._labels["invalid"].styleSheet() == ""
    assert window._labels["gap"].text() == "gap=0"

    dirty = ClientStats(
        packets=10,
        frames=400,
        invalid=3,
        lost=1,
        pps=250.0,
        rate_hz=10000,
        silent_s=0.0,
        link_up=True,
        board_tx=10,
        connected=True,
    )
    window._apply_stats(dirty)
    assert window._labels["invalid"].text() == "INVALID 3"
    assert "c0392b" in window._labels["invalid"].styleSheet()


def test_timeline_gap_label_is_separate_from_lost(window: MainWindow) -> None:
    stats = ClientStats(
        packets=10,
        frames=400,
        invalid=0,
        lost=2,
        pps=250.0,
        rate_hz=10000,
        silent_s=0.0,
        link_up=True,
        board_tx=10,
        connected=True,
        sync_gaps=3,
        missing_frames=120,
        timeline_unknown=1,
        timeline_restarts=1,
    )
    window._apply_stats(stats)
    assert window._labels["lost"].text() == "lost=2"
    assert window._labels["gap"].text() == "gap=3+?1"
    tip = window._labels["gap"].toolTip()
    assert "missing_frames=120" in tip
    assert "unknown=1" in tip
    assert "restarts=1" in tip


def test_console_changes_rate_and_reports_status(window: MainWindow, qapp) -> None:
    assert window.start_demo()
    assert window.start_stream()
    pump(qapp, 0.5)

    refused = window.console.run_command("rate 5000")
    assert refused == "ERR RATE BUSY"

    window.console.run_command("stream stop")
    reply = window.console.run_command("rate 5000")
    assert reply == "OK RATE 5000"
    window.console.run_command("stream start")
    pump(qapp, 0.5)
    assert window.simulator is not None
    assert window.simulator.rate_hz == 5000

    status = window.console.run_command("status")
    assert "stream=on" in status
    assert "recording=off" in status

    window.console.run_command("wat")
    assert "ERR unknown" in window.console.output.toPlainText()


def test_recording_and_marker_produce_a_session(window: MainWindow, qapp) -> None:
    assert window.start_demo()
    assert window.start_recording("gui-run", operator="alex", note="bench")
    pump(qapp, 1.2)

    folder = window.session.folder
    assert folder is not None and folder.exists()

    when = window.add_marker("valve opened")
    assert when is not None
    pump(qapp, 0.4)

    summary = window._stop_recording()
    counts = summary["counts"]
    assert counts["blocks"] > 0
    assert counts["invalid_packets"] == 0

    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 1 + counts["frames"]

    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "complete"
    assert meta["run"]["name"] == "gui-run"
    assert meta["run"]["operator"] == "alex"
    assert meta["channels"][16]["name"] == "TEMP"

    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "mark valve opened" in events


def test_channel_alias_applies_to_all_views(window: MainWindow, qapp) -> None:
    assert window.start_demo()
    window.config.channel_names["A0"] = "Pump inlet"
    window._apply_channel_name(0)

    assert window.channels.item(0, 3).text() == "Pump inlet"
    assert window.numeric._name_labels[0].text() == "Pump inlet"
    assert window.trend._names[0] == "Pump inlet"


def test_custom_channel_format_is_applied(window: MainWindow, qapp) -> None:
    window.config.channel_formats["A0"] = {
        "scale": 0.01,
        "offset": 0.0,
        "unit": "bar",
        "decimals": 2,
    }
    assert window.start_demo()
    assert window.start_stream()
    pump(qapp, 1.0)

    assert window._format_text(0, 1000) == "10.00 bar"
    assert window.channels.item(0, 4).text().endswith(" bar")
    assert window.numeric.value_text(0).endswith(" bar")


def test_scaling_action_persists(window: MainWindow, qapp, monkeypatch) -> None:
    from PySide6.QtWidgets import QDialog

    from stm32daq.gui import main_window as mw
    from stm32daq.units import ChannelFormat

    assert window.start_demo()

    class FakeDialog:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def exec(self) -> int:
            return QDialog.Accepted

        def result_formats(self) -> dict:
            return {"A0": ChannelFormat(0.01, 0.0, "bar", 2)}

    monkeypatch.setattr(mw, "ChannelScalingDialog", FakeDialog)
    window._open_scaling()

    assert window.config.channel_formats["A0"]["unit"] == "bar"
    assert window._format_text(0, 1000) == "10.00 bar"


def test_hidden_channel_is_restored(window: MainWindow, qapp) -> None:
    window.config.board_channels["127.0.0.1"] = {"visible": {"A0": False}}
    assert window.start_demo()

    assert not window.channels.is_visible(0)
    assert not window.trend.is_visible(0)
    assert not window.numeric.is_visible(0)

    window._show_all_channels()
    assert window.channels.is_visible(0)
    assert window.trend.is_visible(0)
    assert window.numeric.is_visible(0)
    assert window.config.board_channels["127.0.0.1"] == {}


def test_splitter_size_is_saved(window: MainWindow, qapp) -> None:
    window.show()
    window.splitter.setSizes([420, 200])
    qapp.processEvents()
    sizes = window.splitter.sizes()
    window.save_settings()

    assert load().splitter_sizes == sizes


def test_sidebar_can_be_restored_after_closing(window: MainWindow, qapp) -> None:
    window.show()
    window.numeric_dock.close()
    qapp.processEvents()
    assert not window.numeric_dock.isVisible()

    window.numeric_dock.toggleViewAction().trigger()
    qapp.processEvents()
    assert window.numeric_dock.isVisible()


def test_record_action_is_disabled_before_connect(qapp) -> None:
    window = MainWindow(AppConfig(board="127.0.0.1"), control_port=0, data_port=5001)
    assert not window.act_record.isEnabled()
    assert not window.act_start.isEnabled()
    window.close()

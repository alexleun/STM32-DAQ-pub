from __future__ import annotations

import sys

from PySide6.QtWidgets import QTableWidgetItem

from stm32daq import netcheck as core
from stm32daq.gui.netcheckdialog import NetworkDialog, list_adapters, program_path


def test_adapter_enumeration_returns_adapter_objects(qapp) -> None:
    adapters = list_adapters()
    for adapter in adapters:
        assert isinstance(adapter, core.Adapter)
        assert adapter.name
        assert adapter.address


def test_diagnosis_panel_states(qapp) -> None:
    dialog = NetworkDialog("192.168.1.51")
    matching = [core.Adapter("Ethernet", "192.168.1.106", 24, True)]
    mismatched = [core.Adapter("Ethernet", "169.254.10.20", 16, True)]

    dialog.set_diagnosis(acknowledged=True, packets=0, adapters=matching)
    assert dialog.diagnosis is not None
    assert dialog.diagnosis.state == "blocked_inbound"
    assert "Firewall" in dialog.summary.text()

    dialog.set_diagnosis(acknowledged=False, packets=0, adapters=mismatched)
    assert dialog.diagnosis.state == "adapter_mismatch"
    assert "subnet" in dialog.summary.text()

    dialog.set_diagnosis(acknowledged=True, packets=20, adapters=matching)
    assert dialog.diagnosis.state == "ok"
    assert "Streaming" in dialog.summary.text()


def test_firewall_command_is_shown(qapp) -> None:
    dialog = NetworkDialog("192.168.1.51")
    dialog.show_firewall()
    text = dialog.command.toPlainText()
    assert "netsh advfirewall" in text
    assert "localport=5001-5010" in text


def test_program_path_uses_real_windows_interpreter() -> None:
    path = program_path()
    assert path.lower().endswith("python.exe")
    if sys.platform == "win32":
        assert path == getattr(sys, "_base_executable", sys.executable)
    else:
        assert path == sys.executable


def test_static_ip_command_uses_editable_host_address(qapp) -> None:
    dialog = NetworkDialog("192.168.1.51")
    dialog.table.setRowCount(1)
    for column, text in enumerate(["Ethernet", "192.168.1.102", "192.168.1.0/24", "yes"]):
        dialog.table.setItem(0, column, QTableWidgetItem(text))
    dialog.table.selectRow(0)

    assert dialog.host_ip.text() == "192.168.1.100"
    dialog.host_ip.setText("192.168.1.102")
    dialog.show_static_ip()
    assert "static 192.168.1.102 255.255.255.0" in dialog.command.toPlainText()

    dialog.host_ip.setText("192.160.1.102")
    dialog.show_static_ip()
    assert "netsh" not in dialog.command.toPlainText()
    assert "subnet" in dialog.command.toPlainText()

    dialog.host_ip.setText("192.168.1.51")
    dialog.show_static_ip()
    assert "netsh" not in dialog.command.toPlainText()

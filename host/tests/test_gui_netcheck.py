from __future__ import annotations

from stm32daq import netcheck as core
from stm32daq.gui.netcheckdialog import NetworkDialog, list_adapters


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

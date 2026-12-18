from __future__ import annotations

from stm32daq import netcheck
from stm32daq.sim import Simulator


def adapters():
    return [
        netcheck.Adapter("Ethernet", "192.168.1.106", 24, True),
        netcheck.Adapter("Wi-Fi", "10.0.0.5", 24, True),
        netcheck.Adapter("Ethernet 2", "169.254.10.20", 16, True),
    ]


def test_healthy_stream() -> None:
    result = netcheck.diagnose(
        board_ip="192.168.1.51", adapters=adapters(), acknowledged=True, packets=10
    )
    assert result.state == "ok"
    assert "Streaming" in result.message


def test_blocked_inbound() -> None:
    result = netcheck.diagnose(
        board_ip="192.168.1.51", adapters=adapters(), acknowledged=True, packets=0
    )
    assert result.state == "blocked_inbound"
    assert "Firewall" in result.message
    assert "firewall" in result.action.lower()


def test_adapter_mismatch() -> None:
    result = netcheck.diagnose(
        board_ip="192.168.1.51",
        adapters=[netcheck.Adapter("Ethernet", "169.254.10.20", 16, True)],
        acknowledged=False,
        packets=0,
    )
    assert result.state == "adapter_mismatch"
    assert "169" not in result.message  # talks about the board's subnet, not the APIPA address
    assert "192.168.1.100" in result.action
    assert "any free host address" in result.action


def test_host_address_suggestions_and_validation() -> None:
    assert netcheck.suggest_host_address("192.168.1.50") == "192.168.1.100"
    assert netcheck.suggest_host_address("192.168.1.100") == "192.168.1.101"
    assert netcheck.host_address_in_subnet("192.168.1.50", "192.168.1.102")
    assert not netcheck.host_address_in_subnet("192.168.1.50", "192.168.1.50")
    assert not netcheck.host_address_in_subnet("192.168.1.50", "192.160.1.102")
    assert not netcheck.host_address_in_subnet("192.168.1.50", "not-an-ip")


def test_unreachable() -> None:
    result = netcheck.diagnose(
        board_ip="192.168.1.51", adapters=adapters(), acknowledged=False, packets=0
    )
    assert result.state == "unreachable"


def test_commands_are_exact() -> None:
    assert netcheck.firewall_command(r"C:\Apps\STM32-DAQ.exe") == (
        'netsh advfirewall firewall add rule name="STM32-DAQ" dir=in action=allow '
        'program="C:\\Apps\\STM32-DAQ.exe" enable=yes protocol=UDP localport=5001-5010'
    )
    assert netcheck.static_ip_commands("Ethernet", "192.168.1.106") == [
        'netsh interface ipv4 set address name="Ethernet" static 192.168.1.106 255.255.255.0'
    ]


def test_cidr_addresses() -> None:
    hosts = netcheck.cidr_addresses("192.168.1.0/30")
    assert hosts == ["192.168.1.1", "192.168.1.2"]


def test_scan_finds_simulator_on_loopback() -> None:
    with Simulator(control_port=0).start() as sim:
        found = netcheck.scan(
            ["127.0.0.1"], port=sim.control_port, timeout=1.0
        )
    assert len(found) == 1
    assert found[0].channels == 17
    assert found[0].proto == 6

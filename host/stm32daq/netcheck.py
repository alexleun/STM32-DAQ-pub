"""Network path diagnostics for the isolated-LAN deployment.

Three different failures look alike from the UI: the board is not reachable, the
board answers control commands but its data is blocked (typically Windows
Firewall), or the host adapter is not on the board's subnet (typically DHCP with
no server, leaving an APIPA address). This module classifies the situation and
produces the commands an operator can run.

The functions are pure or socket-only, so they are testable without Qt.
"""
from __future__ import annotations

import select
import socket
import time
from dataclasses import dataclass, field
from ipaddress import ip_address, ip_network

from . import protocol as p


@dataclass(frozen=True)
class Adapter:
    name: str
    address: str
    prefix: int
    is_up: bool = True

    @property
    def network(self) -> str:
        try:
            return str(ip_network(f"{self.address}/{self.prefix}", strict=False))
        except ValueError:
            return f"{self.address}/{self.prefix}"


@dataclass(frozen=True)
class Diagnosis:
    state: str
    message: str
    action: str


def same_subnet(adapter: Adapter, board_ip: str) -> bool:
    try:
        return ip_address(board_ip) in ip_network(
            f"{adapter.address}/{adapter.prefix}", strict=False
        )
    except ValueError:
        return False


def usable_adapters(adapters: list[Adapter]) -> list[Adapter]:
    return [adapter for adapter in adapters if adapter.is_up and adapter.address]


def suggest_host_address(board_ip: str) -> str:
    """Return an example host address in the board's /24, different from it."""
    try:
        board = ip_address(board_ip)
    except ValueError:
        return "192.168.1.100"
    if board.version != 4:
        return "192.168.1.100"
    octets = board_ip.split(".")
    prefix = ".".join(octets[:3])
    board_last = int(octets[3])
    for last in (100, 101, 200, 250):
        if last != board_last:
            return f"{prefix}.{last}"
    return f"{prefix}.100"


def host_address_in_subnet(board_ip: str, address: str) -> bool:
    """True if ``address`` is a usable IPv4 host on the board's /24."""
    try:
        host = ip_address(address)
        board = ip_address(board_ip)
    except ValueError:
        return False
    if host.version != 4 or board.version != 4 or host == board:
        return False
    try:
        return board in ip_network(f"{address}/24", strict=False)
    except ValueError:
        return False


def diagnose(
    *,
    board_ip: str,
    adapters: list[Adapter],
    acknowledged: bool,
    packets: int,
) -> Diagnosis:
    """Classify the link to the board.

    ``acknowledged`` means a control command (HELLO/START) got a reply, so the
    network path outbound works. ``packets`` is how many sample packets arrived
    since the stream started.
    """
    if packets > 0:
        return Diagnosis(
            state="ok",
            message=f"Streaming from {board_ip}.",
            action="",
        )

    if acknowledged:
        return Diagnosis(
            state="blocked_inbound",
            message=(
                f"{board_ip} answers control commands but no sample packets arrive; "
                "inbound UDP is probably blocked by Windows Firewall."
            ),
            action="Allow the application through the firewall (see the command below).",
        )

    usable = usable_adapters(adapters)
    if usable and not any(same_subnet(adapter, board_ip) for adapter in usable):
        return Diagnosis(
            state="adapter_mismatch",
            message=(
                f"No host adapter is on the board's subnet ({board_ip}). "
                "The wired adapter may be on DHCP with no server."
            ),
            action=(
                "Set a static address on the wired adapter in the board's /24, "
                f"for example {suggest_host_address(board_ip)}/24 (any free host "
                "address in that subnet works)."
            ),
        )

    return Diagnosis(
        state="unreachable",
        message=f"No reply from {board_ip}.",
        action="Check the cable, the board power, and that the board address is correct.",
    )


def firewall_command(program: str, *, first: int = p.DATA_PORT, count: int = 10) -> str:
    """Inbound rule for the whole data-port range.

    One rule for 5001-5010 is simpler than ten rules and covers every board the
    host can capture from at once.
    """
    ports = f"{first}-{first + count - 1}" if count > 1 else str(first)
    return (
        'netsh advfirewall firewall add rule name="STM32-DAQ" dir=in action=allow '
        f'program="{program}" enable=yes protocol=UDP localport={ports}'
    )


def static_ip_commands(
    adapter_name: str, address: str, prefix: int = 24
) -> list[str]:
    try:
        mask = str(ip_network(f"0.0.0.0/{prefix}", strict=False).netmask)
    except ValueError:
        mask = "255.255.255.0"
    return [
        f'netsh interface ipv4 set address name="{adapter_name}" '
        f"static {address} {mask}"
    ]


def cidr_addresses(cidr: str) -> list[str]:
    network = ip_network(cidr, strict=False)
    return [str(host) for host in network.hosts()]


def scan(
    addresses: list[str],
    *,
    port: int = p.CONTROL_PORT,
    timeout: float = 1.0,
) -> list[p.DeviceInfo]:
    """Send HELLO to every address and collect the boards that answer."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setblocking(False)
    found: dict[str, p.DeviceInfo] = {}
    try:
        for address in addresses:
            try:
                sock.sendto(p.encode_command("HELLO"), (address, port))
            except OSError:
                continue

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            readable, _, _ = select.select([sock], [], [], remaining)
            if not readable:
                break
            while True:
                try:
                    data, addr = sock.recvfrom(4096)
                except (BlockingIOError, InterruptedError):
                    break
                except OSError:
                    break
                try:
                    info = p.parse_hello(data.decode("ascii", errors="replace"))
                except p.ProtocolError:
                    continue
                found[info.board or addr[0]] = info
    finally:
        sock.close()
    return list(found.values())

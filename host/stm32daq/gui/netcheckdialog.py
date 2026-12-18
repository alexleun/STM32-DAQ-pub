"""Network check dialog: adapters, board scan, static IP and firewall guidance."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from .. import netcheck as core


def list_adapters() -> list[core.Adapter]:
    adapters: list[core.Adapter] = []
    for interface in QNetworkInterface.allInterfaces():
        if not (interface.flags() & QNetworkInterface.IsUp):
            continue
        for entry in interface.addressEntries():
            if entry.ip().protocol() != QAbstractSocket.IPv4Protocol:
                continue
            adapters.append(
                core.Adapter(
                    name=interface.humanReadableName(),
                    address=entry.ip().toString(),
                    prefix=entry.prefixLength(),
                    is_up=True,
                )
            )
    return adapters


def program_path() -> str:
    # On Windows a venv's python.exe is a redirector that starts the base
    # interpreter; Windows Firewall matches the real process image, so point the
    # rule at sys._base_executable when one exists.
    if sys.platform == "win32" and not getattr(sys, "frozen", False):
        base = getattr(sys, "_base_executable", "")
        if base:
            return base
    return sys.executable


def elevate(command: str) -> bool:
    """Ask Windows for elevation and run ``command`` through cmd.exe."""
    if sys.platform != "win32":
        return False
    import ctypes

    result = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", "cmd.exe", f"/c {command}", None, 1
    )
    return int(result) > 32


class NetworkDialog(QDialog):
    def __init__(self, board: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Network check")
        self.resize(760, 560)
        self.board = board
        self.diagnosis: core.Diagnosis | None = None
        self.host_ip = QLineEdit(core.suggest_host_address(board))
        self.host_ip.setMaximumWidth(160)
        self.host_ip.setToolTip(
            "Any free IPv4 address in the board's /24 subnet, different from the board"
        )

        self.summary = QLabel("Checking...")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet(
            "padding: 8px; border: 1px solid #bbb; background: #fafafa;"
        )

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Adapter", "Address", "Network", "Up"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setStretchLastSection(True)

        self.command = QPlainTextEdit()
        self.command.setReadOnly(True)
        self.command.setMaximumHeight(90)

        self.results = QListWidget()

        refresh = QPushButton("Refresh adapters")
        refresh.clicked.connect(self.refresh)
        scan = QPushButton("Scan LAN")
        scan.clicked.connect(self.run_scan)
        static = QPushButton("Show static IP command")
        static.clicked.connect(self.show_static_ip)
        run_static = QPushButton("Run as administrator")
        run_static.clicked.connect(self.run_static_ip)
        firewall = QPushButton("Firewall command")
        firewall.clicked.connect(self.show_firewall)

        buttons = QHBoxLayout()
        for widget in (refresh, scan, static, run_static, firewall):
            buttons.addWidget(widget)

        layout = QVBoxLayout(self)
        layout.addWidget(self.summary)
        layout.addWidget(self.table, 1)
        layout.addWidget(QLabel("Scan results"))
        layout.addWidget(self.results, 1)
        static_row = QHBoxLayout()
        static_row.addWidget(QLabel("Host address for static IP"))
        static_row.addWidget(self.host_ip)
        static_row.addStretch(1)
        layout.addLayout(static_row)
        layout.addWidget(QLabel("Command"))
        layout.addWidget(self.command)
        layout.addLayout(buttons)

        self.refresh()

    # -- adapters and diagnosis -------------------------------------------

    def refresh(self) -> None:
        adapters = list_adapters()
        self.table.setRowCount(len(adapters))
        for row, adapter in enumerate(adapters):
            self.table.setItem(row, 0, QTableWidgetItem(adapter.name))
            self.table.setItem(row, 1, QTableWidgetItem(adapter.address))
            self.table.setItem(row, 2, QTableWidgetItem(adapter.network))
            self.table.setItem(row, 3, QTableWidgetItem("yes" if adapter.is_up else "no"))
        self.table.resizeColumnsToContents()
        self.set_diagnosis(acknowledged=False, packets=0, adapters=adapters)

    def set_diagnosis(
        self,
        *,
        acknowledged: bool,
        packets: int,
        adapters: list[core.Adapter] | None = None,
    ) -> None:
        self.diagnosis = core.diagnose(
            board_ip=self.board,
            adapters=adapters if adapters is not None else list_adapters(),
            acknowledged=acknowledged,
            packets=packets,
        )
        text = self.diagnosis.message
        if self.diagnosis.action:
            text += "\n" + self.diagnosis.action
        self.summary.setText(text)
        if self.diagnosis.state == "ok":
            self.summary.setStyleSheet(
                "padding: 8px; border: 1px solid #7fbf7f; background: #f3fff3;"
            )
        else:
            self.summary.setStyleSheet(
                "padding: 8px; border: 1px solid #d9a441; background: #fff8e8;"
            )

    def selected_adapter(self) -> core.Adapter | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        row = rows[0].row()
        return core.Adapter(
            name=self.table.item(row, 0).text(),
            address=self.table.item(row, 1).text(),
            prefix=24,
            is_up=True,
        )

    # -- actions -----------------------------------------------------------

    def run_scan(self) -> None:
        adapter = self.selected_adapter()
        if adapter is not None:
            cidr = adapter.network
        else:
            cidr = ".".join(self.board.split(".")[:3]) + ".0/24"
        self.results.clear()
        try:
            addresses = core.cidr_addresses(cidr)
        except ValueError:
            self.results.addItem(f"invalid network {cidr}")
            return
        boards = core.scan(addresses, timeout=1.0)
        if not boards:
            self.results.addItem("no board answered")
        for info in boards:
            self.results.addItem(
                f"{info.board}  fw={info.firmware}  ch={info.channels}  rate={info.rate_hz}"
            )

    def _static_address(self) -> str | None:
        address = self.host_ip.text().strip()
        if not core.host_address_in_subnet(self.board, address):
            self.command.setPlainText(
                f"Enter a free IPv4 address in {self.board}'s /24 subnet, "
                "different from the board (for example "
                f"{core.suggest_host_address(self.board)})."
            )
            return None
        return address

    def show_static_ip(self) -> None:
        adapter = self.selected_adapter()
        if adapter is None:
            self.command.setPlainText("Select a wired adapter first.")
            return
        address = self._static_address()
        if address is None:
            return
        self.command.setPlainText("\n".join(core.static_ip_commands(adapter.name, address)))

    def run_static_ip(self) -> None:
        adapter = self.selected_adapter()
        if adapter is None:
            self.command.setPlainText("Select a wired adapter first.")
            return
        address = self._static_address()
        if address is None:
            return
        command = core.static_ip_commands(adapter.name, address)[0]
        self.command.setPlainText(command)
        elevate(command)

    def show_firewall(self) -> None:
        self.command.setPlainText(core.firewall_command(program_path()))

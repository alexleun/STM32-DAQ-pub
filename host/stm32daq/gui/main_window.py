"""Main window: toolbar, live trend, channel list, numeric panel, console."""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field

from PySide6.QtCore import QByteArray, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QSplitter,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, units
from ..client import ClientStats, DaqClient, DaqError, SampleBlock
from ..interp import Interpreter
from ..paths import resolve_capture_root
from ..session import Session, SessionError
from ..sim import Simulator
from .channels import ChannelPanel
from .config import AppConfig, load as load_config, save as save_config
from .console import ConsolePane
from .dio import DioDialog
from .digital import DigitalPanel
from .netcheckdialog import NetworkDialog
from .numeric import NumericPanel
from .perf import GuiMetrics
from .scaling import ChannelScalingDialog
from .signal import SignalDialog
from .trend import TrendWidget
from .views import BoardViewArea


class _Bridge(QObject):
    blocks = Signal(object)


class _BlockBatcher:
    """Collect receiver-thread blocks and emit one PySide6 signal per batch.

    The UDP receiver thread still owns socket I/O and time-sensitive sample
    handling. This small daemon thread only coalesces display updates so the
    GUI event loop processes a handful of batch callbacks instead of one per
    block; every block is preserved in the batch list.
    """

    def __init__(self, emit, interval_ms: int = 10) -> None:
        self._emit = emit
        self._interval_s = max(0.001, float(interval_ms) / 1000.0)
        self._condition = threading.Condition()
        self._items: deque = deque()
        self._stopped = False
        self._thread = threading.Thread(
            target=self._run, name="daq-gui-block-batch", daemon=True
        )
        self._thread.start()

    def submit(self, item) -> None:
        with self._condition:
            if self._stopped:
                return
            self._items.append(item)
            self._condition.notify()

    def clear(self) -> None:
        with self._condition:
            self._items.clear()

    def stop(self) -> None:
        with self._condition:
            self._stopped = True
            self._items.clear()
            self._condition.notify_all()
        self._thread.join(timeout=1.0)

    def _run(self) -> None:
        while True:
            with self._condition:
                while not self._items and not self._stopped:
                    self._condition.wait()
                if self._stopped and not self._items:
                    return
                deadline = time.monotonic() + self._interval_s
                while not self._stopped:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0.0:
                        break
                    self._condition.wait(remaining)
                batch = list(self._items)
                self._items.clear()
            if batch:
                self._emit(batch)


@dataclass
class BoardSession:
    board: str
    control_port: int
    data_port: int
    client: DaqClient
    session: Session
    interpreter: Interpreter
    info: object
    trend: TrendWidget | None = None
    last_block: SampleBlock | None = None
    t0_board: int | None = None
    visible: dict[str, bool] = field(default_factory=dict)
    logged: dict[str, bool] = field(default_factory=dict)
    clock_role: str = "standalone"
    clock_tick: int = 0
    clock_latched: int | None = None
    clock_offset: int | None = None
    clock_master: str | None = None
    clock_armed: bool = False
    dio_text: str = "dio=-"
    dio_tip: str = "Connect to a board to read DIO status"


class RecordDialog(QDialog):
    def __init__(
        self,
        *,
        run_name: str = "",
        operator: str = "",
        note: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Record session")
        self.name_edit = QLineEdit(run_name)
        self.operator_edit = QLineEdit(operator)
        self.note_edit = QLineEdit(note)

        form = QFormLayout()
        form.addRow("Run name", self.name_edit)
        form.addRow("Operator", self.operator_edit)
        form.addRow("Note", self.note_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def values(self) -> tuple[str, str, str]:
        return (
            self.name_edit.text().strip(),
            self.operator_edit.text().strip(),
            self.note_edit.text().strip(),
        )


class MainWindow(QMainWindow):
    def __init__(
        self,
        config: AppConfig | None = None,
        *,
        control_port: int = 5000,
        data_port: int | None = None,
        parent: QWidget | None = None,
        refresh_ms: int = 200,
    ) -> None:
        super().__init__(parent)
        self.config = config or load_config()
        self.control_port = control_port
        self.data_port = data_port if data_port is not None else self.config.data_port
        self.refresh_ms = max(10, int(refresh_ms))
        self.metrics = GuiMetrics()
        self.client: DaqClient | None = None
        self.session: Session | None = None
        self.interpreter: Interpreter | None = None
        self.boards: dict[str, BoardSession] = {}
        self.active_board: str | None = None
        self.simulator: Simulator | None = None
        self._last_block = None
        self._names: list[str] = []
        self._vref_index: int | None = None
        self._temp_index: int | None = None
        self._defaults: dict[str, units.ChannelFormat] = {}
        self._overrides: dict[str, units.ChannelFormat] = {}
        self._console_last: list[int] | None = None
        self._arm_state: dict | None = None
        self._clock_warned: set[str] = set()

        self._bridge = _Bridge()
        self._bridge.blocks.connect(self._on_blocks_gui)
        self._block_batcher = _BlockBatcher(self._bridge.blocks.emit, interval_ms=10)

        self._build_ui()
        if self.config.geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.config.geometry.encode()))
        if self.config.window_state:
            self.restoreState(QByteArray.fromBase64(self.config.window_state.encode()))
        if self.config.splitter_sizes:
            self.splitter.setSizes(self.config.splitter_sizes)

        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(self.refresh_ms)
        self._ui_timer.timeout.connect(self._tick)
        self._ui_timer.start()

        self._status_timer = QTimer(self)
        self._status_timer.setInterval(2000)
        self._status_timer.timeout.connect(self._poll_status)
        self._status_timer.start()

        self._update_actions()
        self._notify(f"STM32-DAQ {__version__} ready")

    # -- construction ------------------------------------------------------

    def _build_ui(self) -> None:
        self.resize(1280, 800)
        self.setWindowTitle("STM32-DAQ")

        self.trend = TrendWidget()
        self._empty_trend = self.trend
        self.channels = ChannelPanel()
        self.numeric = NumericPanel()
        self.digital = DigitalPanel()
        self.console = ConsolePane()
        self.view_area = BoardViewArea()
        self.view_area.activated.connect(self._select_board)
        self.view_area.channel_changed.connect(self._on_overlay_channel)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.view_area)
        splitter.addWidget(self.console)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([560, 180])
        self.splitter = splitter

        self.tabs = QTabBar()
        self.tabs.setExpanding(True)
        self.tabs.setDrawBase(False)
        self.tabs.setToolTip("One tab per connected board; the toolbar acts on the active tab")
        self.tabs.currentChanged.connect(self._tab_selected)

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(self.tabs)
        central_layout.addWidget(splitter, 1)
        self.setCentralWidget(central)

        channels_dock = QDockWidget("Channels", self)
        channels_dock.setObjectName("channels-dock")
        channels_dock.setWidget(self.channels)
        channels_dock.setMinimumWidth(250)
        self.addDockWidget(Qt.LeftDockWidgetArea, channels_dock)

        numeric_dock = QDockWidget("Values", self)
        numeric_dock.setObjectName("numeric-dock")
        numeric_dock.setWidget(self.numeric)
        numeric_dock.setMaximumWidth(280)
        self.addDockWidget(Qt.RightDockWidgetArea, numeric_dock)

        digital_dock = QDockWidget("Digital inputs", self)
        digital_dock.setObjectName("digital-dock")
        digital_dock.setWidget(self.digital)
        digital_dock.setMaximumWidth(280)
        self.addDockWidget(Qt.RightDockWidgetArea, digital_dock)
        self.splitDockWidget(numeric_dock, digital_dock, Qt.Vertical)

        self.channels_dock = channels_dock
        self.numeric_dock = numeric_dock
        self.digital_dock = digital_dock
        self.resizeDocks([channels_dock, numeric_dock, digital_dock], [300, 220, 220], Qt.Horizontal)
        self.digital.set_unavailable("Connect to a board to view digital inputs")

        # Closing a dock with [x] must be reversible.
        view_menu = self.menuBar().addMenu("&View")
        for dock in (channels_dock, numeric_dock, digital_dock):
            view_menu.addAction(dock.toggleViewAction())
        self.act_console = QAction("Console", self)
        self.act_console.setCheckable(True)
        self.act_console.setChecked(True)
        self.act_console.toggled.connect(self._toggle_console)
        view_menu.addAction(self.act_console)
        view_menu.addSeparator()
        layout_menu = view_menu.addMenu("Layout")
        self._layout_actions: dict[str, QAction] = {}
        layout_group = QActionGroup(self)
        layout_group.setExclusive(True)
        for mode, label in (("tabs", "Tabs"), ("grid", "Grid"), ("overlay", "Overlay")):
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, selected=mode: self._set_view_mode(selected)
            )
            layout_group.addAction(action)
            layout_menu.addAction(action)
            self._layout_actions[mode] = action

        columns_menu = layout_menu.addMenu("Grid columns")
        self._column_actions: dict[int, QAction] = {}
        columns_group = QActionGroup(self)
        columns_group.setExclusive(True)
        for count, label in ((0, "Auto"), *((n, str(n)) for n in range(1, 9))):
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, selected=count: self._set_grid_columns(selected)
            )
            columns_group.addAction(action)
            columns_menu.addAction(action)
            self._column_actions[count] = action

        view_menu.addSeparator()
        self.act_show_all = QAction("Show all channels", self)
        self.act_show_all.triggered.connect(self._show_all_channels)
        view_menu.addAction(self.act_show_all)
        self._set_view_mode(self.config.view_mode)
        self._set_grid_columns(self.config.grid_columns)

        tools_menu = self.menuBar().addMenu("&Tools")
        self.act_scaling = QAction("Channel scaling...", self)
        self.act_scaling.triggered.connect(self._open_scaling)
        tools_menu.addAction(self.act_scaling)
        self.act_temp_offset = QAction("Temperature offset...", self)
        self.act_temp_offset.triggered.connect(self._set_temp_offset)
        tools_menu.addAction(self.act_temp_offset)
        self.act_signal = QAction("Signal generator...", self)
        self.act_signal.setToolTip("Configure the PA4 test signal on the active board")
        self.act_signal.triggered.connect(self._open_signal)
        tools_menu.addAction(self.act_signal)
        self.act_dio = QAction("Digital I/O...", self)
        self.act_dio.setToolTip("Configure the 16-bit DIO0-DIO15 port on the active board")
        self.act_dio.triggered.connect(self._open_dio)
        tools_menu.addAction(self.act_dio)
        self._dio_dialog: DioDialog | None = None

        clock_menu = self.menuBar().addMenu("&Clock")
        self._role_actions: dict[str, QAction] = {}
        role_group = QActionGroup(self)
        role_group.setExclusive(True)
        for role, label in (
            ("standalone", "Standalone"),
            ("master", "Master"),
            ("slave", "Slave"),
        ):
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, selected=role: self._set_clock_role(selected)
            )
            role_group.addAction(action)
            clock_menu.addAction(action)
            self._role_actions[role] = action
        clock_menu.addSeparator()
        self.act_arm = QAction("Arm sync", self)
        self.act_arm.setToolTip(
            "Pulse SYNC on the master, then latch every board's trigger count"
        )
        self.act_arm.triggered.connect(self.arm_sync)
        clock_menu.addAction(self.act_arm)
        self._role_actions["standalone"].setChecked(True)

        self.channels.visibility_changed.connect(self._on_visibility)
        self.channels.log_changed.connect(self._on_log)
        self.channels.rename_requested.connect(self._rename_channel)

        toolbar = self.addToolBar("Main")
        toolbar.setObjectName("main-toolbar")
        toolbar.addWidget(QLabel(" Board "))
        self.board_edit = QLineEdit(self.config.board)
        self.board_edit.setFixedWidth(130)
        toolbar.addWidget(self.board_edit)
        toolbar.addSeparator()

        self.act_scan = QAction("Scan", self)
        self.act_scan.triggered.connect(self.open_scan)
        self.act_connect = QAction("Connect", self)
        self.act_connect.triggered.connect(self._connect_clicked)
        self.act_disconnect = QAction("Disconnect", self)
        self.act_disconnect.triggered.connect(self._disconnect_clicked)
        self.act_disconnect.setToolTip("Disconnect the active board; other boards keep running")
        self.act_demo = QAction("Demo", self)
        self.act_demo.triggered.connect(self.start_demo)
        self.act_start = QAction("Start", self)
        self.act_start.triggered.connect(self.start_stream)
        self.act_stop = QAction("Stop", self)
        self.act_stop.triggered.connect(self.stop_stream)
        self.act_record = QAction("Record", self)
        self.act_record.triggered.connect(self._record_clicked)
        self.act_mark = QAction("Marker", self)
        self.act_mark.triggered.connect(self._mark_clicked)
        self.act_mark.setToolTip("Add a marker line to the current recording")
        self.act_pause = QAction("Pause", self)
        self.act_pause.setCheckable(True)
        self.act_pause.toggled.connect(
            lambda paused: self.trend is not None and self.trend.set_paused(paused)
        )

        for action in (
            self.act_scan,
            self.act_connect,
            self.act_disconnect,
            self.act_demo,
            self.act_start,
            self.act_stop,
            self.act_record,
            self.act_mark,
            self.act_pause,
        ):
            toolbar.addAction(action)

        self._labels: dict[str, QLabel] = {}
        for key in (
            "pps", "lost", "gap", "invalid", "skip", "rate", "clock", "offset",
            "dio", "vref", "temp", "phy", "rec",
        ):
            label = QLabel(f"{key}=-")
            label.setMinimumWidth(70)
            self.statusBar().addPermanentWidget(label)
            self._labels[key] = label
        self._labels["dio"].setToolTip("Connect to a board to read DIO status")

    # -- connection --------------------------------------------------------

    def connect_to(
        self,
        board: str | None = None,
        *,
        data_port: int | None = None,
        control_port: int | None = None,
    ) -> bool:
        if board:
            self.config.board = board
            self.board_edit.setText(board)
        target = self.config.board
        if target in ("", "0.0.0.0"):
            self._notify("ERR enter a board address")
            return False
        if target in self.boards:
            self._select_board(target)
            return True

        port = data_port if data_port is not None else self._allocate_port()
        if port is None:
            self._notify("ERR no free UDP data port (5001-5010)")
            return False

        client = DaqClient(
            target,
            control_port=control_port or self.control_port,
            data_port=port,
            timeout=0.5,
        )
        try:
            device = client.connect()
        except DaqError as exc:
            client.close()
            self._notify(
                f"ERR connect {target}: {exc} "
                "(check board IP, host subnet and firewall; Scan opens Network check)"
            )
            return False

        session = Session(
            client,
            capture_root=resolve_capture_root(self.config.capture_root or None),
        )
        interpreter = Interpreter(
            client,
            session,
            schedule=lambda seconds, cb: QTimer.singleShot(int(seconds * 1000), cb),
            on_change=self._update_actions,
        )
        saved = self.config.board_channels.get(target)
        if saved is None:
            visible = dict(self.config.channel_visible)
            logged: dict[str, bool] = {}
        else:
            visible = dict(saved.get("visible", {}))
            logged = dict(saved.get("log", {}))

        entry = BoardSession(
            board=target,
            control_port=control_port or self.control_port,
            data_port=port,
            client=client,
            session=session,
            interpreter=interpreter,
            info=device,
            trend=TrendWidget(),
            visible=visible,
            logged=logged,
            clock_role=getattr(device, "clock_role", "standalone"),
        )
        assert entry.trend is not None
        entry.trend.configure(device.names)
        self.boards[target] = entry
        self.view_area.add_board(target, entry.trend)

        def callback(block, name=target):
            enqueued_at = self.metrics.record_block_received()
            self._block_batcher.submit((name, block, enqueued_at))

        client.subscribe(callback)

        self.tabs.blockSignals(True)
        index = self.tabs.addTab(f"{target} :{port}")
        self.tabs.setTabData(index, target)
        self.tabs.blockSignals(False)
        self._select_board(target)
        self._notify(
            f"connected {device.board} fw={device.firmware} ch={device.channels} "
            f"rate={device.rate_hz} port={port}"
        )
        return True

    def _allocate_port(self) -> int | None:
        used = {entry.data_port for entry in self.boards.values()}
        base = self.data_port if self.data_port is not None else 5001
        for port in range(base, base + 10):
            if port not in used:
                return port
        return None

    def _tab_selected(self, index: int) -> None:
        if index < 0 or index >= self.tabs.count():
            return
        board = self.tabs.tabData(index)
        if isinstance(board, str) and board in self.boards:
            if board != self.active_board:
                self._select_board(board)

    def _select_board(self, board: str) -> None:
        session = self.boards.get(board)
        if session is None:
            return
        self.active_board = board
        self.client = session.client
        self.session = session.session
        self.interpreter = session.interpreter
        self.console.set_interpreter(session.interpreter)
        if self._dio_dialog is not None:
            self._dio_dialog.set_sender(session.client.dio)
            self._dio_dialog.refresh()

        if session.trend is not None:
            self.trend = session.trend
        self.view_area.set_active(board)

        device = session.info
        scales = [desc.scale_uv for desc in device.descriptors]
        self._names = list(device.names)
        self.view_area.set_names(device.names)
        self.view_area.set_overlay_channel(self.config.overlay_channel)
        self._vref_index = self._names.index("VREF") if "VREF" in self._names else None
        self._temp_index = self._names.index("TEMP") if "TEMP" in self._names else None
        self._defaults = {
            name: units.default_format(desc.scale_uv, desc.unit)
            for name, desc in zip(device.names, device.descriptors)
        }
        self._overrides = {}
        for name, data in self.config.channel_formats.items():
            fmt = units.format_from_dict(data)
            if fmt is not None and name in self._defaults:
                self._overrides[name] = fmt

        self.channels.configure(device.names, device.units, scales)
        self.numeric.configure(device.names, scales)
        for index in range(len(self._names)):
            self._apply_channel_name(index)
        self._apply_visibility()
        self._apply_log()

        self._last_block = session.last_block
        if self._last_block is not None:
            self.trend.redraw()
        self.act_pause.blockSignals(True)
        self.act_pause.setChecked(self.trend.paused)
        self.act_pause.blockSignals(False)

        count = len(self.boards)
        title = f"STM32-DAQ - {board}"
        if count > 1:
            title += f" ({count} boards)"
        self.setWindowTitle(title)
        index = self.tabs.currentIndex()
        if self.tabs.tabData(index) != board:
            for row in range(self.tabs.count()):
                if self.tabs.tabData(row) == board:
                    self.tabs.blockSignals(True)
                    self.tabs.setCurrentIndex(row)
                    self.tabs.blockSignals(False)
                    break
        self.board_edit.setText(board)
        role_action = self._role_actions.get(session.clock_role)
        if role_action is not None:
            role_action.setChecked(True)
        self._update_clock_label()
        self._update_dio_label()
        self._update_digital_panel()
        self._update_actions()

    def _connect_clicked(self) -> None:
        self.connect_to(self.board_edit.text().strip())

    def _disconnect_clicked(self) -> None:
        if self.active_board is not None:
            self.disconnect_board(self.active_board)

    def disconnect_board(self, board: str) -> bool:
        entry = self.boards.get(board)
        if entry is None:
            return False
        self._close_session(entry)
        del self.boards[board]
        self.view_area.remove_board(board)
        for row in range(self.tabs.count()):
            if self.tabs.tabData(row) == board:
                self.tabs.blockSignals(True)
                self.tabs.removeTab(row)
                self.tabs.blockSignals(False)
                break
        self._notify(f"disconnected {board}")
        if board == self.active_board:
            self.active_board = None
            self._activate_first_board()
        self._update_actions()
        return True

    def _activate_first_board(self) -> None:
        if not self.boards:
            self.client = None
            self.session = None
            self.interpreter = None
            self.console.set_interpreter(None)
            self._last_block = None
            self._names = []
            self.trend = self._empty_trend
            self.channels.configure((), (), [])
            self.numeric.configure((), [])
            self._update_digital_panel()
            self.setWindowTitle("STM32-DAQ")
            return
        for row in range(self.tabs.count()):
            board = self.tabs.tabData(row)
            if isinstance(board, str) and board in self.boards:
                self.tabs.blockSignals(True)
                self.tabs.setCurrentIndex(row)
                self.tabs.blockSignals(False)
                self._select_board(board)
                return

    def _close_session(self, entry: BoardSession) -> None:
        if entry.session.recording:
            try:
                entry.session.stop()
            except Exception:
                pass
        if entry.interpreter.streaming:
            try:
                entry.interpreter.execute("stream stop")
            except Exception:
                pass
        entry.client.close()

    def _disconnect_client(self) -> None:
        for entry in list(self.boards.values()):
            self._close_session(entry)
        self._block_batcher.clear()
        self.boards.clear()
        self.active_board = None
        self.client = None
        self.session = None
        self.interpreter = None
        self.console.set_interpreter(None)
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        self.tabs.blockSignals(False)
        self._last_block = None
        self._names = []
        self.trend = self._empty_trend
        self.view_area.clear()
        self.channels.configure((), (), [])
        self.numeric.configure((), [])
        self._update_actions()

    # -- streaming ---------------------------------------------------------

    def start_stream(self) -> bool:
        if self.interpreter is None:
            return False
        reply = self.interpreter.execute("stream start")
        self._notify(reply)
        self._update_actions()
        return reply.startswith("OK")

    def stop_stream(self) -> bool:
        if self.interpreter is None:
            return False
        reply = self.interpreter.execute("stream stop")
        self._notify(reply)
        self._update_actions()
        return reply.startswith("OK")

    # -- shared clock ------------------------------------------------------

    def _set_clock_role(self, role: str) -> None:
        if self.client is None or self.active_board is None:
            self._notify("ERR connect a board before setting a clock role")
            return
        try:
            reply = self.client.sync_role(role)
        except DaqError as exc:
            self._notify(f"ERR sync role: {exc}")
            return
        entry = self.boards[self.active_board]
        entry.clock_role = role
        entry.clock_tick = 0
        entry.clock_latched = None
        entry.clock_offset = None
        entry.clock_master = None
        entry.clock_armed = False
        if self.client.device is not None:
            entry.info = self.client.device
        action = self._role_actions.get(role)
        if action is not None:
            action.setChecked(True)
        self._notify(reply)
        self._update_clock_label()

    def arm_sync(self) -> bool:
        masters = [board for board, entry in self.boards.items() if entry.clock_role == "master"]
        if not masters:
            self._notify("ERR arm: set one board to master first")
            return False
        master = masters[0]
        previous: dict[str, int] = {}
        for board, entry in self.boards.items():
            try:
                previous[board] = int(entry.client.sync_status().get("epoch", "0"))
            except (DaqError, ValueError):
                previous[board] = 0
        try:
            self.boards[master].client.sync_arm()
        except DaqError as exc:
            self._notify(f"ERR arm {master}: {exc}")
            return False
        self._arm_state = {"master": master, "previous": previous}
        # The pulse fires on the master's next trigger; read the latches shortly
        # after instead of blocking the window on the round trip.
        QTimer.singleShot(250, self._finish_arm)
        self._notify(f"arm sent to {master}")
        return True

    def _finish_arm(self) -> None:
        state = self._arm_state
        self._arm_state = None
        if not state:
            return
        master = state["master"]
        failed: list[str] = []
        for board, entry in self.boards.items():
            try:
                fields = entry.client.sync_status()
            except DaqError:
                failed.append(board)
                continue
            try:
                epoch = int(fields.get("epoch", "0"))
            except ValueError:
                epoch = 0
            if epoch <= state["previous"].get(board, 0):
                failed.append(board)
                continue
            entry.clock_role = fields.get("role", entry.clock_role)
            latched = str(fields.get("latched", "no"))
            entry.clock_latched = int(latched) if latched.isdigit() else None
            entry.clock_armed = entry.clock_latched is not None
        if failed:
            self._notify("ERR sync: no fresh latch from " + ", ".join(failed))
            self._update_clock_label()
            return
        reference = self.boards[master].clock_latched
        for board, entry in self.boards.items():
            entry.clock_master = master
            if reference is not None and entry.clock_latched is not None:
                entry.clock_offset = int(reference - entry.clock_latched)
        self._notify(
            f"sync ok master={master} "
            + " ".join(
                f"{board}:{entry.clock_offset:+d}"
                for board, entry in self.boards.items()
                if entry.clock_offset is not None
            )
        )
        self._update_clock_label()

    def _update_clock_label(self) -> None:
        if self.active_board is None or self.active_board not in self.boards:
            self._labels["clock"].setText("clock=-")
            self._labels["offset"].setText("offset=-")
            return
        entry = self.boards[self.active_board]
        self._labels["clock"].setText(f"clock={entry.clock_role} tick={entry.clock_tick}")
        if entry.clock_offset is None:
            self._labels["offset"].setText("offset=-")
        else:
            self._labels["offset"].setText(f"offset={entry.clock_offset:+d}")

    def _update_dio_label(self) -> None:
        entry = (
            self.boards.get(self.active_board)
            if self.active_board is not None
            else None
        )
        if entry is None:
            self._labels["dio"].setText("dio=-")
            self._labels["dio"].setToolTip("Connect to a board to read DIO status")
            return
        self._labels["dio"].setText(entry.dio_text)
        self._labels["dio"].setToolTip(entry.dio_tip)

    def _update_digital_panel(self) -> None:
        entry = (
            self.boards.get(self.active_board)
            if self.active_board is not None
            else None
        )
        if entry is None:
            self.digital.set_unavailable("Connect to a board to view digital inputs")
            return
        if getattr(entry.info, "proto", 0) < 6:
            self.digital.set_unavailable(
                "Synchronous digital capture unavailable (protocol < 6)"
            )
            return
        self.digital.set_available()
        block = entry.last_block
        if block is not None and block.dio:
            self.digital.set_word(block.dio[-1])
        else:
            self.digital.clear_word()

    def _mark_tab_fault(self, board: str, faulted: bool) -> None:
        for row in range(self.tabs.count()):
            if self.tabs.tabData(row) != board:
                continue
            text = self.tabs.tabText(row).rstrip(" !")
            self.tabs.blockSignals(True)
            self.tabs.setTabText(row, f"{text} !" if faulted else text)
            self.tabs.blockSignals(False)
            break

    # -- recording ---------------------------------------------------------

    def start_recording(
        self, run_name: str = "", operator: str | None = None, note: str = ""
    ) -> bool:
        if self.session is None or self.session.recording:
            return False
        if self.interpreter is None or not self.interpreter.streaming:
            if not self.start_stream():
                return False
        channels = self._log_names()
        if not channels:
            self._notify("ERR select at least one channel to log")
            return False
        entry = self.boards.get(self.active_board) if self.active_board else None
        clock = None
        if entry is not None:
            clock = {
                "role": entry.clock_role,
                "master": entry.clock_master,
                "armed": entry.clock_armed,
                "latched_tick": entry.clock_latched,
                "offset_ticks": entry.clock_offset,
            }
        try:
            folder = self.session.start(
                run_name=run_name,
                operator=operator if operator is not None else self.config.operator,
                note=note,
                channels=channels,
                clock=clock,
            )
        except (SessionError, OSError) as exc:
            self._notify(f"ERR record: {exc}")
            return False
        if operator is not None:
            self.config.operator = operator
        self._notify(f"recording {len(channels)} ch -> {folder}")
        self._update_actions()
        return True

    def _stop_recording(self) -> dict:
        if self.session is None or not self.session.recording:
            return {}
        summary = self.session.stop()
        counts = summary.get("counts", {})
        self._notify(
            f"recording stopped: {counts.get('blocks', 0)} blocks, "
            f"{summary.get('duration_s', 0.0):.1f} s"
        )
        self._update_actions()
        return summary

    def _record_clicked(self) -> None:
        if self.session is not None and self.session.recording:
            self._stop_recording()
            return
        dialog = RecordDialog(operator=self.config.operator, parent=self)
        if dialog.exec() == QDialog.Accepted:
            name, operator, note = dialog.values()
            self.start_recording(name, operator, note)

    def add_marker(self, text: str) -> float | None:
        if self.session is None:
            return None
        try:
            return self.session.mark(text)
        except SessionError as exc:
            self._notify(f"ERR mark: {exc}")
            return None

    def _mark_clicked(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        text, accepted = QInputDialog.getText(self, "Marker", "Marker text")
        if accepted and text.strip():
            self.add_marker(text.strip())

    # -- demo --------------------------------------------------------------

    def start_demo(self) -> bool:
        if self.simulator is not None and self.client is not None:
            return True
        self._disconnect_client()
        self.simulator = Simulator(control_port=self.control_port, data_port=self.data_port)
        self.simulator.start()
        self.control_port = self.simulator.control_port
        if not self.connect_to("127.0.0.1"):
            self.simulator.stop()
            self.simulator = None
            return False
        self._notify("demo board running on 127.0.0.1")
        return True

    def stop_demo(self) -> None:
        if self.simulator is not None:
            self._disconnect_client()
            self.simulator.stop()
            self.simulator = None

    # -- scan / diagnostics ------------------------------------------------

    def open_scan(self) -> None:
        dialog = NetworkDialog(self.config.board, self)
        if self.client is not None:
            stats = self.client.snapshot()
            dialog.set_diagnosis(acknowledged=True, packets=stats.packets)
        dialog.exec()

    # -- timers ------------------------------------------------------------

    def set_refresh_interval(self, ms: int) -> None:
        """Change the live redraw/status timer interval (used by benchmarks)."""
        self.refresh_ms = max(10, int(ms))
        self._ui_timer.setInterval(self.refresh_ms)

    def reset_performance_metrics(self) -> None:
        self.metrics.reset()
        for entry in self.boards.values():
            if entry.trend is not None:
                entry.trend.metrics.reset()

    def perf_snapshot(self) -> dict:
        trends: dict[str, dict] = {}
        for board, entry in self.boards.items():
            if entry.trend is None:
                continue
            snapshot = entry.trend.metrics.snapshot()
            if entry.trend.buffer is not None:
                snapshot["buffer_count"] = entry.trend.buffer.count
                snapshot["buffer_capacity"] = entry.trend.buffer.capacity
                snapshot["visible_channels"] = sum(1 for visible in entry.trend._visible if visible)
                snapshot["curves"] = entry.trend.curve_count
            trends[board] = snapshot
        return {
            "refresh_ms": self.refresh_ms,
            "window": self.metrics.snapshot(),
            "trends": trends,
        }

    def _on_blocks_gui(self, batch) -> None:
        callback_start = time.perf_counter()
        processed = 0
        enqueued: list[float] = []
        for item in batch:
            if len(item) == 3:
                board, block, enqueued_at = item
            else:
                board, block = item
                enqueued_at = None
            entry = self.boards.get(board)
            if entry is None or entry.trend is None:
                continue
            if entry.t0_board is None:
                entry.t0_board = block.timestamp_ms
            start = (block.timestamp_ms - entry.t0_board) / 1000.0
            entry.trend.append_block(start, block)
            entry.last_block = block
            if board == self.active_board:
                self._last_block = block
            processed += 1
            if enqueued_at is not None:
                enqueued.append(enqueued_at)
        self.metrics.record_block_gui(
            processed_count=processed,
            enqueued_at=enqueued,
            duration_s=time.perf_counter() - callback_start,
        )

    def _on_block_gui(self, item) -> None:
        self._on_blocks_gui([item])

    def _tick(self) -> None:
        now = time.monotonic()
        tick_start = time.perf_counter()
        self.metrics.record_refresh(now)
        self.view_area.redraw(self._overlay_boards())
        if self._last_block is not None:
            frame = self._last_block.values[-1]
            for index, raw in enumerate(frame):
                text = self._format_text(index, raw, frame)
                self.channels.set_value_text(index, text)
                self.numeric.set_value_text(index, text)
            if self._vref_index is not None:
                self._labels["vref"].setText(f"vref={frame[self._vref_index]}")
            if self._temp_index is not None:
                temp_text = self._format_text(self._temp_index, frame[self._temp_index], frame)
                self._labels["temp"].setText(f"temp={temp_text.replace(' ', '')}")
        if self.client is not None:
            self._apply_stats(self.client.snapshot())
        self._update_digital_panel()
        self._update_rec_label()
        self.metrics.record_tick(time.perf_counter() - tick_start)

    def _overlay_boards(self) -> list[tuple[str, TrendWidget, list[str]]]:
        return [
            (board, entry.trend, list(entry.info.names))
            for board, entry in self.boards.items()
            if entry.trend is not None
        ]

    def _apply_stats(self, stats: ClientStats) -> None:
        self._labels["pps"].setText(f"pps={stats.pps:.0f}")
        self._labels["lost"].setText(f"lost={stats.lost}")
        gap_text = f"gap={stats.sync_gaps}"
        if stats.timeline_unknown:
            gap_text += f"+?{stats.timeline_unknown}"
        self._labels["gap"].setText(gap_text)
        self._labels["gap"].setToolTip(
            f"acquisition timeline gaps={stats.sync_gaps}, "
            f"missing_frames={stats.missing_frames}, "
            f"unknown={stats.timeline_unknown}, "
            f"restarts={stats.timeline_restarts} (separate from UDP lost)"
        )
        self._labels["rate"].setText(f"rate={stats.rate_hz}")
        self._labels["invalid"].setText(
            "invalid=0" if not stats.invalid else f"INVALID {stats.invalid}"
        )
        self._labels["invalid"].setStyleSheet(
            "color: #fff; background: #c0392b; padding: 1px 4px;" if stats.invalid else ""
        )

    def _update_rec_label(self) -> None:
        if self.session is None or not self.session.recording:
            self._labels["rec"].setText("rec off")
            return
        elapsed = self.session.elapsed_s
        rate = self._last_block.sample_rate_hz if self._last_block else 10000
        channels = len(self._names) or 17
        projected = elapsed * rate * (6 * channels + 12) / 1e6
        self._labels["rec"].setText(f"REC {elapsed:.1f}s ~{projected:.1f}MB")

    def _poll_status(self) -> None:
        poll_start = time.perf_counter()
        status_elapsed = 0.0
        dio_elapsed = 0.0
        try:
            if self.client is None:
                self._labels["phy"].setText("phy=-")
                self._labels["skip"].setText("skip=-")
                self._update_dio_label()
                return
            status_start = time.perf_counter()
            try:
                fields = self.client.status()
            except DaqError:
                self._labels["phy"].setText("phy=down")
                return
            finally:
                status_elapsed = time.perf_counter() - status_start
            self._labels["phy"].setText(f"phy={fields.get('link', '?')}")
            self._labels["skip"].setText(f"skip={fields.get('skip', '?')}")

            board = self.active_board
            entry = self.boards.get(board) if board else None
            if entry is None:
                return
            dio_start = time.perf_counter()
            try:
                dio_state = self.client.dio_status()
            except DaqError:
                entry.dio_text = "dio=-"
                entry.dio_tip = "DIO status unavailable (firmware may predate the DIO port)"
            else:
                entry.dio_text = (
                    f"dio dir={dio_state.direction:04x} out={dio_state.output:04x} "
                    f"in={dio_state.pins:04x} pull={dio_state.pull}"
                )
                entry.dio_tip = "GPIOE PE0-PE15; click Tools → Digital I/O... to change"
            finally:
                dio_elapsed = time.perf_counter() - dio_start
            self._update_dio_label()
            entry.clock_role = fields.get("clock", entry.clock_role)
            try:
                entry.clock_tick = int(fields.get("tick", entry.clock_tick))
            except ValueError:
                pass
            faulted = fields.get("fault", "none") == "sync-clock"
            if faulted:
                if board not in self._clock_warned:
                    self._clock_warned.add(board)
                    self._notify(f"FAULT: SYNC CLOCK on {board}")
                self._labels["clock"].setStyleSheet(
                    "color: #fff; background: #c0392b; padding: 1px 4px;"
                )
            else:
                self._clock_warned.discard(board)
                self._labels["clock"].setStyleSheet("")
            self._mark_tab_fault(board, faulted)
            self._update_clock_label()
        finally:
            self.metrics.record_poll(
                time.perf_counter() - poll_start, status_elapsed, dio_elapsed
            )

    def _update_actions(self) -> None:
        connected = self.client is not None
        streaming = bool(self.interpreter and self.interpreter.streaming)
        recording = bool(self.session and self.session.recording)
        self.act_connect.setEnabled(not recording)
        self.act_disconnect.setEnabled(connected)
        self.act_demo.setEnabled(not recording)
        self.act_start.setEnabled(connected and not streaming)
        self.act_stop.setEnabled(streaming)
        self.act_record.setEnabled(connected)
        self.act_record.setText("Stop REC" if recording else "Record")
        self.act_mark.setEnabled(recording)
        self.act_mark.setToolTip(
            "Add a marker to the current recording"
            if recording
            else "Start a recording first; markers are written to events.log"
        )

    def _rename_channel(self, row: int) -> None:
        from PySide6.QtWidgets import QInputDialog

        if not 0 <= row < len(self._names):
            return
        canonical = self._names[row]
        current = self.config.channel_names.get(canonical, canonical)
        text, accepted = QInputDialog.getText(
            self, "Channel name", f"Display name for {canonical}:", text=current
        )
        if not accepted:
            return
        alias = text.strip()
        if alias and alias != canonical:
            self.config.channel_names[canonical] = alias
        else:
            self.config.channel_names.pop(canonical, None)
        self._apply_channel_name(row)

    def _apply_channel_name(self, row: int) -> None:
        if not 0 <= row < len(self._names):
            return
        canonical = self._names[row]
        alias = self.config.channel_names.get(canonical, canonical)
        self.channels.set_display_name(row, alias)
        self.numeric.set_name(row, alias)
        self.trend.set_name(row, alias)

    def _set_temp_offset(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        value, accepted = QInputDialog.getDouble(
            self,
            "Temperature offset",
            "Offset added to the die temperature (deg C):",
            self.config.temp_offset_c,
            -20.0,
            20.0,
            1,
        )
        if accepted:
            self.config.temp_offset_c = value
            self._notify(f"temperature offset {value:+.1f} C")

    def _open_signal(self) -> None:
        client = self.client
        if client is None:
            self._notify("Connect to a board first")
            return
        state = {
            "wave": self.config.sig_wave,
            "freq": self.config.sig_freq,
            "amp": self.config.sig_amp,
            "offset": self.config.sig_offset,
        }
        dialog = SignalDialog(client.sig, state=state, parent=self)
        dialog.exec()
        current = dialog.state()
        self.config.sig_wave = str(current["wave"])
        self.config.sig_freq = float(current["freq"])
        self.config.sig_amp = int(current["amp"])
        self.config.sig_offset = int(current["offset"])
        self._notify(
            f"signal generator: {current['wave']} {current['freq']:.3f} Hz"
        )

    def _open_dio(self) -> None:
        client = self.client
        if client is None:
            self._notify("Connect to a board first")
            return
        if self._dio_dialog is None:
            dialog = DioDialog(
                client.dio, parent=self, on_changed=self._poll_status
            )
            dialog.setAttribute(Qt.WA_DeleteOnClose, True)
            dialog.finished.connect(self._dio_closed)
            self._dio_dialog = dialog
        else:
            dialog = self._dio_dialog
            dialog.set_sender(client.dio)
            dialog.refresh()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _dio_closed(self, _result: int = 0) -> None:
        self._dio_dialog = None
        if self.client is not None:
            self._poll_status()

    def _format_text(self, index: int, raw: int, frame=None) -> str:
        canonical = self._names[index] if 0 <= index < len(self._names) else ""
        fmt = self._overrides.get(canonical)
        if fmt is not None:
            return fmt.text(raw)
        if canonical == "TEMP" and frame is not None and self._vref_index is not None:
            vdda = units.vdda_from_vref(frame[self._vref_index])
            value = units.temperature_c(raw, vdda, self.config.temp_offset_c)
            return f"{value:.1f} °C"
        default = self._defaults.get(canonical)
        return default.text(raw) if default is not None else str(raw)

    def _open_scaling(self) -> None:
        if not self._names:
            self._notify("Connect to a board first")
            return
        dialog = ChannelScalingDialog(
            self._names, self._overrides, self._defaults, self
        )
        if dialog.exec() != QDialog.Accepted:
            return
        self._overrides = dialog.result_formats()
        self.config.channel_formats = {
            name: units.format_to_dict(fmt) for name, fmt in self._overrides.items()
        }
        self._notify(f"channel scaling updated for {len(self._overrides)} channel(s)")

    def _on_visibility(self, row: int, visible: bool) -> None:
        self.trend.set_visible(row, visible)
        self.numeric.set_visible(row, visible)
        entry = self.boards.get(self.active_board)
        if entry is None or not 0 <= row < len(self._names):
            return
        name = self._names[row]
        if visible:
            entry.visible.pop(name, None)
        else:
            entry.visible[name] = False
        self._persist_board_selection(entry)

    def _apply_visibility(self) -> None:
        entry = self.boards.get(self.active_board)
        for row, name in enumerate(self._names):
            visible = True if entry is None else entry.visible.get(name, True)
            self.channels.set_visible(row, visible)
            self.trend.set_visible(row, visible)
            self.numeric.set_visible(row, visible)

    def _on_log(self, row: int, logged: bool) -> None:
        entry = self.boards.get(self.active_board)
        if entry is None or not 0 <= row < len(self._names):
            return
        name = self._names[row]
        if logged:
            entry.logged.pop(name, None)
        else:
            entry.logged[name] = False
        self._persist_board_selection(entry)

    def _apply_log(self) -> None:
        entry = self.boards.get(self.active_board)
        for row, name in enumerate(self._names):
            logged = True if entry is None else entry.logged.get(name, True)
            self.channels.set_logged(row, logged)

    def _log_names(self) -> list[str]:
        entry = self.boards.get(self.active_board)
        if entry is None:
            return list(self._names)
        return [name for name in self._names if entry.logged.get(name, True)]

    def _persist_board_selection(self, entry: BoardSession) -> None:
        visible = {name: value for name, value in entry.visible.items() if not value}
        logged = {name: value for name, value in entry.logged.items() if not value}
        data: dict[str, dict] = {}
        if visible:
            data["visible"] = visible
        if logged:
            data["log"] = logged
        # An empty entry is explicit: it stops the legacy global visibility from
        # being re-applied on the next connection.
        self.config.board_channels[entry.board] = data

    def _show_all_channels(self) -> None:
        entry = self.boards.get(self.active_board)
        if entry is not None:
            entry.visible.clear()
            self._persist_board_selection(entry)
        for row in range(len(self._names)):
            self.channels.set_visible(row, True)
            self.trend.set_visible(row, True)
            self.numeric.set_visible(row, True)
        self._notify(
            f"all channels visible"
            + (f" on {self.active_board}" if self.active_board else "")
        )

    def _set_view_mode(self, mode: str) -> None:
        if mode not in ("tabs", "grid", "overlay"):
            mode = "tabs"
        self.config.view_mode = mode
        self.view_area.set_mode(mode)
        for key, action in self._layout_actions.items():
            action.setChecked(key == mode)

    def _set_grid_columns(self, columns: int) -> None:
        columns = max(0, int(columns))
        self.config.grid_columns = columns
        self.view_area.set_columns(columns)
        for count, action in self._column_actions.items():
            action.setChecked(count == columns)

    def _on_overlay_channel(self, name: str) -> None:
        if name:
            self.config.overlay_channel = name

    def _toggle_console(self, visible: bool) -> None:
        if visible:
            self.console.setVisible(True)
            if self._console_last:
                self.splitter.setSizes(self._console_last)
        else:
            sizes = self.splitter.sizes()
            if len(sizes) == 2 and sizes[1] > 0:
                self._console_last = sizes
            self.console.setVisible(False)

    # -- helpers -----------------------------------------------------------

    def _notify(self, text: str) -> None:
        self.console.append(text)
        self.statusBar().showMessage(text, 5000)

    def save_settings(self) -> None:
        self.config.board = self.board_edit.text().strip() or self.config.board
        self.config.geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self.config.window_state = bytes(self.saveState().toBase64()).decode("ascii")
        sizes = self.splitter.sizes()
        if self.console.isVisible() and len(sizes) == 2 and sizes[1] > 0:
            self.config.splitter_sizes = list(sizes)
        elif self._console_last:
            self.config.splitter_sizes = list(self._console_last)
        save_config(self.config)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        try:
            self._disconnect_client()
            self._block_batcher.stop()
            if self.simulator is not None:
                self.simulator.stop()
                self.simulator = None
            self.save_settings()
        finally:
            super().closeEvent(event)

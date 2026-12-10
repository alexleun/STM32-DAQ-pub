"""Main window: toolbar, live trend, channel list, numeric panel, console."""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, units
from ..client import ClientStats, DaqClient, DaqError
from ..interp import Interpreter
from ..paths import resolve_capture_root
from ..session import Session, SessionError
from ..sim import Simulator
from .channels import ChannelPanel
from .config import AppConfig, load as load_config, save as save_config
from .console import ConsolePane
from .netcheckdialog import NetworkDialog
from .numeric import NumericPanel
from .scaling import ChannelScalingDialog
from .trend import TrendWidget


class _Bridge(QObject):
    block = Signal(object)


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
    ) -> None:
        super().__init__(parent)
        self.config = config or load_config()
        self.control_port = control_port
        self.data_port = data_port if data_port is not None else self.config.data_port
        self.client: DaqClient | None = None
        self.session: Session | None = None
        self.interpreter: Interpreter | None = None
        self.simulator: Simulator | None = None
        self._last_block = None
        self._t0_board: int | None = None
        self._names: list[str] = []
        self._vref_index: int | None = None
        self._temp_index: int | None = None
        self._defaults: dict[str, units.ChannelFormat] = {}
        self._overrides: dict[str, units.ChannelFormat] = {}
        self._console_last: list[int] | None = None

        self._bridge = _Bridge()
        self._block_callback = self._bridge.block.emit
        self._bridge.block.connect(self._on_block_gui)

        self._build_ui()
        if self.config.geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.config.geometry.encode()))
        if self.config.window_state:
            self.restoreState(QByteArray.fromBase64(self.config.window_state.encode()))
        if self.config.splitter_sizes:
            self.splitter.setSizes(self.config.splitter_sizes)

        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(200)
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
        self.channels = ChannelPanel()
        self.numeric = NumericPanel()
        self.console = ConsolePane()

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.trend)
        splitter.addWidget(self.console)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([560, 180])
        self.setCentralWidget(splitter)
        self.splitter = splitter

        channels_dock = QDockWidget("Channels", self)
        channels_dock.setObjectName("channels-dock")
        channels_dock.setWidget(self.channels)
        self.addDockWidget(Qt.LeftDockWidgetArea, channels_dock)

        numeric_dock = QDockWidget("Values", self)
        numeric_dock.setObjectName("numeric-dock")
        numeric_dock.setWidget(self.numeric)
        numeric_dock.setMaximumWidth(280)
        self.addDockWidget(Qt.RightDockWidgetArea, numeric_dock)

        self.channels_dock = channels_dock
        self.numeric_dock = numeric_dock
        self.resizeDocks([channels_dock, numeric_dock], [220, 220], Qt.Horizontal)

        # Closing a dock with [x] must be reversible.
        view_menu = self.menuBar().addMenu("&View")
        for dock in (channels_dock, numeric_dock):
            view_menu.addAction(dock.toggleViewAction())
        self.act_console = QAction("Console", self)
        self.act_console.setCheckable(True)
        self.act_console.setChecked(True)
        self.act_console.toggled.connect(self._toggle_console)
        view_menu.addAction(self.act_console)
        view_menu.addSeparator()
        self.act_show_all = QAction("Show all channels", self)
        self.act_show_all.triggered.connect(self._show_all_channels)
        view_menu.addAction(self.act_show_all)

        tools_menu = self.menuBar().addMenu("&Tools")
        self.act_scaling = QAction("Channel scaling...", self)
        self.act_scaling.triggered.connect(self._open_scaling)
        tools_menu.addAction(self.act_scaling)
        self.act_temp_offset = QAction("Temperature offset...", self)
        self.act_temp_offset.triggered.connect(self._set_temp_offset)
        tools_menu.addAction(self.act_temp_offset)

        self.channels.visibility_changed.connect(self._on_visibility)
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
        self.act_pause.toggled.connect(self.trend.set_paused)

        for action in (
            self.act_scan,
            self.act_connect,
            self.act_demo,
            self.act_start,
            self.act_stop,
            self.act_record,
            self.act_mark,
            self.act_pause,
        ):
            toolbar.addAction(action)

        self._labels: dict[str, QLabel] = {}
        for key in ("pps", "lost", "invalid", "skip", "rate", "vref", "temp", "phy", "rec"):
            label = QLabel(f"{key}=-")
            label.setMinimumWidth(70)
            self.statusBar().addPermanentWidget(label)
            self._labels[key] = label

    # -- connection --------------------------------------------------------

    def connect_to(self, board: str | None = None) -> bool:
        if board:
            self.config.board = board
            self.board_edit.setText(board)
        if self.config.board in ("", "0.0.0.0"):
            self._notify("ERR enter a board address")
            return False

        self._disconnect_client()
        client = DaqClient(
            self.config.board,
            control_port=self.control_port,
            data_port=self.data_port,
            timeout=0.5,
        )
        try:
            device = client.connect()
        except DaqError as exc:
            client.close()
            self._notify(f"ERR connect {self.config.board}: {exc}")
            return False

        self.client = client
        client.subscribe(self._block_callback)
        self.session = Session(
            client,
            capture_root=resolve_capture_root(self.config.capture_root or None),
        )
        self.interpreter = Interpreter(
            client,
            self.session,
            schedule=lambda seconds, callback: QTimer.singleShot(
                int(seconds * 1000), callback
            ),
            on_change=self._update_actions,
        )
        self.console.set_interpreter(self.interpreter)

        scales = [desc.scale_uv for desc in device.descriptors]
        self._names = list(device.names)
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
        self.trend.configure(device.names)
        self.channels.configure(device.names, device.units, scales)
        self.numeric.configure(device.names, scales)
        for index in range(len(self._names)):
            self._apply_channel_name(index)
        self._apply_visibility()
        self._last_block = None
        self._t0_board = None
        self.setWindowTitle(f"STM32-DAQ - {device.board}")
        self._notify(
            f"connected {device.board} fw={device.firmware} "
            f"ch={device.channels} rate={device.rate_hz}"
        )
        self._update_actions()
        return True

    def _connect_clicked(self) -> None:
        self.connect_to(self.board_edit.text().strip())

    def _disconnect_client(self) -> None:
        if self.session is not None and self.session.recording:
            try:
                self._stop_recording()
            except SessionError:
                pass
        if self.client is not None:
            # Tell the board to stop before dropping the socket, so it does not
            # keep streaming into a closed port after the window closes.
            if self.interpreter is not None and self.interpreter.streaming:
                try:
                    self.interpreter.execute("stream stop")
                except Exception:
                    pass
            try:
                self.client.unsubscribe(self._block_callback)
            except Exception:
                pass
            self.client.close()
            self.client = None
        self.session = None
        self.interpreter = None
        self.console.set_interpreter(None)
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

    # -- recording ---------------------------------------------------------

    def start_recording(
        self, run_name: str = "", operator: str | None = None, note: str = ""
    ) -> bool:
        if self.session is None or self.session.recording:
            return False
        if self.interpreter is None or not self.interpreter.streaming:
            if not self.start_stream():
                return False
        try:
            folder = self.session.start(
                run_name=run_name,
                operator=operator if operator is not None else self.config.operator,
                note=note,
            )
        except (SessionError, OSError) as exc:
            self._notify(f"ERR record: {exc}")
            return False
        if operator is not None:
            self.config.operator = operator
        self._notify(f"recording -> {folder}")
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

    def _on_block_gui(self, block) -> None:
        if self._t0_board is None:
            self._t0_board = block.timestamp_ms
        start = (block.timestamp_ms - self._t0_board) / 1000.0
        self.trend.append_block(start, block)
        self._last_block = block

    def _tick(self) -> None:
        if self.trend.curve_count and not self.trend.paused:
            self.trend.redraw()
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
        self._update_rec_label()

    def _apply_stats(self, stats: ClientStats) -> None:
        self._labels["pps"].setText(f"pps={stats.pps:.0f}")
        self._labels["lost"].setText(f"lost={stats.lost}")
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
        if self.client is None:
            self._labels["phy"].setText("phy=-")
            self._labels["skip"].setText("skip=-")
            return
        try:
            fields = self.client.status()
        except DaqError:
            self._labels["phy"].setText("phy=down")
            return
        self._labels["phy"].setText(f"phy={fields.get('link', '?')}")
        self._labels["skip"].setText(f"skip={fields.get('skip', '?')}")

    def _update_actions(self) -> None:
        connected = self.client is not None
        streaming = bool(self.interpreter and self.interpreter.streaming)
        recording = bool(self.session and self.session.recording)
        self.act_connect.setEnabled(not recording)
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
        if 0 <= row < len(self._names):
            self.config.channel_visible[self._names[row]] = visible

    def _apply_visibility(self) -> None:
        for row, name in enumerate(self._names):
            visible = self.config.channel_visible.get(name, True)
            self.channels.set_visible(row, visible)
            self.trend.set_visible(row, visible)

    def _show_all_channels(self) -> None:
        for row in range(len(self._names)):
            self.channels.set_visible(row, True)
            self.trend.set_visible(row, True)
        self.config.channel_visible.clear()
        self._notify("all channels visible")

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
            if self.simulator is not None:
                self.simulator.stop()
                self.simulator = None
            self.save_settings()
        finally:
            super().closeEvent(event)

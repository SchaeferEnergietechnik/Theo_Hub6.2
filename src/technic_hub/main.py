from __future__ import annotations

import asyncio
import math
import sys
from concurrent.futures import CancelledError, Future
from typing import Any

from PySide6.QtCore import QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QCloseEvent,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QSplashScreen,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .hub import HubConnection
from .mk6 import MouldKingMK6Connection
from .mk6_protocol import MK6_PORTS
from .models import PORTS, Block, Program
from .runner import ProgramRunner
from .seasons import SeasonOverlay
from .simulator import SimulatorHub
from .storage import ProgramStore


BLOCK_LABELS = {
    "motor": "Motor starten",
    "stop": "Motor stoppen",
    "wait": "Warten",
    "wait_sensor": "Auf Sensor warten",
    "repeat_previous": "Vorherige Schritte wiederholen",
}


class AppSignals(QObject):
    hubs_found = Signal(object)
    connected = Signal(str)
    connection_failed = Signal(str)
    disconnected = Signal(str)
    sensor_value = Signal(int, int)
    progress = Signal(int, str)
    finished = Signal(object)
    motor_value = Signal(str, int)
    error = Signal(str)


class BlockDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        block: Block | None = None,
        ports: tuple[str, ...] = PORTS,
        sensor_supported: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Programmschritt bearbeiten")
        self.setMinimumWidth(430)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.kind = QComboBox()
        for key, label in BLOCK_LABELS.items():
            if key == "wait_sensor" and not sensor_supported and (
                block is None or block.kind != key
            ):
                continue
            self.kind.addItem(label, key)
        form.addRow("Schritttyp", self.kind)

        self.port = QComboBox()
        self.port.addItems(ports)
        self.power = QSpinBox()
        self.power.setRange(-100, 100)
        self.power.setValue(50)
        self.power.setSuffix(" %")
        self.duration = QSpinBox()
        self.duration.setRange(0, 600_000)
        self.duration.setSingleStep(100)
        self.duration.setValue(1000)
        self.duration.setSuffix(" ms (0 = dauerhaft)")
        self.comparison = QComboBox()
        self.comparison.addItems((">=", ">", "<=", "<", "="))
        self.threshold = QSpinBox()
        self.threshold.setRange(-2_147_483_648, 2_147_483_647)
        self.timeout = QSpinBox()
        self.timeout.setRange(100, 600_000)
        self.timeout.setSingleStep(100)
        self.timeout.setValue(5000)
        self.timeout.setSuffix(" ms")
        self.repeat_steps = QSpinBox()
        self.repeat_steps.setRange(1, 100)
        self.repeat_steps.setValue(1)
        self.repeat_count = QSpinBox()
        self.repeat_count.setRange(2, 1000)
        self.repeat_count.setValue(2)

        self.rows = (
            ("Port", self.port),
            ("Leistung", self.power),
            ("Dauer", self.duration),
            ("Vergleich", self.comparison),
            ("Schwellenwert", self.threshold),
            ("Zeitlimit", self.timeout),
            ("Anzahl vorheriger Schritte", self.repeat_steps),
            ("Gesamtzahl der Durchläufe", self.repeat_count),
        )
        for label, widget in self.rows:
            form.addRow(label, widget)
            widget.setObjectName(label)
        self.form = form
        self.sensor_supported = sensor_supported

        layout.addLayout(form)
        self.info = QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.kind.currentIndexChanged.connect(self._update_fields)
        if block:
            self._load(block)
        self._update_fields()

    def _load(self, block: Block) -> None:
        index = self.kind.findData(block.kind)
        self.kind.setCurrentIndex(max(0, index))
        p = block.parameters
        self.port.setCurrentText(str(p.get("port", "A")))
        self.power.setValue(int(p.get("power", 50)))
        self.duration.setValue(int(p.get("duration_ms", 1000)))
        self.comparison.setCurrentText(str(p.get("comparison", ">=")))
        self.threshold.setValue(int(p.get("threshold", 0)))
        self.timeout.setValue(int(p.get("timeout_ms", 5000)))
        self.repeat_steps.setValue(int(p.get("steps", 1)))
        self.repeat_count.setValue(int(p.get("count", 2)))

    def _update_fields(self) -> None:
        kind = str(self.kind.currentData())
        for widget in (self.port, self.power, self.duration, self.comparison, self.threshold, self.timeout, self.repeat_steps, self.repeat_count):
            widget.hide()
            label = self.form.labelForField(widget)
            if label:
                label.hide()

        visible: tuple[QWidget, ...]
        if kind == "motor":
            visible = (self.port, self.power, self.duration)
            text = "Die Leistungsangabe darf auch negativ sein, um die Richtung umzukehren."
        elif kind == "stop":
            visible = (self.port,)
            text = "Der ausgewählte Motor wird angehalten."
        elif kind == "wait":
            visible = (self.duration,)
            text = "Das Programm pausiert, während laufende Motoren weiterlaufen."
        elif kind == "wait_sensor":
            visible = (self.port, self.comparison, self.threshold, self.timeout)
            text = (
                "Vorher sollte der passende Sensor an diesem Port angeschlossen sein."
                if self.sensor_supported
                else "Dieses Gerät liefert keine Sensorwerte; der Schritt lässt sich damit nicht ausführen."
            )
        else:
            visible = (self.repeat_steps, self.repeat_count)
            text = "Wiederholt direkt vorausgehende, normale Schritte. Die Gesamtzahl enthält den ersten Durchlauf."

        for widget in visible:
            widget.show()
            label = self.form.labelForField(widget)
            if label:
                label.show()
        self.info.setText(text)

    def result_block(self) -> Block:
        kind = str(self.kind.currentData())
        if kind == "motor":
            params = {
                "port": self.port.currentText(),
                "power": self.power.value(),
                "duration_ms": self.duration.value(),
            }
        elif kind == "stop":
            params = {"port": self.port.currentText()}
        elif kind == "wait":
            params = {"duration_ms": self.duration.value()}
        elif kind == "wait_sensor":
            params = {
                "port": self.port.currentText(),
                "comparison": self.comparison.currentText(),
                "threshold": self.threshold.value(),
                "timeout_ms": self.timeout.value(),
            }
        else:
            params = {
                "steps": self.repeat_steps.value(),
                "count": self.repeat_count.value(),
            }
        return Block(kind, params)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Technic Hub Studio")
        self.resize(1100, 720)
        self.program = Program("Mein Programm")
        self.store = ProgramStore()
        self.signals = AppSignals()
        self.hub = HubConnection()
        self.hub.start()
        self.mk6 = MouldKingMK6Connection()
        self.simulator = SimulatorHub()
        self.sensor_values: dict[str, int] = {}
        self.run_future: Future[Any] | None = None
        self.runner: ProgramRunner | None = None

        self.hub.sensor_callback = lambda port, value: self.signals.sensor_value.emit(port, value)
        self.hub.disconnected_callback = self.signals.disconnected.emit
        self.hub.error_callback = self.signals.error.emit
        self.simulator.sensor_callback = lambda port, value: self.signals.sensor_value.emit(port, value)
        self.simulator.motor_callback = lambda port, power: self.signals.motor_value.emit(port, power)

        self.signals.hubs_found.connect(self._choose_hub)
        self.signals.connected.connect(self._connected)
        self.signals.connection_failed.connect(self._connection_failed)
        self.signals.disconnected.connect(self._disconnected)
        self.signals.sensor_value.connect(self._sensor_received)
        self.signals.progress.connect(self._progress)
        self.signals.finished.connect(self._run_finished)
        self.signals.motor_value.connect(self._motor_updated)
        self.signals.error.connect(self._show_error)

        self._build_ui()
        self._device_type_changed()
        self._load_library()

    def _build_ui(self) -> None:
        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(14, 14, 14, 14)
        outer.addLayout(self._connection_bar())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._program_tab(), "Programm")
        self.tabs.addTab(self._manual_tab(), "Manuell")
        self.tabs.addTab(self._sensor_tab(), "Sensoren")
        outer.addWidget(self.tabs)
        self.status_label = QLabel("Bereit. Verbinde einen Technic Hub oder aktiviere den Simulator.")
        self.status_label.setStyleSheet("padding: 7px; background: #eef2f6; border-radius: 5px;")
        outer.addWidget(self.status_label)
        self.setCentralWidget(central)
        self.season_overlay = SeasonOverlay(self)

        save_action = QAction("Programm speichern", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self._save_program)
        self.menuBar().addAction(save_action)

        emergency_shortcut = QShortcut(QKeySequence("Esc"), self)
        emergency_shortcut.activated.connect(self._emergency_stop)

    def _connection_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        self.connection_label = QLabel("● Nicht verbunden")
        self.connection_label.setStyleSheet("font-weight: 700; color: #b42318;")
        self.device_type = QComboBox()
        self.device_type.addItem("LEGO Technic Hub", "lego")
        self.device_type.addItem("Mould King MK6.0", "mk6")
        self.device_type.currentIndexChanged.connect(self._device_type_changed)
        self.mk6_device = QComboBox()
        self.mk6_device.addItems(("Geräteplatz 1", "Geräteplatz 2", "Geräteplatz 3"))
        self.connect_button = QPushButton("Hub suchen && verbinden")
        self.connect_button.clicked.connect(self._discover)
        self.disconnect_button = QPushButton("Trennen")
        self.disconnect_button.setEnabled(False)
        self.disconnect_button.clicked.connect(self._disconnect)
        self.simulation = QCheckBox("Simulator verwenden")
        self.simulation.toggled.connect(self._simulation_toggled)
        bar.addWidget(self.connection_label)
        bar.addStretch()
        bar.addWidget(self.simulation)
        bar.addWidget(self.device_type)
        bar.addWidget(self.mk6_device)
        bar.addWidget(self.connect_button)
        bar.addWidget(self.disconnect_button)
        emergency = QPushButton("■ NOT-STOP")
        emergency.setMinimumHeight(52)
        emergency.setMinimumWidth(150)
        emergency.setStyleSheet(
            "background-color: #d92d20; color: white; font-size: 16px; "
            "font-weight: 800; border: 2px solid #b42318; border-radius: 8px;"
        )
        emergency.setToolTip("Stoppt alle Motoren sofort (Taste Esc)")
        emergency.clicked.connect(self._emergency_stop)
        bar.addWidget(emergency)
        return bar

    def _program_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        app_title = QLabel("Technic Hub Studio")
        app_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        app_title.setStyleSheet(
            "font-size: 20px; font-weight: 800; color: #175cd3; "
            "padding: 4px 0 8px 0;"
        )
        layout.addWidget(app_title)
        header = QHBoxLayout()
        header.addWidget(QLabel("Programm:"))
        self.program_name = QLineEdit(self.program.name)
        header.addWidget(self.program_name, 1)
        self.saved_programs = QComboBox()
        self.saved_programs.currentIndexChanged.connect(self._load_selected_program)
        header.addWidget(QLabel("Gespeichert:"))
        header.addWidget(self.saved_programs, 1)
        save = QPushButton("Speichern")
        save.clicked.connect(self._save_program)
        header.addWidget(save)
        layout.addLayout(header)

        splitter = QSplitter()
        self.block_list = QListWidget()
        self.block_list.itemDoubleClicked.connect(lambda _item: self._edit_block())
        splitter.addWidget(self.block_list)
        help_box = QGroupBox("So funktioniert es")
        help_layout = QVBoxLayout(help_box)
        hint = QLabel(
            "1. Schritt hinzufügen\n"
            "2. Port, Leistung und Dauer festlegen\n"
            "3. Optional Sensor- oder Wiederholschritte ergänzen\n"
            "4. Hub verbinden oder Simulator einschalten\n"
            "5. Programm starten"
        )
        hint.setAlignment(Qt.AlignmentFlag.AlignTop)
        hint.setWordWrap(True)
        help_layout.addWidget(hint)
        splitter.addWidget(help_box)
        splitter.setSizes((760, 260))
        layout.addWidget(splitter, 1)

        controls = QHBoxLayout()
        add = QPushButton("+ Schritt")
        add.clicked.connect(self._add_block)
        edit = QPushButton("Bearbeiten")
        edit.clicked.connect(self._edit_block)
        up = QPushButton("↑")
        up.clicked.connect(lambda: self._move_block(-1))
        down = QPushButton("↓")
        down.clicked.connect(lambda: self._move_block(1))
        delete = QPushButton("Löschen")
        delete.clicked.connect(self._delete_block)
        controls.addWidget(add)
        controls.addWidget(edit)
        controls.addWidget(up)
        controls.addWidget(down)
        controls.addWidget(delete)
        controls.addStretch()
        self.stop_button = QPushButton("Stopp")
        self.stop_button.clicked.connect(self._stop_program)
        self.stop_button.setEnabled(False)
        self.run_button = QPushButton("▶ Programm starten")
        self.run_button.clicked.connect(self._run_program)
        controls.addWidget(self.stop_button)
        controls.addWidget(self.run_button)
        layout.addLayout(controls)
        return tab

    def _manual_tab(self) -> QWidget:
        tab = QWidget()
        grid = QGridLayout(tab)
        self.motor_sliders: dict[str, QSlider] = {}
        self.motor_values: dict[str, QLabel] = {}
        for column, port in enumerate(MK6_PORTS):
            box = QGroupBox(f"Motor {port}")
            column_layout = QVBoxLayout(box)
            slider = QSlider(Qt.Orientation.Vertical)
            slider.setRange(-100, 100)
            slider.setTickPosition(QSlider.TickPosition.TicksBothSides)
            slider.setTickInterval(25)
            slider.valueChanged.connect(lambda value, p=port: self._manual_motor(p, value))
            slider.setMinimumHeight(250)
            value = QLabel("0 %")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            stop = QPushButton("Stopp")
            stop.clicked.connect(lambda _checked=False, p=port: self._stop_manual_motor(p))
            column_layout.addWidget(slider, 0, Qt.AlignmentFlag.AlignHCenter)
            column_layout.addWidget(value)
            column_layout.addWidget(stop)
            grid.addWidget(box, 0, column)
            self.motor_sliders[port] = slider
            self.motor_values[port] = value
        return tab

    def _sensor_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        note = QLabel(
            "Ein Sensor muss am entsprechenden Port angeschlossen sein. "
            "Die App empfängt Werte im Standardmodus des Geräts."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.sensor_labels: dict[str, QLabel] = {}
        self.sensor_inputs: dict[str, QSpinBox] = {}
        grid = QGridLayout()
        for row, port in enumerate(PORTS):
            watch = QPushButton(f"Sensor {port} überwachen")
            watch.clicked.connect(lambda _checked=False, p=port: self._watch_sensor(p))
            value = QLabel("—")
            value.setStyleSheet("font-size: 22px; font-weight: 700;")
            simulator_value = QSpinBox()
            simulator_value.setRange(-2_147_483_648, 2_147_483_647)
            simulator_value.valueChanged.connect(
                lambda new_value, p=port: self.simulator.set_sensor(p, new_value)
            )
            simulator_value.setEnabled(False)
            grid.addWidget(watch, row, 0)
            grid.addWidget(QLabel("Aktuell:"), row, 1)
            grid.addWidget(value, row, 2)
            grid.addWidget(QLabel("Simulatorwert:"), row, 3)
            grid.addWidget(simulator_value, row, 4)
            self.sensor_labels[port] = value
            self.sensor_inputs[port] = simulator_value
        layout.addLayout(grid)
        layout.addStretch()
        return tab

    def _discover(self) -> None:
        self.connect_button.setEnabled(False)
        if self.device_type.currentData() == "mk6":
            device = self.mk6_device.currentIndex() + 1
            self.status_label.setText(
                f"Starte Bluetooth-Steuerung für MK6.0, Geräteplatz {device} …"
            )
            future = self.hub.submit(self.mk6.connect(device))
            future.add_done_callback(self._connection_done)
        else:
            self.status_label.setText(
                "Suche nach Technic Hubs … Stelle sicher, dass der Hub eingeschaltet ist."
            )
            future = self.hub.submit(self.hub.discover())
            future.add_done_callback(self._discovery_done)

    def _discovery_done(self, future: Future[Any]) -> None:
        try:
            self.signals.hubs_found.emit(future.result())
        except Exception as exc:
            self.signals.error.emit(str(exc))
            self.signals.hubs_found.emit([])

    def _choose_hub(self, hubs: list[tuple[str, str]]) -> None:
        self.connect_button.setEnabled(True)
        if not hubs:
            self._show_error(
                "Kein LEGO Technic Hub gefunden. Schalte den Hub ein, aktiviere Bluetooth "
                "und drücke eine Taste am Hub, bis er blinkt."
            )
            return
        choices = [f"{name} ({address})" for name, address in hubs]
        if len(choices) == 1:
            index = 0
        else:
            selected, accepted = QInputDialog.getItem(
                self,
                "Technic Hub auswählen",
                "Gefundene Hubs:",
                choices,
                0,
                False,
            )
            if not accepted:
                return
            index = choices.index(selected)
        _name, address = hubs[index]
        future = self.hub.submit(self.hub.connect(address))
        future.add_done_callback(self._connection_done)

    def _connection_done(self, future: Future[Any]) -> None:
        try:
            name = future.result()
            self.signals.connected.emit(str(name))
        except Exception as exc:
            self.signals.connection_failed.emit(f"Verbindung fehlgeschlagen: {exc}")

    def _connection_failed(self, message: str) -> None:
        self.connect_button.setEnabled(not self.simulation.isChecked())
        self._show_error(message)

    def _connected(self, name: str) -> None:
        self.connection_label.setText(f"● Verbunden: {name}")
        self.connection_label.setStyleSheet("font-weight: 700; color: #067647;")
        self.disconnect_button.setEnabled(True)
        self.device_type.setEnabled(False)
        self.mk6_device.setEnabled(False)
        self.connect_button.setEnabled(False)
        self.simulation.setChecked(False)
        self.status_label.setText("Modul verbunden. Programme und manuelle Steuerung sind bereit.")

    def _disconnect(self) -> None:
        future = self.hub.submit(self._selected_connection().disconnect())
        future.add_done_callback(self._disconnect_done)

    def _disconnect_done(self, future: Future[Any]) -> None:
        try:
            future.result()
            self.signals.disconnected.emit("Verbindung getrennt.")
        except Exception as exc:
            self.signals.error.emit(str(exc))

    def _disconnected(self, message: str) -> None:
        self.connection_label.setText("● Nicht verbunden")
        self.connection_label.setStyleSheet("font-weight: 700; color: #b42318;")
        self.disconnect_button.setEnabled(False)
        self.device_type.setEnabled(True)
        self.mk6_device.setEnabled(True)
        self.connect_button.setEnabled(not self.simulation.isChecked())
        self.status_label.setText(message)

    def _device_type_changed(self) -> None:
        mk6_selected = self.device_type.currentData() == "mk6"
        self.mk6_device.setVisible(mk6_selected)
        self.connect_button.setText(
            "MK6.0 verbinden" if mk6_selected else "Hub suchen && verbinden"
        )
        connected = self.hub.is_connected or self.mk6.is_connected
        self.connect_button.setEnabled(not self.simulation.isChecked() and not connected)
        for port, slider in self.motor_sliders.items():
            available = mk6_selected or port in PORTS
            slider.setEnabled(available)
            if not available:
                slider.blockSignals(True)
                slider.setValue(0)
                slider.blockSignals(False)
                self.motor_values[port].setText("0 %")
        self.tabs.setTabEnabled(2, not mk6_selected)

    def _simulation_toggled(self, enabled: bool) -> None:
        for control in self.sensor_inputs.values():
            control.setEnabled(enabled)
        if enabled:
            self.connection_label.setText("● Simulator aktiv")
            self.connection_label.setStyleSheet("font-weight: 700; color: #175cd3;")
            self.status_label.setText("Simulator aktiv. Sensorwerte können im Sensor-Tab verändert werden.")
        elif not self.hub.is_connected and not self.mk6.is_connected:
            self._disconnected("Simulator deaktiviert. Kein Hub verbunden.")
        self._device_type_changed()

    def _selected_connection(self) -> HubConnection | MouldKingMK6Connection:
        if self.device_type.currentData() == "mk6":
            return self.mk6
        return self.hub

    def _selected_ports(self) -> tuple[str, ...]:
        if self.device_type.currentData() == "mk6":
            return MK6_PORTS
        return PORTS

    def _add_block(self) -> None:
        dialog = BlockDialog(
            self,
            ports=self._selected_ports(),
            sensor_supported=self.device_type.currentData() != "mk6",
        )
        if dialog.exec():
            self.program.blocks.append(dialog.result_block())
            self._refresh_blocks()

    def _edit_block(self) -> None:
        index = self.block_list.currentRow()
        if index < 0:
            return
        dialog = BlockDialog(
            self,
            self.program.blocks[index],
            self._selected_ports(),
            sensor_supported=self.device_type.currentData() != "mk6",
        )
        if dialog.exec():
            self.program.blocks[index] = dialog.result_block()
            self._refresh_blocks()
            self.block_list.setCurrentRow(index)

    def _move_block(self, delta: int) -> None:
        index = self.block_list.currentRow()
        target = index + delta
        if 0 <= index < len(self.program.blocks) and 0 <= target < len(self.program.blocks):
            self.program.blocks[index], self.program.blocks[target] = (
                self.program.blocks[target],
                self.program.blocks[index],
            )
            self._refresh_blocks()
            self.block_list.setCurrentRow(target)

    def _delete_block(self) -> None:
        index = self.block_list.currentRow()
        if index >= 0:
            self.program.blocks.pop(index)
            self._refresh_blocks()

    def _refresh_blocks(self) -> None:
        self.block_list.clear()
        for index, block in enumerate(self.program.blocks, 1):
            icon = "⚙" if block.kind in ("motor", "stop") else "◆"
            self.block_list.addItem(QListWidgetItem(f"{index:02d}  {icon}  {block.description()}"))

    def _load_library(self) -> None:
        self.saved_programs.blockSignals(True)
        self.saved_programs.clear()
        try:
            programs = self.store.load()
            self.saved_programs.addItem("Programm auswählen …", None)
            for index, program in enumerate(programs):
                self.saved_programs.addItem(program.name, index)
        except ValueError as exc:
            self._show_error(str(exc))
        self.saved_programs.blockSignals(False)

    def _load_selected_program(self) -> None:
        index = self.saved_programs.currentData()
        if index is None:
            return
        try:
            self.program = self.store.load()[int(index)]
            self.program_name.setText(self.program.name)
            self._refresh_blocks()
            self.status_label.setText(f"Programm „{self.program.name}“ geladen.")
        except (ValueError, IndexError) as exc:
            self._show_error(str(exc))

    def _save_program(self) -> None:
        self.program.name = self.program_name.text().strip() or "Mein Programm"
        try:
            programs = self.store.load()
            for index, existing in enumerate(programs):
                if existing.name == self.program.name:
                    programs[index] = self.program
                    break
            else:
                programs.append(self.program)
            self.store.save(programs)
            self._load_library()
            self.status_label.setText(f"Programm „{self.program.name}“ gespeichert.")
        except ValueError as exc:
            self._show_error(str(exc))

    def _active_hub(self) -> HubConnection | MouldKingMK6Connection | SimulatorHub | None:
        if self.simulation.isChecked():
            return self.simulator
        if self.device_type.currentData() == "mk6" and self.mk6.is_connected:
            return self.mk6
        if self.hub.is_connected:
            return self.hub
        return None

    def _run_program(self) -> None:
        hub = self._active_hub()
        if hub is None:
            self._show_error("Verbinde zuerst einen Technic Hub oder aktiviere den Simulator.")
            return
        if self.run_future and not self.run_future.done():
            return
        if not self.program.blocks:
            self._show_error("Das Programm enthält noch keine Schritte.")
            return
        self.runner = ProgramRunner(
            hub,
            lambda port: self.sensor_values.get(port),
            self.signals.progress.emit,
        )
        self.run_future = self.hub.submit(self._guarded_run(self.runner, self.program))
        self.run_future.add_done_callback(self.signals.finished.emit)
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status_label.setText("Programm wird ausgeführt …")

    async def _guarded_run(self, runner: ProgramRunner, program: Program) -> None:
        try:
            await runner.run(program)
        except asyncio.CancelledError:
            await runner.stop_all()
            raise
        except Exception:
            await runner.stop_all()
            raise

    def _stop_program(self) -> None:
        if self.runner:
            self.runner.cancel()
        self.status_label.setText("Programm wird gestoppt …")

    def _emergency_stop(self) -> None:
        if self.runner:
            self.runner.cancel()

        for port, slider in self.motor_sliders.items():
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)
            self.motor_values[port].setText("0 %")

        hub = self._active_hub()
        if hub is not None:
            future = self.hub.submit(self._stop_all_motors(hub))
            future.add_done_callback(self._operation_done)

        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.status_label.setText("NOT-STOP: Alle Motoren wurden angehalten.")

    async def _stop_all_motors(
        self,
        hub: HubConnection | MouldKingMK6Connection | SimulatorHub,
    ) -> None:
        for port in getattr(hub, "motor_ports", PORTS):
            await hub.stop_motor(port)

    def _run_finished(self, result: Any) -> None:
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        try:
            result.result()
            self.status_label.setText("Programm erfolgreich abgeschlossen.")
        except CancelledError:
            self.status_label.setText("Programm gestoppt.")
        except Exception as exc:
            self.status_label.setText("Programm mit Fehler beendet.")
            self._show_error(str(exc))

    def _progress(self, index: int, description: str) -> None:
        self.block_list.setCurrentRow(index)
        self.status_label.setText(f"Schritt {index + 1}: {description}")

    def _manual_motor(self, port: str, power: int) -> None:
        self.motor_values[port].setText(f"{power:+d} %")
        hub = self._active_hub()
        if hub:
            future = self.hub.submit(hub.set_motor(port, power))
            future.add_done_callback(self._operation_done)

    def _stop_manual_motor(self, port: str) -> None:
        self.motor_sliders[port].setValue(0)
        self._manual_motor(port, 0)

    def _watch_sensor(self, port: str) -> None:
        hub = self._active_hub()
        if hub is None:
            self._show_error("Verbinde zuerst einen Hub oder aktiviere den Simulator.")
            return
        future = self.hub.submit(hub.watch_sensor(port))
        future.add_done_callback(self._operation_done)
        self.status_label.setText(f"Sensor {port} wird überwacht.")

    def _sensor_received(self, port_id: int, value: int) -> None:
        if 0 <= port_id < len(PORTS):
            port = PORTS[port_id]
            self.sensor_values[port] = value
            self.sensor_labels[port].setText(str(value))

    def _motor_updated(self, port: str, power: int) -> None:
        self.motor_values[port].setText(f"{power:+d} % (Simulation)")

    def _operation_done(self, future: Future[Any]) -> None:
        try:
            future.result()
        except Exception as exc:
            self.signals.error.emit(str(exc))

    def _show_error(self, message: str) -> None:
        QMessageBox.warning(
            self,
            "Technic Hub Studio",
            f"Dem Inhaber Theo tut es leid, aber es steht ein Problem an: {message} Viel Glück!",
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.runner:
            self.runner.cancel()
        if self.hub.is_connected:
            self.hub.submit(self.hub.disconnect())
        if self.mk6.is_connected:
            future = self.hub.submit(self.mk6.disconnect())
            try:
                future.result(timeout=2.0)
            except Exception as exc:
                self._show_error(f"MK6.0 konnte beim Beenden nicht sicher gestoppt werden: {exc}")
        if self.isVisible():
            snapshot = self.grab()
            area = self.frameGeometry().adjusted(-150, -150, 150, 150)
            self.hide()
            BlackHoleDialog(snapshot, area).exec()
        event.accept()


class BlackHoleDialog(QDialog):
    duration_ms = 15000

    def __init__(self, snapshot: QPixmap, area: Any) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setGeometry(area)
        self.snapshot = snapshot
        self.elapsed = 0

        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(16)
        self.animation_timer.timeout.connect(self._animate)
        self.animation_timer.start()

    def _animate(self) -> None:
        self.elapsed += self.animation_timer.interval()
        if self.elapsed >= self.duration_ms:
            self.animation_timer.stop()
            self.accept()
            return
        self.update()

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        progress = min(1.0, self.elapsed / self.duration_ms)
        center = QPointF(self.width() / 2, self.height() / 2)

        # Das Loch wächst zuerst, danach schrumpft es mit dem verschwindenden Fenster.
        hole = 70 * math.sin(math.pi * min(1.0, progress * 1.15)) + 8
        glow_radius = hole * 2.4
        glow = QRadialGradient(center, glow_radius)
        glow.setColorAt(0.0, QColor(0, 0, 0, 255))
        glow.setColorAt(0.42, QColor(0, 0, 0, 255))
        glow.setColorAt(0.5, QColor(150, 80, 255, 230))
        glow.setColorAt(0.75, QColor(46, 139, 255, 90))
        glow.setColorAt(1.0, QColor(46, 139, 255, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, glow_radius, glow_radius)

        scale = (1.0 - progress) ** 2
        if scale > 0.003:
            painter.save()
            painter.translate(center)
            painter.rotate(progress * progress * 720)
            painter.scale(scale, scale)
            painter.setOpacity(1.0 - progress**3)
            painter.drawPixmap(
                int(-self.snapshot.deviceIndependentSize().width() / 2),
                int(-self.snapshot.deviceIndependentSize().height() / 2),
                self.snapshot,
            )
            painter.restore()

        painter.setBrush(QColor(0, 0, 0))
        painter.drawEllipse(center, hole, hole)
        painter.end()


class GearIntroDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(660, 460)
        self.angle = 0.0

        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(33)
        self.animation_timer.timeout.connect(self._animate)
        self.animation_timer.start()

        QTimer.singleShot(5000, self._finish)
        SeasonOverlay(self)

    def _animate(self) -> None:
        self.angle = (self.angle + 3.0) % 360.0
        self.update()

    def _finish(self) -> None:
        self.animation_timer.stop()
        self.accept()

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f4f7fb"))

        dark_blue = QColor("#123b70")
        green = QColor("#2e8b57")
        spacing = 60
        top = 190
        t_gears = ((0, 0), (1, 0), (2, 0), (1, 1), (1, 2))
        h_gears = ((0, 0), (0, 1), (0, 2), (1, 1), (2, 0), (2, 1), (2, 2))
        letters = ((120, t_gears, dark_blue), (400, h_gears, green))
        for left, grid, color in letters:
            for col, row in grid:
                painter.save()
                painter.translate(left + col * spacing, top + row * spacing)
                painter.scale(0.6, 0.6)
                painter.rotate((1 if (col + row) % 2 == 0 else -1) * self.angle)
                painter.setBrush(color)
                painter.setPen(color)
                painter.drawPolygon(self._gear_polygon())
                painter.setBrush(QColor("#ffffff"))
                painter.setPen(QColor("#ffffff"))
                painter.drawEllipse(QPointF(0.0, 0.0), 18, 18)
                painter.restore()

        painter.end()

    @staticmethod
    def _gear_polygon() -> QPolygonF:
        points = []
        for tooth in range(24):
            angle = math.radians(tooth * 15.0)
            radius = 62.0 if tooth % 2 == 0 else 48.0
            points.append(
                QPointF(
                    math.cos(angle) * radius,
                    math.sin(angle) * radius,
                )
            )
        return QPolygonF(points)


class TheoAssemblyDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(660, 460)
        self.elapsed = 0

        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(33)
        self.animation_timer.timeout.connect(self._animate)
        self.animation_timer.start()
        QTimer.singleShot(4500, self._finish)
        SeasonOverlay(self)

    def _animate(self) -> None:
        self.elapsed += self.animation_timer.interval()
        self.update()

    def _finish(self) -> None:
        self.animation_timer.stop()
        self.accept()

    def paintEvent(self, _event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#f4f7fb"))

        heading_font = QFont("Arial", 22, QFont.Weight.Bold)
        painter.setFont(heading_font)
        painter.setPen(QColor("#123b70"))
        painter.drawText(
            0,
            75,
            self.width(),
            40,
            Qt.AlignmentFlag.AlignCenter,
            "wird zusammengebaut",
        )

        words = ("MADE", "BY", "THEO")
        letters = [letter for word in words for letter in word]
        tile_width = 52
        tile_height = 70
        gap = 6
        word_gap = 20
        total_width = (
            len(letters) * tile_width
            + (len(letters) - 1) * gap
            + (len(words) - 1) * word_gap
        )
        left = (self.width() - total_width) / 2
        target_y = 230
        targets = []
        cursor = left
        for word_index, word in enumerate(words):
            for _ in word:
                targets.append(cursor + tile_width / 2)
                cursor += tile_width + gap
            cursor += word_gap - gap if word_index < len(words) - 1 else 0
        progress = max(0.0, min(1.0, self.elapsed / 850))
        eased = 1 - (1 - progress) ** 3

        painter.setFont(QFont("Arial", 36, QFont.Weight.Bold))
        for index, letter in enumerate(letters):
            target_x = targets[index]
            origin_x, origin_y = (
                (target_x, -tile_height),
                (self.width() + tile_width, target_y),
                (target_x, self.height() + tile_height),
                (-tile_width, target_y),
            )[index % 4]
            x = origin_x + (target_x - origin_x) * eased
            y = origin_y + (target_y - origin_y) * eased

            painter.save()
            painter.setOpacity(progress)
            painter.translate(x, y)
            painter.rotate((1 - eased) * (12 if index % 2 == 0 else -12))
            tile = (-tile_width / 2, -tile_height / 2, tile_width, tile_height)
            painter.setBrush(QColor("#2e8b57" if index >= len(letters) - 4 else "#123b70"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(*tile, 10, 10)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(
                int(tile[0]),
                int(tile[1]),
                tile_width,
                tile_height,
                Qt.AlignmentFlag.AlignCenter,
                letter,
            )
            painter.restore()

        painter.setOpacity(progress)
        painter.setFont(QFont("Arial", 14))
        painter.setPen(QColor("#123b70"))
        painter.drawText(
            0,
            290,
            self.width(),
            30,
            Qt.AlignmentFlag.AlignCenter,
            "+ Henri",
        )
        painter.end()


def run() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName("Technic Hub Studio")
    app.setOrganizationName("Schaefer Energietechnik")

    splash_pixmap = QPixmap(560, 300)
    splash_pixmap.fill(QColor("#f4f7fb"))
    painter = QPainter(splash_pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor("#175cd3"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(25, 25, 510, 250, 18, 18)
    painter.setPen(QColor("#ffffff"))
    title_font = QFont()
    title_font.setPointSize(24)
    title_font.setBold(True)
    painter.setFont(title_font)
    painter.drawText(splash_pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "Technic Hub Studio")
    painter.end()

    splash = QSplashScreen(splash_pixmap)
    splash.show()
    splash.showMessage(
        "Technic Hub Studio wird gestartet...",
        Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
        QColor("#ffffff"),
    )
    app.processEvents()

    window = MainWindow()
    splash_timer = QTimer()
    splash_timer.setInterval(180)
    animation_state = {"step": 0}

    def update_splash_message() -> None:
        animation_state["step"] = (animation_state["step"] + 1) % 4
        dots = "." * animation_state["step"]
        splash.showMessage(
            f"Technic Hub Studio wird gestartet{dots}",
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
            QColor("#ffffff"),
        )

    splash_timer.timeout.connect(update_splash_message)
    splash_timer.start()

    def finish_splash() -> None:
        splash_timer.stop()
        splash.close()
        theo_intro = TheoAssemblyDialog()
        theo_intro.exec()
        intro = GearIntroDialog()
        intro.exec()
        window.show()

    QTimer.singleShot(1800, finish_splash)
    raise SystemExit(app.exec())


if __name__ == "__main__":
    run()


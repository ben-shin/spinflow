"""Optional Qt editor for the shared, validated SpinForge project model.

Import this module only when opening SpinForge; the simulation API stays headless.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import threading

from PySide6 import QtCore, QtGui, QtWidgets
import pyqtgraph as pg

from ..errors import NMRNextError
from . import engine, library, project as projects


def _validate(value):
    if isinstance(value, dict) and 'indirect' in value:
        from .states import validate_states_project
        return validate_states_project(value)
    return projects.validate_project(value)


def _json(value):
    return json.dumps(value, indent=2, allow_nan=False, ensure_ascii=False)


def _number(value, minimum=-1e6, maximum=1e6, decimals=6):
    field = QtWidgets.QDoubleSpinBox()
    field.setRange(minimum, maximum)
    field.setDecimals(decimals)
    field.setValue(value)
    field.setKeyboardTracking(False)
    return field


class EventDialog(QtWidgets.QDialog):
    """Typed editor for ideal simultaneous pulses and free-evolution delays."""

    def __init__(self, event, spins, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit " + event['kind'])
        self.resize(520, 300)
        self._event = deepcopy(event)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.event_id = QtWidgets.QLineEdit(event['id'])
        form.addRow("Event ID", self.event_id)
        layout.addLayout(form)
        self.rotation_fields = []
        if event['kind'] == 'pulse':
            hint = QtWidgets.QLabel("Ideal pulses act simultaneously. Phase: 0° = +x; 90° = +y.\nAngles and phases are signed degrees.")
            hint.setWordWrap(True)
            layout.addWidget(hint)
            grid = QtWidgets.QGridLayout()
            for column, text in enumerate(("Apply to spin", "Angle (°)", "Phase (°)")):
                grid.addWidget(QtWidgets.QLabel(text), 0, column)
            by_spin = {r['spin']: r for r in event['rotations']}
            for row, spin in enumerate(spins, 1):
                rotation = by_spin.get(spin['id'])
                enabled = QtWidgets.QCheckBox(spin['id'] + ' · ' + spin['isotope'])
                enabled.setChecked(rotation is not None)
                angle = QtWidgets.QLineEdit(str(rotation['angle_deg'] if rotation else 90))
                phase = QtWidgets.QLineEdit(str(rotation['phase_deg'] if rotation else 0))
                for column, control in enumerate((enabled, angle, phase)):
                    grid.addWidget(control, row, column)
                self.rotation_fields.append((spin['id'], enabled, angle, phase))
            layout.addLayout(grid)
        elif event['kind'] == 'delay':
            self.duration = QtWidgets.QLineEdit(str(event['duration_s']))
            form.addRow("Free evolution (s)", self.duration)
        else:
            self.advanced = QtWidgets.QPlainTextEdit(_json(event))
            layout.addWidget(QtWidgets.QLabel("Advanced event (validated against the same project schema)"))
            layout.addWidget(self.advanced)
        self.error = QtWidgets.QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def value(self):
        if self._event['kind'] == 'pulse':
            return {'id': self.event_id.text().strip(), 'kind': 'pulse',
                    'rotations': [{'spin': spin, 'angle_deg': float(angle.text()), 'phase_deg': float(phase.text())}
                                  for spin, enabled, angle, phase in self.rotation_fields if enabled.isChecked()]}
        if self._event['kind'] == 'delay':
            return {'id': self.event_id.text().strip(), 'kind': 'delay', 'duration_s': float(self.duration.text())}
        return json.loads(self.advanced.toPlainText())


class Timeline(QtWidgets.QGraphicsView):
    eventSelected = QtCore.Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QtWidgets.QGraphicsScene(self))
        self.setMinimumHeight(160)
        self.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.setBackgroundBrush(QtGui.QColor('#15181c'))
        self.setToolTip("Click an event to inspect it. Ctrl+wheel zooms; horizontal scrollbar pans. Event widths are schematic.")
        self._project = None

    def set_project(self, project, selected=-1):
        self._project = project
        self.scene().clear()
        spins = project['spins']
        width = max(640, 125 + len(project['events']) * 116)
        height = 52 + len(spins) * 48
        labels = QtGui.QBrush(QtGui.QColor('#f1f3f5'))
        for row, spin in enumerate(spins):
            y = 48 + row * 48
            label = self.scene().addText(f"{spin['id']} ({spin['isotope']})")
            label.setDefaultTextColor(labels.color())
            label.setPos(0, y - 11)
            self.scene().addLine(112, y, width, y, QtGui.QPen(QtGui.QColor('#76818d')))
        elapsed = 0.
        for column, event in enumerate(project['events']):
            x = 122 + column * 116
            color = '#f3d892' if column == selected else '#b8c6d7'
            hit = self.scene().addRect(x-4, 0, 108, height, QtGui.QPen(QtCore.Qt.PenStyle.NoPen), QtGui.QBrush(QtGui.QColor(255, 255, 255, 12 if column == selected else 0)))
            hit.setData(0, column)
            title = self.scene().addText(f"{column + 1} · {event['id']}")
            full_title = title.toPlainText()
            title.setPlainText(QtGui.QFontMetrics(title.font()).elidedText(full_title,QtCore.Qt.TextElideMode.ElideRight,104))
            title.setToolTip(full_title)
            title.setDefaultTextColor(QtGui.QColor(color))
            title.setPos(x, 0)
            title.setData(0, column)
            if event['kind'] == 'pulse':
                rotations = {r['spin']: r for r in event['rotations']}
                for row, spin in enumerate(spins):
                    if spin['id'] not in rotations:
                        continue
                    rotation = rotations[spin['id']]
                    y = 48 + row * 48
                    item = self.scene().addRect(x+38, y-13, 9, 26, QtGui.QPen(QtGui.QColor(color)), QtGui.QBrush(QtGui.QColor(color)))
                    item.setData(0, column)
                    text = self.scene().addText(f"{rotation['angle_deg']:+g}°\nφ {rotation['phase_deg']:+g}°")
                    text.setDefaultTextColor(QtGui.QColor(color))
                    text.setPos(x+48, y-22)
                    text.setData(0, column)
            else:
                seconds = sum(segment['duration_s'] for segment in event['segments']) if event['kind'] == 'shaped' else event.get('duration_s', 0.)
                elapsed += seconds
                text = self.scene().addText(f"{seconds:g} s" if event['kind'] == 'delay' else event['kind'])
                text.setDefaultTextColor(QtGui.QColor(color))
                text.setPos(x+12, 30)
                text.setData(0, column)
            stamp = self.scene().addText(f"t = {elapsed:g} s")
            stamp.setDefaultTextColor(QtGui.QColor('#b6bec8'))
            stamp.setPos(x, height-6)
            stamp.setData(0, column)
        self.scene().setSceneRect(0, 0, width+12, height+26)
        if selected >= 0:self.ensureVisible(QtCore.QRectF(118+selected*116,0,108,height+26),20,0)

    def mousePressEvent(self, event):
        if event.position().x() < 112:
            event.accept(); return
        item = self.itemAt(event.position().toPoint())
        if item is not None and item.data(0) is not None:
            self.eventSelected.emit(int(item.data(0)))
        super().mousePressEvent(event)

    def drawForeground(self,painter,rect):
        super().drawForeground(painter,rect)
        if self._project is None:return
        painter.save(); painter.resetTransform()
        painter.fillRect(QtCore.QRect(0,0,112,self.viewport().height()),QtGui.QColor('#15181c'))
        painter.setPen(QtGui.QColor('#f1f3f5'))
        for row,spin in enumerate(self._project['spins']):
            y = self.mapFromScene(QtCore.QPointF(0,48+row*48)).y()
            text = painter.fontMetrics().elidedText(f"{spin['id']} ({spin['isotope']})",QtCore.Qt.TextElideMode.ElideRight,104)
            painter.drawText(QtCore.QRect(4,y-12,104,24),QtCore.Qt.AlignmentFlag.AlignVCenter,text)
        painter.restore()

    def wheelEvent(self, event):
        if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1/1.15
            if .4 <= self.transform().m11() * factor <= 3:
                self.scale(factor, factor)
            event.accept()
        else:
            super().wheelEvent(event)


class CouplingNetwork(QtWidgets.QGraphicsView):
    """Small deterministic graph of exactly the declared spin system."""
    spinSelected = QtCore.Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QtWidgets.QGraphicsScene(self))
        self.setBackgroundBrush(QtGui.QColor('#15181c'))
        self.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.setMinimumSize(250, 240)

    def set_project(self, project):
        scene = self.scene(); scene.clear()
        spins = project['spins']
        positions = {spin['id']: QtCore.QPointF(230+155*math.cos(2*math.pi*i/len(spins)-math.pi/2),
                                                220+155*math.sin(2*math.pi*i/len(spins)-math.pi/2))
                     for i,spin in enumerate(spins)}
        for coupling in project['couplings']:
            a, b = (positions[key] for key in coupling['spins'])
            scene.addLine(QtCore.QLineF(a,b), QtGui.QPen(QtGui.QColor('#a7b6c8'), 2))
            text = scene.addText(f"J = {coupling['j_hz']:+g} Hz\n{coupling['model']}")
            text.setDefaultTextColor(QtGui.QColor('#f3d892'))
            box = text.boundingRect(); center = (a+b)/2
            text.setPos(center.x()-box.width()/2, center.y()-box.height()/2)
            text.setToolTip(' ↔ '.join(coupling['spins']) + f": {coupling['j_hz']:+g} Hz ({coupling['model']})")
        for index,spin in enumerate(spins):
            point = positions[spin['id']]
            node = scene.addEllipse(point.x()-48,point.y()-35,96,70,QtGui.QPen(QtGui.QColor('#ced8e3'),2),QtGui.QBrush(QtGui.QColor('#273546')))
            node.setData(0,index)
            text = scene.addText(f"{spin['id']} · {spin['isotope']}\n{spin['offset_hz']:+g} Hz")
            text.setDefaultTextColor(QtGui.QColor('#f2f4f7'))
            text.setTextWidth(115)
            text.setPos(point.x()-47,point.y()-25)
            text.setData(0,index)
            text.setToolTip(f"{spin['id']} ({spin['isotope']}), signed offset {spin['offset_hz']:+g} Hz")
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-20,-20,20,20))
        self.fitInView(scene.sceneRect(),QtCore.Qt.AspectRatioMode.KeepAspectRatio)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fitInView(self.sceneRect(),QtCore.Qt.AspectRatioMode.KeepAspectRatio)

    def mousePressEvent(self,event):
        item = self.itemAt(event.position().toPoint())
        if item is not None and item.data(0) is not None:self.spinSelected.emit(int(item.data(0)))
        super().mousePressEvent(event)


class _Worker(QtCore.QObject):
    completed = QtCore.Signal(object)
    failed = QtCore.Signal(object)
    progressed = QtCore.Signal(object)
    finished = QtCore.Signal()

    def __init__(self, project, revision, stop, *, result=None, inspection=None):
        super().__init__()
        self.project, self.revision, self.stop = project, revision, stop
        self.result, self.inspection = result, inspection

    @QtCore.Slot()
    def run(self):
        try:
            if self.inspection is not None:
                from .states import inspect_states
                row, increment, quadrature, scan = self.inspection
                indices = [('BEFORE',row),('AFTER',row+1)] if row>=0 else [('INITIAL',0)]
                reports = [(label,inspect_states(self.result,increment,quadrature,scan,index,cancel=self.stop.is_set)) for label,index in indices]
                result = {'inspection_key': self.inspection, 'reports': reports}
            elif 'indirect' in self.project:
                from .states import simulate_states
                result = simulate_states(self.project, progress=self.progressed.emit, cancel=self.stop.is_set)
            else:
                result = engine.simulate(self.project, progress=self.progressed.emit, cancel=self.stop.is_set)
            if not self.stop.is_set():
                self.completed.emit((self.revision, result))
        except Exception as exc:
            self.failed.emit((self.revision, exc))
        finally:
            self.finished.emit()


class SpinForgeWindow(QtWidgets.QMainWindow):
    """A revision-bound editor: results always belong to the exact displayed project."""

    def __init__(self, workbench=None, project=None):
        super().__init__(workbench)
        self.setWindowFlag(QtCore.Qt.WindowType.Window, True)
        self.workbench = workbench
        self.resize(1380, 900)
        self.setMinimumSize(1000, 720)
        self.project = _validate(project if project is not None else library.example_project('inept-hn'))
        self._saved_json = _json(self.project)
        self._history = [deepcopy(self.project)]
        self._history_index = 0
        self._revision = 0
        self._result_revision = None
        self.result = None
        self._thread = None
        self._worker = None
        self._stop = None
        self._loading = False
        self._draft_dirty = False
        self._draft_source = None
        self._fid_dataset = self._spectrum_dataset = None
        self._close_pending = False
        self._job_kind = None
        self._pending_inspection = False
        self._inspection_cache = None
        self._revealed_selection = None
        self._path = None
        self._comparison_dialog = None
        self._explore_dialog = None
        self._build_ui()
        self._populate()

    @property
    def running(self):
        return self._thread is not None

    @property
    def dirty(self):
        return self._draft_dirty or _json(self.project) != self._saved_json

    def _button(self, text, callback, layout):
        button = QtWidgets.QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _build_ui(self):
        self.setStyleSheet("QMainWindow, QWidget { background:#20252b; color:#f0f2f5; } QLineEdit,QPlainTextEdit,QTableWidget,QDoubleSpinBox,QSpinBox,QComboBox { background:#12161b; color:#f0f2f5; selection-background-color:#465d79; } QPushButton { padding:6px 10px; border:1px solid #76818d; border-radius:3px; } QPushButton:disabled { color:#929aa5; border-color:#48515c; } QPushButton:hover { background:#354354; } QHeaderView::section { background:#35404d; padding:5px; } QTabBar::tab { padding:7px; } QTabBar::tab:selected { background:#46566b; } QLabel#notice { color:#e8cf91; }")
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        outer = QtWidgets.QVBoxLayout(central)
        toolbar = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("SpinForge · pulse sequence laboratory")
        self.heading = title
        title.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        font = title.font(); font.setPointSize(16); font.setBold(True); title.setFont(font)
        toolbar.addWidget(title); toolbar.addStretch()
        self._button("Open…", self._open_dialog, toolbar)
        self._button("Save as…", self._save_dialog, toolbar)
        self.undo_button = self._button("Undo", self.undo, toolbar)
        self.redo_button = self._button("Redo", self.redo, toolbar)
        outer.addLayout(toolbar)
        example_row = QtWidgets.QHBoxLayout()
        self.examples = QtWidgets.QComboBox()
        for label, key in [("H–N refocused INEPT", 'inept-hn'), ("Single spin", 'single-spin'), ("Spin echo", 'spin-echo'), ("AX doublet", 'ax'), ("AB strong coupling", 'ab')]:
            self.examples.addItem(label, key)
        self.examples.addItem("H–N HSQC · States 2D", 'states-hn')
        present = {self.examples.itemData(i) for i in range(self.examples.count())}
        for key in library.EXAMPLE_NAMES:
            if key not in present:self.examples.addItem(key.replace('-',' '),key)
        example_row.addWidget(QtWidgets.QLabel("Example")); example_row.addWidget(self.examples)
        self._button("Load example", self._load_example, example_row)
        self.model_note = QtWidgets.QLabel("Closed spin-½ model · offsets and J in Hz · times in seconds · signed phase in degrees")
        self.model_note.setWordWrap(True)
        example_row.addWidget(self.model_note, 1)
        outer.addLayout(example_row)
        split = QtWidgets.QSplitter()
        split.setChildrenCollapsible(False)
        outer.addWidget(split, 1)
        self.editor_tabs = QtWidgets.QTabWidget()
        split.addWidget(self.editor_tabs)
        self._build_system_tab()
        self._build_sequence_tab()
        self._build_advanced_tab()
        network_panel = QtWidgets.QWidget(); network_layout = QtWidgets.QVBoxLayout(network_panel)
        network_note = QtWidgets.QLabel("Declared couplings, not spatial distances. Click a nucleus to edit its table row. Signs are the signed Hamiltonian J values.")
        network_note.setWordWrap(True); network_layout.addWidget(network_note)
        self.network = CouplingNetwork(); self.network.spinSelected.connect(self._select_spin)
        network_layout.addWidget(self.network)
        self.editor_tabs.addTab(network_panel, 'Coupling network')
        right = QtWidgets.QWidget(); right_layout = QtWidgets.QVBoxLayout(right)
        split.addWidget(right); split.setSizes([720, 660])
        self.step_label = QtWidgets.QLabel("Select a sequence event, then simulate.")
        self.step_label.setWordWrap(True); right_layout.addWidget(self.step_label)
        step_row = QtWidgets.QHBoxLayout()
        self._button("← Previous", lambda: self.select_event(self.event_table.currentRow()-1), step_row)
        self._button("Next →", lambda: self.select_event(self.event_table.currentRow()+1), step_row)
        self.predict = QtWidgets.QCheckBox("Predict before reveal")
        self.predict.toggled.connect(self._inspect)
        step_row.addWidget(self.predict)
        self.reveal_button = self._button("Reveal", lambda: self._inspect(reveal=True), step_row)
        right_layout.addLayout(step_row)
        self.prediction = QtWidgets.QPlainTextEdit()
        self.prediction.setPlaceholderText("Your prediction: product operators, coefficient signs, and coherence orders…")
        self.prediction.setMaximumHeight(65)
        right_layout.addWidget(self.prediction)
        self.trajectory = QtWidgets.QComboBox()
        self.trajectory.setToolTip("Inspect the raw weighted density average, or one retained spatial/phase-cycle trajectory. Receiver phase acts on detection, not on these states.")
        self.trajectory.currentIndexChanged.connect(self._inspect)
        right_layout.addWidget(self.trajectory)
        self.states_inspection = QtWidgets.QWidget(); states_row = QtWidgets.QHBoxLayout(self.states_inspection)
        states_row.setContentsMargins(0,0,0,0)
        self.increment = QtWidgets.QSpinBox(); self.increment.setRange(0,255)
        self.quadrature = QtWidgets.QComboBox(); self.quadrature.addItems(['C','S'])
        self.scan = QtWidgets.QComboBox(); self.scan.addItems(['A','B'])
        for label,widget in [('t1 index',self.increment),('Quadrature',self.quadrature),('Physical scan',self.scan)]:
            states_row.addWidget(QtWidgets.QLabel(label)); states_row.addWidget(widget)
        self.increment.valueChanged.connect(self._inspection_selection_changed)
        self.quadrature.currentIndexChanged.connect(self._inspection_selection_changed)
        self.scan.currentIndexChanged.connect(self._inspection_selection_changed)
        right_layout.addWidget(self.states_inspection)
        self.inspection = QtWidgets.QPlainTextEdit()
        self.inspection.setReadOnly(True)
        self.inspection.setMinimumHeight(160)
        right_layout.addWidget(self.inspection, 2)
        plot_header = QtWidgets.QHBoxLayout()
        self.view = QtWidgets.QComboBox(); self.view.addItems(["FID · time domain", "Spectrum · existing FFT"])
        self.view.currentIndexChanged.connect(self._plot_result)
        plot_header.addWidget(self.view)
        plot_header.addWidget(QtWidgets.QLabel("Real: ivory    Imaginary: cyan"))
        right_layout.addLayout(plot_header)
        self.plot = pg.PlotWidget(background='#12161b')
        self.plot.showGrid(x=True, y=True, alpha=.15)
        self.plot.setMinimumHeight(190)
        right_layout.addWidget(self.plot, 1)
        self.data_summary = QtWidgets.QLabel(); self.data_summary.setWordWrap(True)
        right_layout.addWidget(self.data_summary)
        run_row = QtWidgets.QHBoxLayout()
        self.simulate_button = self._button("Simulate", self.simulate, run_row)
        self.cancel_button = self._button("Cancel", self.cancel, run_row)
        self.send_button = self._button("Send shown data to Workbench", self.send_to_workbench, run_row)
        right_layout.addLayout(run_row)
        self.compare_button = QtWidgets.QPushButton('Compare spectrum with acquired / stored reference…')
        self.compare_button.clicked.connect(self._open_comparison)
        right_layout.addWidget(self.compare_button)
        self.explore_button = QtWidgets.QPushButton('Explore coherence / discrete parameters…')
        self.explore_button.clicked.connect(self._open_explore)
        right_layout.addWidget(self.explore_button)
        self.status = QtWidgets.QLabel("Ready. Edit the system or select an event to begin.")
        self.status.setWordWrap(True); self.status.setObjectName('notice')
        outer.addWidget(self.status)
        undo_action = QtGui.QAction(self); undo_action.setShortcut(QtGui.QKeySequence.StandardKey.Undo)
        undo_action.triggered.connect(self.undo); self.addAction(undo_action)
        redo_action = QtGui.QAction(self); redo_action.setShortcut(QtGui.QKeySequence.StandardKey.Redo)
        redo_action.triggered.connect(self.redo); self.addAction(redo_action)

    def _table(self, headers):
        table = QtWidgets.QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        return table

    def _build_system_tab(self):
        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True)
        panel = QtWidgets.QWidget(); layout = QtWidgets.QVBoxLayout(panel); scroll.setWidget(panel)
        self.editor_tabs.addTab(scroll, "Spin system")
        self.name_field = QtWidgets.QLineEdit(); self.name_field.textEdited.connect(self._draft_changed)
        layout.addWidget(QtWidgets.QLabel("Project name")); layout.addWidget(self.name_field)
        layout.addWidget(QtWidgets.QLabel("Spins · labels are referenced by pulses, initial state and acquisition"))
        self.spin_table = self._table(["Label", "Isotope", "Shift / offset", "Units (Hz or ppm)"])
        self.spin_table.setMinimumHeight(120); self.spin_table.setMaximumHeight(180)
        self.spin_table.itemChanged.connect(self._draft_changed)
        layout.addWidget(self.spin_table)
        row = QtWidgets.QHBoxLayout()
        self._button("Add spin", lambda: self._add_row(self.spin_table, ['S'+str(self.spin_table.rowCount()+1), '1H', '0','Hz']), row)
        self._button("Remove selected", lambda: self._remove_row(self.spin_table), row)
        layout.addLayout(row)
        self.reference_group = QtWidgets.QGroupBox("Optional chemical-shift references")
        self.reference_toggle = QtWidgets.QCheckBox('Show optional ppm calibration')
        self.reference_toggle.toggled.connect(self.reference_group.setVisible)
        layout.addWidget(self.reference_toggle)
        reference_layout = QtWidgets.QVBoxLayout(self.reference_group)
        reference_note = QtWidgets.QLabel("Hz offsets need no calibration. For ppm input, provide that isotope's positive observation MHz and carrier ppm. Apply resolves ppm to signed Hz; explicit references are retained.")
        reference_note.setWordWrap(True); reference_layout.addWidget(reference_note)
        self.reference_table = self._table(['Isotope','Observation MHz (+)','Carrier ppm'])
        self.reference_table.setMaximumHeight(100)
        self.reference_table.itemChanged.connect(self._draft_changed)
        reference_layout.addWidget(self.reference_table)
        row = QtWidgets.QHBoxLayout()
        self._button('Add reference',lambda:self._add_row(self.reference_table,['1H','600','4.7']),row)
        self._button('Remove selected',lambda:self._remove_row(self.reference_table),row)
        reference_layout.addLayout(row)
        layout.addWidget(self.reference_group)
        layout.addWidget(QtWidgets.QLabel("Scalar couplings · signed J; weak = IzSz, isotropic = IxSx + IySy + IzSz"))
        self.coupling_table = self._table(["Spin 1", "Spin 2", "J (Hz)", "Model (weak/isotropic)"])
        self.coupling_table.setMinimumHeight(90); self.coupling_table.setMaximumHeight(150)
        self.coupling_table.itemChanged.connect(self._draft_changed); layout.addWidget(self.coupling_table)
        row = QtWidgets.QHBoxLayout()
        self._button("Add coupling", self._add_coupling, row)
        self._button("Remove selected", lambda: self._remove_row(self.coupling_table), row)
        layout.addLayout(row)
        self.initial_label = QtWidgets.QLabel(); self.initial_label.setWordWrap(True)
        layout.addWidget(self.initial_label)
        self.relaxation_button = self._button('Edit local T1 / T2…', self._edit_relaxation, layout)
        initial = QtWidgets.QHBoxLayout()
        self.initial_spin = QtWidgets.QComboBox(); self.initial_axis = QtWidgets.QComboBox(); self.initial_axis.addItems(['z', 'x', 'y'])
        self.initial_coefficient = _number(1)
        initial.addWidget(self.initial_spin); initial.addWidget(self.initial_axis); initial.addWidget(self.initial_coefficient)
        self._button("Set initial magnetization", self._set_initial, initial)
        layout.addLayout(initial)
        form = QtWidgets.QFormLayout()
        self.observe = QtWidgets.QComboBox()
        self.points = QtWidgets.QSpinBox(); self.points.setRange(2, projects.MAX_POINTS); self.points.setKeyboardTracking(False)
        self.dwell = QtWidgets.QLineEdit('0.001')
        self.receiver_phase = QtWidgets.QLineEdit('0')
        self.decouple = QtWidgets.QLineEdit(); self.decouple.setPlaceholderText('Spin labels, comma separated; blank = none')
        for label, control in [('Observe spin', self.observe), ('Acquisition points', self.points), ('Dwell time (s)', self.dwell), ('Receiver phase (°)', self.receiver_phase), ('Ideal decoupling', self.decouple)]:
            form.addRow(label, control)
        self.points.valueChanged.connect(self._draft_changed)
        for control in (self.dwell, self.receiver_phase):control.textEdited.connect(self._draft_changed)
        self.observe.currentIndexChanged.connect(self._draft_changed); self.decouple.textEdited.connect(self._draft_changed)
        layout.addLayout(form)
        self.indirect_group = QtWidgets.QGroupBox('States indirect acquisition · 15N')
        indirect_form = QtWidgets.QFormLayout(self.indirect_group)
        self.indirect_points = QtWidgets.QSpinBox(); self.indirect_points.setRange(2,256); self.indirect_points.setKeyboardTracking(False)
        self.indirect_dwell = QtWidgets.QLineEdit()
        self.indirect_points.valueChanged.connect(self._draft_changed)
        self.indirect_dwell.textEdited.connect(self._draft_changed)
        indirect_form.addRow('t1 increments',self.indirect_points)
        indirect_form.addRow('t1 dwell (s)',self.indirect_dwell)
        indirect_note = QtWidgets.QLabel('C/S readback and two physical selection scans are explicit. Changing ordinary sequence events may leave the ideal HSQC profile; invalid control-event edits are rejected.')
        indirect_note.setWordWrap(True); indirect_form.addRow(indirect_note)
        layout.addWidget(self.indirect_group)
        self._button("Apply system changes", self.apply_system, layout)
        hint = QtWidgets.QLabel("Apply validates the complete project. Renaming a spin also requires updating its event references in Advanced JSON. No relaxation or real hardware effects are implied.")
        hint.setWordWrap(True); layout.addWidget(hint); layout.addStretch()

    def _build_sequence_tab(self):
        panel = QtWidgets.QWidget(); layout = QtWidgets.QVBoxLayout(panel)
        self.editor_tabs.addTab(panel, "Sequence")
        layout.addWidget(QtWidgets.QLabel("Select or double-click an event. Pulse rotations in one row are simultaneous."))
        self.event_table = self._table(["ID", "Kind", "Action / duration"])
        self.event_table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.event_table.itemSelectionChanged.connect(self._selection_changed)
        self.event_table.cellDoubleClicked.connect(lambda *_: self._edit_event())
        layout.addWidget(self.event_table, 1)
        row = QtWidgets.QHBoxLayout()
        self._button("Add pulse", lambda: self._add_event('pulse'), row)
        self._button("Add delay", lambda: self._add_event('delay'), row)
        self._button("Edit…", self._edit_event, row)
        self._button("Duplicate", self.duplicate_event, row)
        layout.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        self._button("Move up", lambda: self.move_event(-1), row)
        self._button("Move down", lambda: self.move_event(1), row)
        self._button("Delete", self.delete_event, row)
        row.addStretch(); layout.addLayout(row)
        self.timeline_caption = QtWidgets.QLabel("Nucleus lanes · schematic widths, elapsed free-evolution times shown")
        self.timeline_caption.setWordWrap(True)
        layout.addWidget(self.timeline_caption)
        self.timeline = Timeline(); self.timeline.eventSelected.connect(self.select_event)
        layout.addWidget(self.timeline, 1)

    def _build_advanced_tab(self):
        panel = QtWidgets.QWidget(); layout = QtWidgets.QVBoxLayout(panel)
        self.editor_tabs.addTab(panel, "Advanced JSON")
        label = QtWidgets.QLabel("The same strict versioned project used by the API. Use this for arbitrary initial product states or advanced events. Applying JSON replaces the entire project and is undoable.")
        label.setWordWrap(True); layout.addWidget(label)
        self.json_editor = QtWidgets.QPlainTextEdit(); self.json_editor.textChanged.connect(self._draft_changed)
        layout.addWidget(self.json_editor)
        self._button("Validate and apply JSON", self.apply_json, layout)

    def _draft_changed(self, *_):
        if self._loading:return
        self._draft_source = 'json' if self.sender() is self.json_editor else 'system'
        self._draft_dirty = True
        self._invalidate()
        self.status.setText("Unapplied changes. Apply the system or JSON before simulating. Existing results were cleared.")
        self._buttons()

    def _invalidate(self):
        if self._comparison_dialog is not None:self._comparison_dialog.invalidate_simulation()
        if self._explore_dialog is not None:self._explore_dialog.invalidate_project()
        self._revision += 1
        self.result = None; self._result_revision = None
        self._fid_dataset = None; self._spectrum_dataset = None
        self._inspection_cache = None; self._pending_inspection = False
        self._revealed_selection = None
        if self._stop is not None:self._stop.set()
        self.plot.clear(); self.inspection.clear(); self.data_summary.clear()

    def _populate(self, selected=None):
        self._loading = True
        try:
            p = self.project
            from .explore_gui import dynamics_summary
            self.model_note.setText(dynamics_summary(p))
            self.heading.setText(QtGui.QFontMetrics(self.heading.font()).elidedText('SpinForge · '+p['name'],QtCore.Qt.TextElideMode.ElideRight,650))
            self.heading.setToolTip(p['name'])
            self.name_field.setText(p['name'])
            for table, rows in [(self.spin_table, [[s['id'], s['isotope'], str(s['offset_hz']), 'Hz'] for s in p['spins']]),
                                (self.coupling_table, [[*c['spins'], str(c['j_hz']), c['model']] for c in p['couplings']]),
                                (self.reference_table, [[isotope,str(ref['observation_mhz']),str(ref['carrier_ppm'])] for isotope,ref in p.get('references',{}).items()])]:
                table.setRowCount(0)
                for values in rows:self._add_row(table, values)
            for combo in (self.observe, self.initial_spin):
                combo.clear(); combo.addItems([s['id'] for s in p['spins']])
            acq = p['acquisition']; self.observe.setCurrentText(acq['spin'])
            self.points.setValue(acq['points']); self.dwell.setText(str(acq['dwell_s']))
            self.receiver_phase.setText(str(acq['receiver_phase_deg'])); self.decouple.setText(', '.join(acq['decouple']))
            self.initial_label.setText("Initial deviation operator: " + '; '.join(f"{term['coefficient']:+g} × " + (f"{2**(len(term['operators'])-1)} " if len(term['operators'])>1 else '') + ' '.join(f"{key}{axis}" for key, axis in term['operators'].items()) for term in p['initial']))
            self.json_editor.setPlainText(_json(p))
            self.reference_toggle.setChecked(bool(p.get('references')))
            self.reference_group.setVisible(self.reference_toggle.isChecked())
            is_states = 'indirect' in p
            self.timeline_caption.setText("Base sequence: t1 = 0, C/A pulse phases. Inspect a selected physical increment/scan on the right. Lane widths are schematic." if is_states else "Nucleus lanes · schematic widths, elapsed free-evolution times shown")
            self.indirect_group.setVisible(is_states)
            self.states_inspection.setVisible(is_states)
            self.trajectory.setVisible(not is_states)
            self.plot.setVisible(not is_states)
            if is_states:
                self.indirect_points.setValue(p['indirect']['points'])
                self.indirect_dwell.setText(str(p['indirect']['dwell_s']))
                self.increment.setRange(0,p['indirect']['points']-1)
            self.send_button.setText('Send complete 2D to Workbench' if is_states else 'Send shown data to Workbench')
            self.trajectory.clear()
            self.trajectory.addItem("Inspection: weighted density (before receiver phases)", None)
            for cycle in range(len(p['phase_cycle'])):
                for position, z in enumerate(p['ensemble']['positions_m']):
                    self.trajectory.addItem(f"Trajectory: cycle {cycle+1}, position {position+1} ({z:g} m)", (cycle, position))
            self.event_table.setRowCount(0)
            for e in p['events']:
                action = ('; '.join(f"{r['spin']} {r['angle_deg']:+g}° φ{r['phase_deg']:+g}°" for r in e['rotations']) if e['kind'] == 'pulse' else f"{e['duration_s']:g} s" if e['kind'] == 'delay' else e['kind'])
                self._add_row(self.event_table, [e['id'], e['kind'], action])
            self._draft_dirty = False
            self._draft_source = None
            row = min(max(0, selected if selected is not None else 0), len(p['events'])-1)
            self.event_table.selectRow(row)
            self.timeline.set_project(p, row)
            self.network.set_project(p)
        finally:self._loading = False
        self._selection_changed(); self._buttons()

    def _buttons(self):
        self.setWindowTitle("SpinForge · " + self.project['name'] + (' *' if self.dirty else ''))
        self.undo_button.setEnabled(self._history_index > 0 or self._draft_dirty)
        self.redo_button.setEnabled(self._history_index+1 < len(self._history) and not self._draft_dirty)
        self.simulate_button.setEnabled(not self.running and not self._draft_dirty)
        self.cancel_button.setEnabled(self.running)
        self.send_button.setEnabled(self.workbench is not None and self.result is not None and self._result_revision == self._revision and not self.running)
        self.compare_button.setEnabled(self.result is not None and self._result_revision == self._revision and not self.running)
        self.explore_button.setEnabled(not self.running and not self._draft_dirty)
        self.relaxation_button.setEnabled(not self.running and not self._draft_dirty)
        for index in range(self.editor_tabs.count()):
            self.editor_tabs.setTabEnabled(index, not self._draft_dirty or index == (2 if self._draft_source == 'json' else 0))

    def _error(self, exc):
        self.status.setText(f"{getattr(exc, 'code', 'INVALID_INPUT')}: {exc}")

    def set_project(self, project, *, selected=None):
        """Validate before replacing any state; successful edits are one undo step."""
        validated = _validate(project)
        self._invalidate()
        self.project = validated
        self._history = self._history[:self._history_index+1] + [deepcopy(validated)]
        self._history = self._history[-33:]
        self._history_index = len(self._history)-1
        self._populate(selected)
        self.status.setText("Project validated. Simulate to inspect this revision.")

    def _add_row(self, table, values):
        row = table.rowCount(); table.insertRow(row)
        for column, value in enumerate(values):table.setItem(row, column, QtWidgets.QTableWidgetItem(str(value)))
        table.selectRow(row)
        if table is not self.event_table:self._draft_changed()

    def _remove_row(self, table):
        if table.currentRow() >= 0:
            table.removeRow(table.currentRow()); self._draft_changed()

    def _add_coupling(self):
        ids = [s['id'] for s in self.project['spins']]
        self._add_row(self.coupling_table, [ids[0], ids[1] if len(ids)>1 else ids[0], '0', 'weak'])

    def _system_value(self):
        p = deepcopy(self.project); p['name'] = self.name_field.text().strip()
        def rows(table):return [[table.item(row, col).text().strip() if table.item(row, col) else '' for col in range(table.columnCount())] for row in range(table.rowCount())]
        p['spins'] = []
        for sid,isotope,offset,unit in rows(self.spin_table):
            if unit not in ('Hz','ppm'):raise ValueError('Spin units must be Hz or ppm')
            p['spins'].append({'id':sid,'isotope':isotope,('offset_hz' if unit=='Hz' else 'shift_ppm'):float(offset)})
        refs = {}
        for isotope,mhz,carrier in rows(self.reference_table):
            if isotope in refs:raise ValueError('Duplicate isotope reference')
            refs[isotope] = {'observation_mhz':float(mhz),'carrier_ppm':float(carrier)}
        if refs or 'references' in p:p['references'] = refs
        p['couplings'] = [{'spins': [a,b], 'j_hz': float(j), 'model': model} for a,b,j,model in rows(self.coupling_table)]
        p['acquisition'] = {'spin': self.observe.currentText(), 'points': self.points.value(), 'dwell_s': float(self.dwell.text()), 'receiver_phase_deg': float(self.receiver_phase.text()), 'decouple': [s.strip() for s in self.decouple.text().split(',') if s.strip()]}
        if 'indirect' in p:
            p['indirect']['points'] = self.indirect_points.value()
            p['indirect']['dwell_s'] = float(self.indirect_dwell.text())
        return p

    def _select_spin(self,index):
        if self._need_applied():
            self.editor_tabs.setCurrentIndex(0)
            self.spin_table.selectRow(index)
            self.spin_table.setFocus()

    def apply_system(self):
        if self._draft_source == 'json':
            self.status.setText("Apply or undo the advanced JSON edits first."); return
        try:self.set_project(self._system_value())
        except Exception as exc:self._error(exc)

    def _set_initial(self):
        try:
            p = self._system_value()
            p['initial'] = [{'coefficient': self.initial_coefficient.value(), 'operators': {self.initial_spin.currentText(): self.initial_axis.currentText()}}]
            self.set_project(p)
        except Exception as exc:self._error(exc)

    def apply_json(self):
        try:
            if self._draft_source == 'system':raise ValueError('Apply or undo the system edits first')
            text = self.json_editor.toPlainText()
            if len(text.encode('utf-8')) > 1024**2:raise ValueError('Project JSON exceeds 1 MiB')
            def unique(pairs):
                value = {}
                for key, item in pairs:
                    if key in value:raise ValueError('Duplicate JSON field: '+key)
                    value[key] = item
                return value
            self.set_project(json.loads(text, object_pairs_hook=unique))
        except Exception as exc:self._error(exc)

    def undo(self):
        if self._draft_dirty:
            self._invalidate(); self._populate(); self.status.setText("Unapplied edits discarded.")
        elif self._history_index > 0:
            self._history_index -= 1; self._restore_history()

    def redo(self):
        if not self._draft_dirty and self._history_index+1 < len(self._history):
            self._history_index += 1; self._restore_history()

    def _restore_history(self):
        self._invalidate(); self.project = deepcopy(self._history[self._history_index]); self._populate()
        self.status.setText("Project history restored; simulate to inspect this revision.")

    def _need_applied(self):
        if self._draft_dirty:
            self.status.setText("Apply or undo the pending system/JSON edits first."); return False
        return True

    def _new_id(self):
        ids = {e['id'] for e in self.project['events']}; number = 1
        while f'event{number}' in ids:number += 1
        return f'event{number}'

    def _add_event(self, kind):
        if not self._need_applied():return
        event = {'id': self._new_id(), 'kind': kind}
        if kind == 'pulse':event['rotations'] = [{'spin': self.project['spins'][0]['id'], 'angle_deg': 90., 'phase_deg': 0.}]
        else:event['duration_s'] = .002
        self._event_dialog(event, None)

    def _edit_event(self):
        row = self.event_table.currentRow()
        if row >= 0 and self._need_applied():self._event_dialog(self.project['events'][row], row)

    def _event_dialog(self, event, row):
        dialog = EventDialog(event, self.project['spins'], self)
        while dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            try:
                value = dialog.value(); p = deepcopy(self.project)
                selected = len(p['events']) if row is None else row
                if row is None:p['events'].append(value)
                else:p['events'][row] = value
                self.set_project(p, selected=selected)
                break
            except Exception as exc:dialog.error.setText(str(exc))
        dialog.deleteLater()

    def duplicate_event(self):
        row = self.event_table.currentRow()
        if row < 0 or not self._need_applied():return
        p = deepcopy(self.project); value = deepcopy(p['events'][row]); value['id'] = self._new_id()
        p['events'].insert(row+1, value)
        try:self.set_project(p, selected=row+1)
        except Exception as exc:self._error(exc)

    def delete_event(self):
        row = self.event_table.currentRow()
        if row < 0 or not self._need_applied():return
        p = deepcopy(self.project); del p['events'][row]
        try:self.set_project(p, selected=row)
        except Exception as exc:self._error(exc)

    def move_event(self, direction):
        row = self.event_table.currentRow(); dest = row+direction
        if row < 0 or not 0 <= dest < len(self.project['events']) or not self._need_applied():return
        p = deepcopy(self.project); p['events'][row],p['events'][dest] = p['events'][dest],p['events'][row]
        try:self.set_project(p, selected=dest)
        except Exception as exc:self._error(exc)

    def select_event(self, row):
        if self.project['events']:
            self.event_table.selectRow(min(max(row, 0), len(self.project['events'])-1))

    def _selection_changed(self):
        if self._loading:return
        row = self.event_table.currentRow()
        self.timeline.set_project(self.project, row)
        self.prediction.clear()
        self._revealed_selection = None
        self._inspect()

    def _inspection_selection_changed(self,*_):
        if self._loading:return
        self.prediction.clear(); self._revealed_selection = None
        self._inspect()

    def _inspection_key(self):
        return (self.event_table.currentRow(),self.increment.value(),self.quadrature.currentText(),self.scan.currentIndex())

    def _inspect(self, *_args, reveal=False):
        if self._loading:return
        row = self.event_table.currentRow()
        self.step_label.setText(f"Event {row+1}: {self.project['events'][row]['id']} · before → after" if row >= 0 else "Initial state")
        self.reveal_button.setEnabled(self.result is not None and self.predict.isChecked())
        if self.result is None:
            self.inspection.setPlainText("Simulate the validated project to inspect actual density-matrix evolution.")
        elif self.predict.isChecked() and not reveal and not ('indirect' in self.project and self._revealed_selection == self._inspection_key()):
            self.inspection.setPlainText("Write a prediction above, then Reveal. The simulation result is unchanged.")
        else:
            try:
                indices = [("BEFORE", row), ("AFTER", row+1)] if row >= 0 else [("INITIAL", 0)]
                if 'indirect' in self.project:
                    self._inspect_states(reveal=reveal)
                    return
                trajectory = self.trajectory.currentData()
                kwargs = {} if trajectory is None else {'cycle': trajectory[0], 'position': trajectory[1]}
                reports = [(label,engine.inspect(self.result,index,**kwargs)) for label,index in indices]
                self.inspection.setPlainText(self._format_reports(reports))
            except Exception as exc:self._error(exc)

    def _inspect_states(self,*,reveal=False):
        key = self._inspection_key()
        if reveal:self._revealed_selection = key
        if self.predict.isChecked() and self._revealed_selection != key:
            self.inspection.setPlainText('Write a prediction above, then Reveal for this physical scan.')
            return
        if self._inspection_cache is not None and self._inspection_cache[0] == key:
            self._render_states_inspection(self._inspection_cache[1]); return
        self.inspection.setPlainText(f"Inspecting t1 index {key[1]}, {key[2]} readback, scan {'AB'[key[3]]}; rerunning the selected physical trajectory…")
        if self.running:
            self._pending_inspection = True
            if self._job_kind == 'inspection':self._stop.set()
            return
        self._pending_inspection = False
        self._stop = threading.Event()
        self._launch(_Worker(deepcopy(self.project),self._revision,self._stop,result=self.result,inspection=key),'inspection')

    def _render_states_inspection(self,reports):
        key = self._inspection_key()
        self.inspection.setPlainText(f"Physical trajectory: t1 index {key[1]}, {key[2]} readback, scan {'AB'[key[3]]}.\n" +
                                     self._format_reports(reports))

    @classmethod
    def _format_reports(cls,reports):
        text = '\n\n'.join(label+'\n'+cls._format_state(state) for label,state in reports)
        return text+'\n\nBasis: k-spin products include 2^(k−1). Display |c| ≥ 1e−9; full simulation is unchanged.\nScope: '+reports[-1][1]['state_scope']

    @staticmethod
    def _format_state(state):
        lines = [f"{state['event_id']} · t = {state['time_s']:.9g} s"]
        terms = [term for term in state['product_operators'] if abs(complex(term['coefficient_real'], term['coefficient_imag'])) >= 1e-9]
        for term in terms:
            real, imag = term['coefficient_real'], term['coefficient_imag']
            coefficient = f"{real:+.7g}" if abs(imag) < 1e-9 else f"({real:+.7g}{imag:+.7g}i)"
            lines.append(f"  {coefficient}  {term['label']}")
        if not terms:lines.append("  All coefficients below display threshold")
        lines.append("Coherence orders → density-block norm fraction:")
        for coherence in state['coherences']:
            if coherence['fraction'] < 1e-9:continue
            orders = ', '.join(f"{isotope}: {order:+d}" for isotope,order in coherence['orders'].items())
            lines.append(f"  {orders}    {coherence['fraction']:.7g}")
        lines.append(f"||ρ||² = {state['norm_squared']:.7g}; Hermiticity residual = {state['hermiticity_error']:.3g}")
        return '\n'.join(lines)

    def simulate(self):
        if self.running or not self._need_applied():return
        self._invalidate()
        self._stop = threading.Event()
        self._launch(_Worker(deepcopy(self.project),self._revision,self._stop),'simulate')

    def _launch(self,worker,kind):
        thread = QtCore.QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.completed.connect(self._completed)
        worker.failed.connect(self._failed)
        worker.progressed.connect(self._progress)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._finished)
        self._thread, self._worker = thread, worker
        self._job_kind = kind
        self._buttons(); self.status.setText("Inspecting selected physical trajectory…" if kind=='inspection' else "Simulating validated project…")
        thread.start()

    def cancel(self):
        if self._stop is not None:
            self._pending_inspection = False
            self._stop.set(); self.status.setText("Cancellation requested; waiting for a bounded simulation checkpoint…")

    @QtCore.Slot(object)
    def _progress(self, value):
        if self._stop is not None and not self._stop.is_set():
            self.status.setText(f"{value['stage']}: {value['completed']} / {value['total']}")

    @QtCore.Slot(object)
    def _completed(self, payload):
        revision, result = payload
        if revision != self._revision or self._draft_dirty or self._stop is None or self._stop.is_set():
            return
        if self._job_kind == 'inspection':
            if result['inspection_key'] == self._inspection_key():
                self._inspection_cache = (result['inspection_key'],result['reports'])
                self._inspect()
                self.status.setText('Selected physical trajectory inspected. The complete 2D result is unchanged.')
            return
        self.result = result; self._result_revision = revision
        try:
            self._shown_dataset()
            self._inspect(); self._plot_result()
            self.status.setText("Simulation complete. Inspect event signs or send the actual FID/spectrum to Workbench.")
        except Exception as exc:
            self.result = None; self._result_revision = None; self._error(exc)

    @QtCore.Slot(object)
    def _failed(self, payload):
        revision, exc = payload
        if revision == self._revision:self._error(exc)

    @QtCore.Slot()
    def _finished(self):
        thread = self._thread
        thread.wait(); thread.deleteLater()
        cancelled = self._stop.is_set()
        self._thread = self._worker = self._stop = None
        self._buttons()
        if cancelled:self.status.setText("Simulation cancelled; no partial or stale result was installed.")
        if self._close_pending:
            self._close_pending = False; self.close()
        elif self._pending_inspection and self.result is not None:
            self._pending_inspection = False
            self._inspect()
        self._job_kind = None if not self.running else self._job_kind

    def _plot_result(self, *_):
        self.plot.clear()
        if self.result is None:return
        try:
            dataset = self._shown_dataset()
            if 'indirect' in self.project:
                axes = ' × '.join(str(axis.size) for axis in dataset.axes)
                domain = 'time-domain FID' if self.view.currentIndex()==0 else 'frequency-domain spectrum (FFT on H and N)'
                scope = self.result.provenance['scope']
                self.data_summary.setText(f"Complete 2D {domain}: 4 independent channels, {axes} points.\n{scope}.\nSend to Workbench to view the existing signed contours; all four components are preserved.\nInspection above is one selected physical t1/C-or-S/A-or-B scan, not an averaged pathway.")
                return
            self.data_summary.setText('Complex 1D density-matrix signal · real and imaginary samples are preserved')
            axis = dataset.axes[0]
            x = dataset.coordinates(axis.id)
            self.plot.plot(x, dataset.data[0], pen=pg.mkPen('#f4f0df', width=1.5))
            self.plot.plot(x, dataset.data[1], pen=pg.mkPen('#8ad7df', width=1.2))
            self.plot.setLabel('bottom', 'Time' if axis.domain == 'time' else 'Frequency offset', units=axis.unit)
            self.plot.setLabel('left', 'Signed signal (arbitrary units)')
            self.plot.enableAutoRange()
        except Exception as exc:self._error(exc)

    def _shown_dataset(self):
        # Adapter names are shared with the headless client; no GUI Fourier transform.
        from .adapter import result_to_dataset, spectrum_dataset
        if 'indirect' in self.project:
            from .states import states_dataset,states_spectrum
            result_to_dataset,spectrum_dataset = states_dataset,states_spectrum
        if self._fid_dataset is None:self._fid_dataset = result_to_dataset(self.result)
        if self.view.currentIndex() == 0:return self._fid_dataset
        if self._spectrum_dataset is None:self._spectrum_dataset = spectrum_dataset(self.result)
        return self._spectrum_dataset

    def send_to_workbench(self):
        if self.result is None or self._result_revision != self._revision or self._draft_dirty or self.running:return
        if self.workbench is None:return
        if self.workbench._busy:
            self.status.setText("Workbench has a running job. Wait for it before sending a dataset."); return
        try:
            self.workbench.load_dataset_now(self._shown_dataset(), 'SpinForge · '+self.project['name'])
            self.workbench.show(); self.workbench.raise_()
            self.status.setText("Sent actual simulated data to Workbench; normal processing and export are available there.")
        except Exception as exc:self._error(exc)

    def _open_explore(self):
        if self.running or not self._need_applied():return
        try:
            if self._explore_dialog is not None:
                if self._explore_dialog.running:
                    self._explore_dialog.cancel()
                    self.status.setText('Wait for the previous exploration to finish cancelling.');return
                self._explore_dialog.close();self._explore_dialog.deleteLater();self._explore_dialog=None
            from .explore_gui import ExploreDialog
            self._explore_dialog=ExploreDialog(self.project,self)
            self._explore_dialog.show()
        except Exception as exc:self._error(exc)

    def _edit_relaxation(self):
        if self.running or not self._need_applied():return
        try:
            from .explore_gui import RelaxationDialog
            dialog=RelaxationDialog(self.project,self)
            if dialog.exec()==QtWidgets.QDialog.DialogCode.Accepted:self.set_project(dialog.validated)
            dialog.deleteLater()
        except Exception as exc:self._error(exc)

    def _open_comparison(self):
        if self.result is None or self._result_revision != self._revision or self.running:return
        try:
            if self._comparison_dialog is not None:
                if self._comparison_dialog.running:
                    self._comparison_dialog.cancel()
                    self.status.setText('Wait for the previous bounded comparison to finish before reopening.');return
                self._comparison_dialog.close();self._comparison_dialog.deleteLater()
            from .adapter import spectrum_dataset
            from .compare_gui import ComparisonDialog
            if self._spectrum_dataset is None:self._spectrum_dataset=spectrum_dataset(self.result)
            self._comparison_dialog=ComparisonDialog(self._spectrum_dataset,self.workbench,self)
            self._comparison_dialog.show()
        except Exception as exc:self._error(exc)

    def _load_example(self):
        if not self._need_applied():return
        try:
            if self.examples.currentData() == 'states-hn':
                from .states import example_states_project
                self.set_project(example_states_project())
            else:self.set_project(library.example_project(self.examples.currentData()))
        except Exception as exc:self._error(exc)

    def open_project(self, path):
        value = projects.read_project_json(path)
        self.set_project(value)
        self._path = Path(path); self._saved_json = _json(self.project); self._buttons()

    def save_project(self, path):
        if self._draft_dirty:raise ValueError('Apply pending edits before saving')
        if 'indirect' in self.project:
            from .states import save_states_project
            save_states_project(self.project,path)
        else:projects.save_project(self.project, path)
        self._path = Path(path); self._saved_json = _json(self.project); self._buttons()
        self.status.setText("Saved validated SpinForge project.")

    def _open_dialog(self):
        if not self._need_applied():return
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Open SpinForge project", '', 'SpinForge project (*.json)')
        if path:
            try:self.open_project(path)
            except Exception as exc:self._error(exc)

    def _save_dialog(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save SpinForge project as a new file (existing files are protected)", str(self._path or 'spinforge.json'), 'SpinForge project (*.json)', options=QtWidgets.QFileDialog.Option.DontConfirmOverwrite)
        if path:
            try:self.save_project(path)
            except Exception as exc:self._error(exc)

    def closeEvent(self, event):
        if self._explore_dialog is not None:
            if not self._explore_dialog.close():
                self.status.setText('Wait for the bounded exploration to finish closing.');event.ignore();return
        if self._comparison_dialog is not None:
            if not self._comparison_dialog.close():
                self.status.setText('Wait for the bounded comparison to finish closing.');event.ignore();return
        if self.running:
            self._close_pending = True; self.cancel(); event.ignore(); return
        if self.dirty:
            answer = QtWidgets.QMessageBox.question(self, "Unsaved SpinForge project", "Close with unsaved changes? Save the project first if you want to keep them.", QtWidgets.QMessageBox.StandardButton.Discard | QtWidgets.QMessageBox.StandardButton.Cancel, QtWidgets.QMessageBox.StandardButton.Cancel)
            if answer != QtWidgets.QMessageBox.StandardButton.Discard:event.ignore(); return
            self._invalidate()
            self.project = _validate(json.loads(self._saved_json))
            self._history = [deepcopy(self.project)]; self._history_index = 0
            self._populate()
        super().closeEvent(event)

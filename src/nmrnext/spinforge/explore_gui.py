"""Optional Qt controls for bounded, existing SpinForge teaching analyses."""
from copy import deepcopy
import json
import math
import threading

import numpy as np
from PySide6 import QtCore, QtWidgets
import pyqtgraph as pg

from .project import validate_project
from .pathways import analyze_pathways
from .optimize import optimize


def dynamics_summary(project):
    """Expose declared physical scope without inferring rates or populations."""
    dynamics = project.get('dynamics')
    if dynamics is None:
        return 'Closed spin-½ model · offsets/J in Hz · times in s · phases in degrees'
    rates = '; '.join(f"{entry['spin']}: T1={entry['t1_s']:g} s, T2={entry['t2_s']:g} s" for entry in dynamics['relaxation']) or 'No local relaxation entries'
    text = 'Local unital Lindblad · traceless deviations relax toward zero · ' + rates
    exchange = dynamics.get('exchange')
    if exchange:
        text += (f" · Exchange A→B {exchange['k_ab_per_s']:g} s⁻¹, B→A {exchange['k_ba_per_s']:g} s⁻¹"
                 f" · Initial populations A/B={exchange['initial_populations']}"
                 ' · Site B offsets (Hz): ' + ', '.join(f'{key}={value:g}' for key,value in exchange['offsets_b_hz'].items()))
    return text


class RelaxationDialog(QtWidgets.QDialog):
    """Edit selected local T1/T2 fields; retain explicit exchange unchanged."""
    def __init__(self, project, parent=None):
        super().__init__(parent)
        if 'indirect' in project or len(project['spins']) > 2:
            raise ValueError('Local relaxation editing supports one or two spins in a 1D project')
        self.project = deepcopy(project)
        self.validated = None
        self.setWindowTitle('Local relaxation · explicit seconds')
        layout = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel('High-temperature unital model: deviations relax toward zero, not a fitted thermal population. Select spins explicitly. T2 must be ≤ 2 T1. Existing exchange remains unchanged; use Advanced JSON to edit its rates/populations.')
        note.setWordWrap(True); layout.addWidget(note)
        self.table = QtWidgets.QTableWidget(len(project['spins']), 4)
        self.table.setHorizontalHeaderLabels(['Use', 'Spin / isotope', 'T1 (s)', 'T2 (s)'])
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        entries = {x['spin']:x for x in project.get('dynamics', {}).get('relaxation', [])}
        for row, spin in enumerate(project['spins']):
            use = QtWidgets.QCheckBox(); use.setChecked(spin['id'] in entries)
            self.table.setCellWidget(row, 0, use)
            label = QtWidgets.QTableWidgetItem(spin['id']+' / '+spin['isotope'])
            label.setFlags(label.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, label)
            for column, key in ((2,'t1_s'),(3,'t2_s')):
                self.table.setItem(row, column, QtWidgets.QTableWidgetItem(str(entries.get(spin['id'], {}).get(key, 1.))))
        layout.addWidget(self.table)
        self.error = QtWidgets.QLabel(); self.error.setWordWrap(True); layout.addWidget(self.error)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.apply); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.resize(690,300)

    def apply(self):
        try:
            value = deepcopy(self.project)
            entries = []
            for row, spin in enumerate(value['spins']):
                if self.table.cellWidget(row,0).isChecked():
                    entries.append({'spin':spin['id'], 't1_s':float(self.table.item(row,2).text()), 't2_s':float(self.table.item(row,3).text())})
            dynamics = deepcopy(value.get('dynamics', {'model':'local_unital_lindblad_v1'}))
            dynamics['relaxation'] = entries
            if not entries and 'exchange' not in dynamics:
                value.pop('dynamics', None)
            else:value['dynamics'] = dynamics
            self.validated = validate_project(value)
        except Exception as exc:
            self.error.setText(f'{getattr(exc,"code","INVALID_INPUT")}: {exc}'); return
        self.accept()


class _Worker(QtCore.QObject):
    completed = QtCore.Signal(object)
    failed = QtCore.Signal(object)
    progress = QtCore.Signal(object)
    finished = QtCore.Signal()

    def __init__(self, project, kind, options, revision, stop):
        super().__init__()
        self.project,self.kind,self.options,self.revision,self.stop = project,kind,options,revision,stop

    @QtCore.Slot()
    def run(self):
        try:
            function = analyze_pathways if self.kind == 'pathway' else optimize
            result = function(self.project, **self.options, cancel=self.stop.is_set,
                              progress=lambda value:self.progress.emit((self.revision,value)))
            if not self.stop.is_set():self.completed.emit((self.revision,self.kind,result))
        except Exception as exc:self.failed.emit((self.revision,exc))
        finally:self.finished.emit()


class ExploreDialog(QtWidgets.QDialog):
    """One-checkpoint projection and a finite one-control search, without fitting."""
    def __init__(self, project, parent=None):
        super().__init__(parent)
        if 'indirect' in project or 'dynamics' in project:
            raise ValueError('Explore currently supports closed 1D projects only; States and open dynamics are not projected here')
        self.project = validate_project(project)
        self.result = None; self.result_kind = None
        self._thread = self._worker = self._stop = None
        self._revision = 0; self._current = True; self._close_pending = False
        self.setWindowTitle('SpinForge · explore a declared model'); self.resize(1050,820)
        layout = QtWidgets.QVBoxLayout(self)
        notice = QtWidgets.QLabel('Closed 1D teaching calculation. Mathematical coherence filters are not physical gradient/phase selection scans. Original receiver, phase-cycle and spatial weights are retained. Search compares only the explicitly listed values; no hardware calibration or fit.')
        notice.setWordWrap(True); layout.addWidget(notice)
        self.tabs = QtWidgets.QTabWidget(); layout.addWidget(self.tabs)
        pathway = QtWidgets.QWidget(); form = QtWidgets.QFormLayout(pathway)
        self.checkpoint_event = QtWidgets.QComboBox(); self.checkpoint_event.addItem('Initial state', 'initial')
        for event in self.project['events']:self.checkpoint_event.addItem('After '+event['id'], event['id'])
        self.isotope = QtWidgets.QComboBox(); self.isotope.addItems(sorted({s['isotope'] for s in self.project['spins']}))
        self.order = QtWidgets.QSpinBox()
        self.isotope.currentTextChanged.connect(self._isotope_changed); self._isotope_changed()
        form.addRow('Checkpoint',self.checkpoint_event); form.addRow('Isotope',self.isotope); form.addRow('Order q = m(row) − m(column)',self.order)
        self.tabs.addTab(pathway,'Coherence filter')
        search = QtWidgets.QWidget(); form = QtWidgets.QFormLayout(search)
        self.parameter = QtWidgets.QComboBox()
        for index,event in enumerate(self.project['events']):
            if event['kind']=='delay':
                self.parameter.addItem(event['id']+' · duration (s)', ['events',index,'duration_s'])
            for j, rotation in enumerate(event.get('rotations', [])):
                for key,label in [('angle_deg','angle'),('phase_deg','phase')]:
                    self.parameter.addItem(f"{event['id']} · {rotation['spin']} {label} (degrees)", ['events',index,'rotations',j,key])
        self.values = QtWidgets.QLineEdit(); self.values.setMaxLength(2048)
        self.values.setPlaceholderText('Explicit values, comma separated; 1..64 finite numbers')
        self.objective = QtWidgets.QComboBox(); self.objective.addItems(['real','imag'])
        self.sense = QtWidgets.QComboBox(); self.sense.addItems(['max','min'])
        form.addRow('One shared-API field', self.parameter); form.addRow('Values in the displayed units',self.values)
        form.addRow('Signed first acquired sample',self.objective); form.addRow('Choose',self.sense)
        self.tabs.addTab(search,'Discrete parameter search')
        buttons = QtWidgets.QHBoxLayout()
        self.run_button = QtWidgets.QPushButton('Run declared exploration'); self.run_button.clicked.connect(self.run)
        self.cancel_button = QtWidgets.QPushButton('Cancel'); self.cancel_button.clicked.connect(self.cancel)
        buttons.addWidget(self.run_button); buttons.addWidget(self.cancel_button); layout.addLayout(buttons)
        self.component = QtWidgets.QComboBox(); self.component.addItems(['Real','Imaginary']); self.component.currentIndexChanged.connect(self._display)
        layout.addWidget(self.component)
        self.plot = pg.PlotWidget(background='#12161b'); self.plot.showGrid(x=True,y=True,alpha=.15); layout.addWidget(self.plot,1)
        self.legend = QtWidgets.QLabel(); self.legend.setWordWrap(True); layout.addWidget(self.legend)
        self.table = QtWidgets.QTableWidget(); self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch); self.table.setMaximumHeight(190)
        layout.addWidget(self.table)
        self.report = QtWidgets.QPlainTextEdit(); self.report.setReadOnly(True); self.report.setMaximumHeight(130); layout.addWidget(self.report)
        self.status = QtWidgets.QLabel('Choose a checkpoint or enter an explicit search grid. The original project is never modified.')
        self.status.setWordWrap(True); layout.addWidget(self.status)
        for widget in (self.checkpoint_event,self.isotope,self.parameter,self.objective,self.sense):widget.currentIndexChanged.connect(self._changed)
        self.order.valueChanged.connect(self._changed); self.values.textChanged.connect(self._changed); self.tabs.currentChanged.connect(self._changed)
        self._buttons()

    @property
    def running(self):return self._thread is not None

    def _isotope_changed(self,*_):
        count = sum(s['isotope']==self.isotope.currentText() for s in self.project['spins'])
        self.order.setRange(-count,count)

    def _buttons(self):
        self.run_button.setEnabled(self._current and not self.running)
        self.cancel_button.setEnabled(self.running)

    def _changed(self,*_):
        self._revision += 1; self.result = None; self.result_kind = None
        if self._stop is not None:self._stop.set()
        self.plot.clear(); self.table.setRowCount(0); self.report.clear(); self.legend.clear()
        self._buttons()

    def invalidate_project(self):
        self._current = False; self._changed()
        self.status.setText('Project changed. Reopen Explore after applying the new project.')

    def run(self):
        if self.running or not self._current:return
        self._changed()
        try:
            if self.tabs.currentIndex()==0:
                kind='pathway'; options={'checkpoints':[{'after_event':self.checkpoint_event.currentData(),'orders':{self.isotope.currentText():self.order.value()}}]}
            else:
                kind='optimize'; path=self.parameter.currentData()
                if path is None:raise ValueError('This project has no editable pulse or delay parameter')
                text=self.values.text()
                if not text.strip():raise ValueError('Enter 1..64 explicit finite values')
                values=[float(value.strip()) for value in text.split(',')]
                if not 1<=len(values)<=64 or not all(math.isfinite(x) for x in values):raise ValueError('Enter 1..64 finite values')
                options={'paths':[path], 'values':values,'metric':self.objective.currentText(),'sense':self.sense.currentText()}
        except Exception as exc:self.status.setText(f'INVALID_INPUT: {exc}');return
        self._stop=threading.Event(); thread=QtCore.QThread(self)
        worker=_Worker(self.project,kind,options,self._revision,self._stop); worker.moveToThread(thread)
        thread.started.connect(worker.run); worker.completed.connect(self._completed); worker.failed.connect(self._failed); worker.progress.connect(self._progress)
        worker.finished.connect(thread.quit); worker.finished.connect(worker.deleteLater); thread.finished.connect(self._finished)
        self._thread,self._worker=thread,worker; self.status.setText('Checking aggregate work/memory and running bounded exploration…');self._buttons();thread.start()

    def cancel(self):
        if self._stop is not None:self._stop.set();self.status.setText('Cancelling at the next engine checkpoint…')

    @QtCore.Slot(object)
    def _progress(self,payload):
        revision,value=payload
        if revision==self._revision and self._stop is not None and not self._stop.is_set():self.status.setText(f"{value['stage']}: {value['completed']} / {value['total']}")

    @QtCore.Slot(object)
    def _completed(self,payload):
        revision,kind,result=payload
        if revision!=self._revision or self._stop is None or self._stop.is_set():return
        self.result,self.result_kind=result,kind
        self._display(); self.status.setText('Complete. All results use the declared original project and receiver. No winner is applied automatically.')

    @QtCore.Slot(object)
    def _failed(self,payload):
        revision,exc=payload
        if revision==self._revision and self._stop is not None and not self._stop.is_set():self.status.setText(f'{getattr(exc,"code","EXPLORATION_ERROR")}: {exc}')

    @QtCore.Slot()
    def _finished(self):
        thread=self._thread; thread.wait(); thread.deleteLater()
        self._thread=self._worker=self._stop=None; self._buttons()
        if self._close_pending:self.close()

    def _display(self,*_):
        self.plot.clear()
        if self.result is None:return
        report=self.result.to_dict()
        self.component.setEnabled(self.result_kind=='pathway')
        if self.result_kind=='pathway':
            times=np.arange(self.project['acquisition']['points'],dtype=float)*self.project['acquisition']['dwell_s']
            signals=[self.result.total_fid,self.result.selected_fid,self.result.rejected_fid]
            for signal,color in zip(signals,('#f4f0df','#7ed8e4','#f2a77b')):
                self.plot.plot(times,signal.real if self.component.currentIndex()==0 else signal.imag,pen=pg.mkPen(color,width=1.5))
            self.plot.setLabel('bottom','Acquisition time',units='s'); self.plot.setLabel('left','Signed receiver amplitude')
            self.legend.setText('Ivory: physical total · cyan: mathematically selected · orange: total − selected. Original cycle/position weights and receiver included.')
            self.table.setColumnCount(5); self.table.setHorizontalHeaderLabels(['Index','Time (s)','Total (complex)','Selected (complex)','Rejected (complex)']); self.table.setRowCount(len(times))
            for row,time in enumerate(times):
                for col,value in enumerate([row,format(time,'.17g'),*[str(complex(signal[row])) for signal in signals]]):self.table.setItem(row,col,QtWidgets.QTableWidgetItem(str(value)))
            for key in ('total_fid','selected_fid','rejected_fid'):report.pop(key)
        else:
            rows=report['sweep']['rows']; metric=report['metric']
            self.plot.plot([r['parameter'] for r in rows],[r[metric] for r in rows],pen=None,symbol='o',symbolBrush='#7ed8e4')
            self.plot.setLabel('bottom','Declared parameter',units=report['sweep']['units']); self.plot.setLabel('left',f'Signed first FID sample ({metric})')
            self.legend.setText(f"Winner index {report['winner']['index']} (zero-based): parameter {report['winner']['parameter']:g}, score {report['winner']['score']:+.8g}; first tied input row wins. This is nominal discrete selection, not continuous optimization.")
            self.table.setColumnCount(4); self.table.setHorizontalHeaderLabels(['Parameter','Real','Imaginary','Magnitude']); self.table.setRowCount(len(rows))
            for row,values in enumerate(rows):
                for col,key in enumerate(('parameter','real','imag','magnitude')):self.table.setItem(row,col,QtWidgets.QTableWidgetItem(format(values[key],'.17g')))
        self.report.setPlainText(json.dumps(report,indent=2)); self.plot.enableAutoRange()

    def closeEvent(self,event):
        if self.running:self._close_pending=True;self.cancel();event.ignore();return
        super().closeEvent(event)

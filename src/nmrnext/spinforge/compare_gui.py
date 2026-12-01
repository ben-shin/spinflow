"""Optional Qt comparison dialog; numerical decisions live in compare.py."""
import json
import threading

from PySide6 import QtCore, QtWidgets
import pyqtgraph as pg

from ..io import describe_dataset
from .compare import compare_reference_file


class _CompareWorker(QtCore.QObject):
    completed=QtCore.Signal(object)
    failed=QtCore.Signal(object)
    finished=QtCore.Signal()

    def __init__(self,simulated,path,options,revision,stop):
        super().__init__()
        self.simulated,self.path,self.options,self.revision,self.stop=simulated,path,options,revision,stop

    @QtCore.Slot()
    def run(self):
        try:
            if not self.stop.is_set():
                result=compare_reference_file(self.simulated,self.path,**self.options)
                if not self.stop.is_set():self.completed.emit((self.revision,result))
        except Exception as exc:self.failed.emit((self.revision,exc))
        finally:self.finished.emit()


class ComparisonDialog(QtWidgets.QDialog):
    """Compare a fixed simulated spectrum snapshot with an explicit file/grid."""
    def __init__(self,simulated,workbench=None,parent=None):
        super().__init__(parent)
        self.simulated,self.workbench=simulated,workbench
        self.reference_path=None;self.reference_header=None;self.result=None
        self._thread=self._worker=self._stop=None
        self._revision=0;self._close_pending=False;self._loading=False
        self._source_current=True
        self.setWindowTitle('SpinForge · compare signed spectra')
        self.resize(1100,850)
        layout=QtWidgets.QVBoxLayout(self)
        notice=QtWidgets.QLabel('Compare raw signed samples on an explicitly shared grid. No alignment, interpolation, phase fit or intensity scaling. Differences are descriptive; simulated and acquired intensity units may differ.')
        notice.setWordWrap(True);layout.addWidget(notice)
        file_row=QtWidgets.QHBoxLayout()
        self.open_button=QtWidgets.QPushButton('Open reference spectrum…');self.open_button.clicked.connect(self._choose)
        file_row.addWidget(self.open_button)
        self.path_label=QtWidgets.QLabel('No reference selected');self.path_label.setWordWrap(True);self.path_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        file_row.addWidget(self.path_label,1);layout.addLayout(file_row)
        self.header_label=QtWidgets.QLabel(f"Simulated: {simulated.data.dtype}, shape {simulated.data.shape}; frequency domain required")
        self.header_label.setWordWrap(True);layout.addWidget(self.header_label)
        self.mapping=QtWidgets.QTableWidget(len(simulated.axes),4)
        self.mapping.setHorizontalHeaderLabels(['Simulated axis / nucleus','Reference axis','Compare coordinates','Reverse reference points'])
        self.mapping.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.mapping.setMaximumHeight(130);layout.addWidget(self.mapping)
        self._rows=[]
        for row,axis in enumerate(simulated.axes):
            item=QtWidgets.QTableWidgetItem(f'{axis.id} · {axis.nucleus}')
            item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEditable)
            self.mapping.setItem(row,0,item)
            ref=QtWidgets.QComboBox();unit=QtWidgets.QComboBox();unit.addItems(['Hz','ppm'])
            reverse=QtWidgets.QCheckBox('Explicitly reverse')
            for col,widget in enumerate((ref,unit,reverse),1):self.mapping.setCellWidget(row,col,widget)
            ref.currentIndexChanged.connect(self._changed);unit.currentIndexChanged.connect(self._changed);reverse.toggled.connect(self._changed)
            self._rows.append((axis.id,ref,unit,reverse))
        options=QtWidgets.QHBoxLayout()
        self.channels=QtWidgets.QComboBox();self.channels.addItem('All quadrature channels','all');self.channels.addItem('Real only · component 0','real')
        self.channels.currentIndexChanged.connect(self._changed)
        options.addWidget(QtWidgets.QLabel('Signed channels'));options.addWidget(self.channels)
        self.memory=QtWidgets.QSpinBox();self.memory.setRange(16,1024);self.memory.setValue(256);self.memory.setSuffix(' MiB')
        self.memory.valueChanged.connect(self._changed)
        options.addWidget(QtWidgets.QLabel('Working-array budget'));options.addWidget(self.memory)
        layout.addLayout(options)
        self.relative=QtWidgets.QCheckBox('I declare that both uncalibrated Hz inputs use the same relative carrier frame')
        self.relative.toggled.connect(self._changed);layout.addWidget(self.relative)
        self.roundoff=QtWidgets.QCheckBox('Allow fixed float64 coordinate roundoff only (8ε · max(1, |x|, |y|)); not header/reference uncertainty')
        self.roundoff.toggled.connect(self._changed);layout.addWidget(self.roundoff)
        buttons=QtWidgets.QHBoxLayout()
        self.compare_button=QtWidgets.QPushButton('Check grid and compare');self.compare_button.clicked.connect(self.compare)
        self.cancel_button=QtWidgets.QPushButton('Cancel delivery');self.cancel_button.clicked.connect(self.cancel)
        buttons.addWidget(self.compare_button);buttons.addWidget(self.cancel_button);layout.addLayout(buttons)
        self.report=QtWidgets.QPlainTextEdit();self.report.setReadOnly(True);self.report.setMaximumHeight(170);layout.addWidget(self.report)
        self.component=QtWidgets.QComboBox();self.component.currentIndexChanged.connect(self._display);layout.addWidget(self.component)
        self.plot=pg.PlotWidget(background='#15181c');self.plot.showGrid(x=True,y=True,alpha=.15);self.plot.setMinimumHeight(200)
        layout.addWidget(self.plot,1)
        self.view_note=QtWidgets.QLabel('1D: paired traces and signed residual. 2D: open each complete view in Workbench using the same coordinate frame.')
        self.view_note.setWordWrap(True);layout.addWidget(self.view_note)
        outputs=QtWidgets.QHBoxLayout();self.output_buttons=[]
        for role in ('simulated','reference','residual'):
            button=QtWidgets.QPushButton('View '+role+' in Workbench')
            button.clicked.connect(lambda _=False,role=role:self.show_in_workbench(role))
            outputs.addWidget(button);self.output_buttons.append(button)
        layout.addLayout(outputs)
        self.status=QtWidgets.QLabel('Choose an acquired or stored frequency-domain spectrum; raw FIDs must be processed first.')
        self.status.setWordWrap(True);self.status.setTextFormat(QtCore.Qt.TextFormat.PlainText);layout.addWidget(self.status)
        self._buttons()

    @property
    def running(self):return self._thread is not None

    def _changed(self,*_):
        if self._loading:return
        self._revision+=1;self.result=None;self.plot.clear();self.report.clear()
        if self._stop is not None:self._stop.set()
        self._buttons()

    def _buttons(self):
        self.compare_button.setEnabled(self._source_current and self.reference_path is not None and not self.running)
        self.open_button.setEnabled(self._source_current)
        self.cancel_button.setEnabled(self.running)
        for button in self.output_buttons:button.setEnabled(self.result is not None and self.workbench is not None and not self.running)

    def select_reference(self,path):
        if not self._source_current:raise ValueError('Simulation changed; reopen comparison for the new result')
        header=describe_dataset(path)
        self._changed();self.reference_path=str(path);self.reference_header=header
        self.path_label.setText(str(path))
        self.header_label.setText(f"Simulated: {self.simulated.data.dtype}, {self.simulated.data.shape}. Reference: {header.dtype}, {header.shape}. Only matching frequency grids can proceed.")
        self._loading=True
        try:
            for sid,combo,unit,reverse in self._rows:
                combo.clear()
                for axis in header.axes:combo.addItem(f'{axis.id} · {axis.nucleus} · {axis.domain}',axis.id)
                # Suggest by an unambiguous nucleus label; the complete visible
                # mapping is explicitly confirmed by Check grid and compare.
                isotope=self.simulated.axis(sid).nucleus
                matches=[i for i,a in enumerate(header.axes) if a.nucleus==isotope]
                if len(matches)==1:combo.setCurrentIndex(matches[0])
        finally:self._loading=False
        self.status.setText('Check the axis map, units, channel scope and orientation, then compare. No samples have been loaded from the reference yet.')
        self._buttons()

    def options(self):
        return {'axis_map':{sid:ref.currentData() for sid,ref,unit,rev in self._rows},
                'units':{sid:unit.currentText() for sid,ref,unit,rev in self._rows},
                'reverse_axes':[sid for sid,ref,unit,rev in self._rows if rev.isChecked()],
                'channels':self.channels.currentData(),'allow_relative_hz':self.relative.isChecked(),
                'coordinate_policy':'float64-roundoff' if self.roundoff.isChecked() else 'exact',
                'memory_bytes':self.memory.value()*(1<<20)}

    def _choose(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,'Open processed reference spectrum','','Supported spectra (*.nmrh5 *.h5 *.ft1 *.ft2 *.ucsf *.dx *.jdx);;All files (*)')
        if path:
            try:self.select_reference(path)
            except Exception as exc:self.status.setText(f'{getattr(exc,"code","REFERENCE_ERROR")}: {exc}')

    def compare(self):
        if self.running or self.reference_path is None or not self._source_current:return
        self._changed();self._stop=threading.Event()
        thread=QtCore.QThread(self)
        worker=_CompareWorker(self.simulated,self.reference_path,self.options(),self._revision,self._stop)
        worker.moveToThread(thread);thread.started.connect(worker.run)
        worker.completed.connect(self._completed);worker.failed.connect(self._failed)
        worker.finished.connect(thread.quit);worker.finished.connect(worker.deleteLater)
        thread.finished.connect(self._finished)
        self._thread,self._worker=thread,worker
        self.status.setText('Checking headers/grid and comparing bounded samples…');self._buttons();thread.start()

    def cancel(self):
        if self._stop is not None:
            self._stop.set();self.status.setText('Result delivery cancelled. Waiting for the bounded file/array operation to finish safely…')

    def invalidate_simulation(self):
        self._source_current=False;self._changed()
        self.status.setText('Simulation was edited or replaced. Close this view and reopen comparison after simulating the new project.')

    @QtCore.Slot(object)
    def _completed(self,payload):
        revision,result=payload
        if revision!=self._revision or self._stop is None or self._stop.is_set():return
        self.result=result
        self.component.clear()
        for metric in result.report['metrics']:self.component.addItem(f"Component {metric['simulated_component']} vs reference {metric['reference_component']}")
        self.report.setPlainText(json.dumps(result.report['metrics'],indent=2)+'\nRaw signed units; no amplitude scaling. Relative L2 is undefined for zero reference norm.')
        self.status.setText('Comparable grids confirmed. Differences describe these raw signed arrays; no experimental agreement or concentration is asserted.')
        self._display();self._buttons()

    @QtCore.Slot(object)
    def _failed(self,payload):
        revision,exc=payload
        if revision==self._revision and self._stop is not None and not self._stop.is_set():
            self.status.setText(f'{getattr(exc,"code","COMPARISON_ERROR")}: {exc}')

    @QtCore.Slot()
    def _finished(self):
        thread=self._thread;thread.wait();thread.deleteLater()
        self._thread=self._worker=self._stop=None;self._buttons()
        if self._close_pending:self._close_pending=False;self.close()

    def _display(self,*_):
        self.plot.clear()
        if self.result is None:return
        is_1d=len(self.result.simulated.axes)==1;self.plot.setVisible(is_1d)
        if not is_1d:
            self.view_note.setText('2D comparison ready: open the simulated, reference and signed residual views in Workbench below. All selected channels share the explicit comparison axes.');return
        index=max(0,self.component.currentIndex());axis=self.result.simulated.axes[0]
        unit=self.result.report['plan']['units'][axis.id]
        x=self.result.simulated.coordinates(axis.id,unit)
        for role,color in [('simulated','#f4f0df'),('reference','#7ed8e4'),('residual','#f2a77b')]:
            self.plot.plot(x,getattr(self.result,role).data[index],pen=pg.mkPen(color,width=1.5))
        self.plot.setLabel('bottom',axis.nucleus,units=unit);self.plot.setLabel('left','Raw signed intensity')
        self.view_note.setText('Ivory: simulation · cyan: reference · orange: signed simulation − reference. No rescaling.')
        self.plot.enableAutoRange()

    def show_in_workbench(self,role):
        if self.result is None or self.running or self.workbench is None:return
        if self.workbench._busy:self.status.setText('Wait for the Workbench job to finish before changing its dataset.');return
        if role not in ('simulated','reference','residual'):raise ValueError('Unknown comparison view')
        self.workbench.load_dataset_now(getattr(self.result,role),'SpinForge comparison · '+role)
        self.workbench.show();self.workbench.raise_()

    def closeEvent(self,event):
        if self.running:
            self._close_pending=True;self.cancel();event.ignore();return
        super().closeEvent(event)

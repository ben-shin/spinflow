"""Real Qt editor and Workbench handoff, using the shared simulation engine."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np
from PySide6 import QtCore, QtTest, QtWidgets

from nmrnext.errors import NMRNextError
from nmrnext.gui import Workbench
from nmrnext.operations import run_operations
from nmrnext.spinforge import engine, library
from nmrnext.spinforge.gui import EventDialog, SpinForgeWindow


class SpinForgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.window = SpinForgeWindow()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.cancel()
        self.wait_for(lambda: not self.window.running)
        with patch.object(QtWidgets.QMessageBox, 'question', return_value=QtWidgets.QMessageBox.StandardButton.Discard):
            self.window.close()
        self.window.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait_for(self, predicate, seconds=8):
        end = time.monotonic()+seconds
        while not predicate() and time.monotonic()<end:
            self.app.processEvents()
            time.sleep(.002)
        self.app.processEvents()
        self.assertTrue(predicate(), self.window.status.text())

    def simulate(self):
        QtTest.QTest.mouseClick(self.window.simulate_button, QtCore.Qt.MouseButton.LeftButton)
        self.wait_for(lambda: not self.window.running)
        self.assertIsNotNone(self.window.result, self.window.status.text())

    def test_default_inept_typed_controls_and_atomic_invalid_edit(self):
        w = self.window
        before = deepcopy(w.project)
        self.assertEqual({s['isotope'] for s in before['spins']}, {'1H', '15N'})
        self.assertEqual(w.spin_table.rowCount(), 2)
        w.coupling_table.item(0, 2).setText('-85.5')
        self.assertTrue(w._draft_dirty)
        self.assertFalse(w.simulate_button.isEnabled())
        w.apply_system()
        self.assertEqual(w.project['couplings'][0]['j_hz'], -85.5)
        self.assertTrue(w.simulate_button.isEnabled())
        w.spin_table.item(0, 2).setText('nan')
        w.apply_system()
        self.assertEqual(w.project['couplings'][0]['j_hz'], -85.5)
        self.assertEqual(w.project['spins'], before['spins'])
        self.assertIn('INVALID', w.status.text())
        w.undo()  # discard the invalid draft
        w.undo()  # undo the validated coupling edit
        self.assertEqual(w.project, before)
        w.redo()
        self.assertEqual(w.project['couplings'][0]['j_hz'], -85.5)

    def test_event_dialog_preserves_signed_float_values_and_simultaneous_pulses(self):
        event = {'id': 'numeric', 'kind': 'pulse', 'rotations': [
            {'spin': self.window.project['spins'][0]['id'], 'angle_deg': -90.1234567890123, 'phase_deg': 23456.7890123456},
            {'spin': self.window.project['spins'][1]['id'], 'angle_deg': 180., 'phase_deg': -90.}]}
        dialog = EventDialog(event, self.window.project['spins'])
        self.assertEqual(dialog.value(), event)
        dialog.rotation_fields[0][2].setText('-45')
        self.assertEqual(dialog.value()['rotations'][0]['angle_deg'], -45)
        dialog.deleteLater()
        delay = {'id': 'delay', 'kind': 'delay', 'duration_s': 1/360.}
        dialog = EventDialog(delay, self.window.project['spins'])
        self.assertEqual(dialog.value(), delay)
        dialog.deleteLater()

    def test_event_selection_duplicate_move_delete_and_undo(self):
        w = self.window
        original = deepcopy(w.project['events'])
        w.select_event(1)
        w.duplicate_event()
        self.assertEqual(len(w.project['events']), len(original)+1)
        duplicate = w.project['events'][2]
        self.assertNotEqual(duplicate['id'], original[1]['id'])
        self.assertEqual({k:v for k,v in duplicate.items() if k!='id'}, {k:v for k,v in original[1].items() if k!='id'})
        w.move_event(-1)
        self.assertEqual(w.project['events'][1], duplicate)
        w.delete_event()
        self.assertEqual(w.project['events'], original)
        w.undo()
        self.assertEqual(w.project['events'][1], duplicate)
        w.timeline.eventSelected.emit(0)
        self.assertEqual(w.event_table.currentRow(), 0)
        self.assertIn('before → after', w.step_label.text())

    def test_open_save_strict_versioned_project_and_no_overwrite(self):
        w = self.window
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'project.json'
            w.save_project(path)
            saved = path.read_bytes()
            with self.assertRaises(NMRNextError):w.save_project(path)
            self.assertEqual(path.read_bytes(), saved)
            w.set_project(library.example_project('single-spin'))
            w.open_project(path)
            self.assertEqual(json.loads(saved)['name'], w.project['name'])
            self.assertFalse(w.dirty)
            bad = Path(directory)/'bad.json'
            value = deepcopy(w.project); value['schema_version'] = 'unrecognized'
            bad.write_text(json.dumps(value))
            before = deepcopy(w.project)
            with self.assertRaises(NMRNextError):w.open_project(bad)
            self.assertEqual(w.project, before)

    def test_advanced_duplicate_json_rejected_and_system_precision_preserved(self):
        w = self.window
        p = deepcopy(w.project)
        p['acquisition']['dwell_s'] = 1/48000.
        p['acquisition']['receiver_phase_deg'] = -12.123456789012345
        w.set_project(p)
        w.apply_system()
        self.assertEqual(w.project['acquisition'], p['acquisition'])
        before = deepcopy(w.project)
        text = json.dumps(before).replace('"schema_version": "1"', '"schema_version": "1", "schema_version": "1"')
        w.json_editor.setPlainText(text)
        w.apply_json()
        self.assertEqual(w.project, before)
        self.assertIn('Duplicate JSON field', w.status.text())
        self.assertFalse(w.simulate_button.isEnabled())

    def test_before_after_signs_predict_reveal_and_actual_fid(self):
        w = self.window
        p = library.example_project('single-spin')
        spin = p['spins'][0]['id']
        p['initial'] = [{'coefficient': 1., 'operators': {spin: 'z'}}]
        p['events'] = [{'id': 'x90', 'kind': 'pulse', 'rotations': [{'spin':spin, 'angle_deg':90., 'phase_deg':0.}]}]
        p['phase_cycle'] = [{'weight':1., 'receiver_phase_deg':0., 'phase_offsets_deg':{}}]
        p['acquisition']['receiver_phase_deg'] = 0.
        w.set_project(p)
        self.simulate()
        self.assertAlmostEqual(w.result.fid[0].real, 0., places=12)
        self.assertAlmostEqual(w.result.fid[0].imag, -1., places=12)
        text = w.inspection.toPlainText()
        self.assertIn('BEFORE', text); self.assertIn('AFTER', text)
        self.assertIn('+1  '+spin+'z', text)
        self.assertIn('-1  '+spin+'y', text)
        w.predict.setChecked(True)
        self.assertIn('Write a prediction', w.inspection.toPlainText())
        w.prediction.setPlainText('-Iy')
        QtTest.QTest.mouseClick(w.reveal_button, QtCore.Qt.MouseButton.LeftButton)
        self.assertIn('-1  '+spin+'y', w.inspection.toPlainText())
        self.assertEqual(w.prediction.toPlainText(), '-Iy')
        plotted = w.plot.listDataItems()
        self.assertEqual(len(plotted), 2)
        np.testing.assert_array_equal(plotted[0].xData, w.result.times_s)
        np.testing.assert_array_equal(plotted[1].yData, w.result.fid.imag)

    def test_actual_worker_cancellation_returns_to_editable_state(self):
        w = self.window
        w.simulate()
        w.cancel()
        self.wait_for(lambda: not w.running)
        self.assertIsNone(w.result)
        self.assertFalse(w.cancel_button.isEnabled())
        self.assertTrue(w.simulate_button.isEnabled())
        self.assertIn('cancelled', w.status.text().lower())

    def test_worker_error_is_visible_without_result(self):
        w = self.window
        with patch('nmrnext.spinforge.gui.engine.simulate', side_effect=NMRNextError('TEST_FAILURE', 'deliberate failure')):
            w.simulate()
            self.wait_for(lambda: not w.running)
        self.assertIsNone(w.result)
        self.assertIn('TEST_FAILURE', w.status.text())
        self.assertTrue(w.simulate_button.isEnabled())

    def test_edit_during_running_job_rejects_old_result_even_if_worker_returns(self):
        w = self.window
        result = engine.simulate(w.project)
        started = threading.Event(); release = threading.Event()
        def waiting(*args, **kwargs):
            started.set()
            release.wait(3)
            return result
        with patch('nmrnext.spinforge.gui.engine.simulate', side_effect=waiting):
            try:
                w.simulate()
                self.wait_for(started.is_set)
                old_revision = w._revision
                w.spin_table.item(0, 2).setText('123')
                self.assertGreater(w._revision, old_revision)
                release.set()
                self.wait_for(lambda: not w.running)
            finally:release.set()
        self.assertIsNone(w.result)
        w._completed((old_revision, result))
        self.assertIsNone(w.result)
        self.assertFalse(w.send_button.isEnabled())

    def test_busy_close_cancels_without_destroying_thread(self):
        w = self.window
        w.simulate()
        self.assertFalse(w.close())
        self.wait_for(lambda: not w.running)
        self.assertFalse(w.isVisible())
        self.assertIsNone(w._thread)

    def test_real_workbench_handoff_fid_and_existing_fft_spectrum(self):
        w = self.window
        workbench = Workbench()
        w.workbench = workbench
        try:
            self.simulate()
            w.send_to_workbench()
            fid = workbench.source
            self.assertEqual(fid.axes[0].domain, 'time')
            np.testing.assert_array_equal(fid.data[0]+1j*fid.data[1], w.result.fid)
            expected = run_operations(fid, [{'op':'fft', 'axis':fid.axes[0].id}], backend='numpy')
            w.view.setCurrentIndex(1)
            w.send_to_workbench()
            self.assertEqual(workbench.source.axes[0].domain, 'frequency')
            np.testing.assert_allclose(workbench.source.data, expected.data, rtol=1e-13, atol=1e-13)
            np.testing.assert_array_equal(workbench.source.coordinates(expected.axes[0].id), expected.coordinates(expected.axes[0].id))
            before = workbench.source
            workbench._busy = True
            w.view.setCurrentIndex(0); w.send_to_workbench()
            self.assertIs(workbench.source, before)
            self.assertIn('running job', w.status.text())
        finally:
            workbench._busy = False
            workbench.close(); workbench.deleteLater()
            w.workbench = None

    def test_workbench_lazy_entry_preserves_existing_processing_source(self):
        workbench = Workbench()
        try:
            self.assertIsNone(workbench._spinforge)
            workbench.spinforge_button.click()
            child = workbench._spinforge
            self.assertIsInstance(child, SpinForgeWindow)
            self.assertIsNone(workbench.source)
            workbench.spinforge_button.click()
            self.assertIs(workbench._spinforge, child)
        finally:
            workbench.close(); workbench.deleteLater()

    def test_explicit_ppm_controls_resolve_offsets_and_preserve_reference_on_edits(self):
        w = self.window
        w._add_row(w.reference_table,['1H','600','4.7'])
        w._add_row(w.reference_table,['15N','60.8','118'])
        w.spin_table.item(0,2).setText('8.3'); w.spin_table.item(0,3).setText('ppm')
        w.spin_table.item(1,2).setText('115.5'); w.spin_table.item(1,3).setText('ppm')
        w.apply_system()
        self.assertFalse(w._draft_dirty,w.status.text())
        self.assertAlmostEqual(w.project['spins'][0]['offset_hz'],2160.)
        self.assertAlmostEqual(w.project['spins'][1]['offset_hz'],-152.)
        refs = deepcopy(w.project['references'])
        self.assertEqual(w.spin_table.item(0,3).text(),'Hz')
        w.coupling_table.item(0,2).setText('-91')
        w.apply_system()
        self.assertEqual(w.project['references'],refs)
        self.assertAlmostEqual(w.project['spins'][1]['offset_hz'],-152.)

    def test_coupling_network_has_signed_edge_and_selects_real_spin_table(self):
        w = self.window
        labels = [item.toPlainText() for item in w.network.scene().items() if isinstance(item,QtWidgets.QGraphicsTextItem)]
        self.assertTrue(any('J = -90 Hz' in label and 'weak' in label for label in labels))
        self.assertTrue(any('15N' in label for label in labels))
        w.editor_tabs.setCurrentIndex(3)
        w.network.spinSelected.emit(1)
        self.assertEqual(w.editor_tabs.currentIndex(),0)
        self.assertEqual(w.spin_table.currentRow(),1)
        w.set_project(library.example_project('hnc'))
        edges = [item for item in w.network.scene().items() if isinstance(item,QtWidgets.QGraphicsLineItem)]
        self.assertEqual(len(edges),len(w.project['couplings']))

    def test_states_project_form_save_open_and_inspection_preserve_indirect_and_refs(self):
        from nmrnext.spinforge.states import example_states_project
        w = self.window
        p = example_states_project(points1=4,points2=16)
        p['references'] = {'1H':{'observation_mhz':600.,'carrier_ppm':4.7},'15N':{'observation_mhz':60.8,'carrier_ppm':118.}}
        w.set_project(p)
        indirect = deepcopy(w.project['indirect'])
        w.spin_table.item(0,2).setText('150')
        w.apply_system()
        self.assertEqual(w.project['indirect'],indirect)
        self.assertEqual(w.project['references'],p['references'])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'states.json'
            w.save_project(path)
            w.set_project(library.example_project('single-spin'))
            w.open_project(path)
            self.assertEqual(w.project['indirect'],indirect)
        self.simulate()
        self.assertEqual(w.result.data.shape,(4,4,16))
        w.select_event(5)
        w.increment.setValue(2); w.quadrature.setCurrentText('S'); w.scan.setCurrentText('B')
        self.wait_for(lambda:not w.running)
        self.assertEqual(w._inspection_cache[0],(5,2,'S',1))
        reports = dict(w._inspection_cache[1])
        self.assertAlmostEqual(reports['AFTER']['time_s']-reports['BEFORE']['time_s'],2*indirect['dwell_s']/2)
        self.assertIn('t1 index 2, S readback, scan B',w.inspection.toPlainText())
        self.assertIn('Individual coherent',w.inspection.toPlainText())
        w.predict.setChecked(True)
        self.assertIn('Write a prediction',w.inspection.toPlainText())
        w.reveal_button.click()
        self.assertIn('BEFORE',w.inspection.toPlainText())

    def test_protected_states_move_reports_error_without_changing_history(self):
        from nmrnext.spinforge.states import example_states_project
        w = self.window
        w.set_project(example_states_project(points1=2,points2=4))
        before = deepcopy(w.project)
        history = deepcopy(w._history)
        w.select_event(7)  # evolve-b cannot cross readback-n.
        w.move_event(1)
        self.assertEqual(w.project,before)
        self.assertEqual(w._history,history)
        self.assertIn('ordered',w.status.text())

    def test_complete_states_fid_and_two_axis_spectrum_handoff(self):
        from nmrnext.spinforge.states import example_states_project
        w = self.window; workbench = Workbench(); w.workbench = workbench
        try:
            w.set_project(example_states_project(points1=4,points2=16))
            self.simulate()
            w.send_to_workbench()
            source = workbench.source
            self.assertEqual(source.complex_axes,('N','H'))
            self.assertEqual([axis.domain for axis in source.axes],['time','time'])
            np.testing.assert_array_equal(source.data,w.result.data)
            expected = run_operations(source,[{'op':'fft','axis':'H'},{'op':'fft','axis':'N'}],backend='numpy')
            w.view.setCurrentIndex(1); w.send_to_workbench()
            self.assertEqual([axis.domain for axis in workbench.source.axes],['frequency','frequency'])
            np.testing.assert_array_equal(workbench.source.data,expected.data)
            self.assertEqual(len(workbench.source.data),4)
            self.assertIn('4 independent channels',w.data_summary.text())
        finally:
            workbench.close(); workbench.deleteLater(); w.workbench = None

    def test_states_cancellation_and_invalid_control_edit_install_no_partial_result(self):
        from nmrnext.spinforge.states import example_states_project
        w = self.window; w.set_project(example_states_project(points1=8,points2=32))
        before = deepcopy(w.project)
        invalid = deepcopy(before); invalid['events'][5]['duration_s'] = .001
        with self.assertRaises(NMRNextError):w.set_project(invalid)
        self.assertEqual(w.project,before)
        w.simulate(); w.cancel()
        self.wait_for(lambda:not w.running)
        self.assertIsNone(w.result)
        self.assertIsNone(w._inspection_cache)
        self.assertFalse(w.send_button.isEnabled())


if __name__ == '__main__':
    unittest.main()

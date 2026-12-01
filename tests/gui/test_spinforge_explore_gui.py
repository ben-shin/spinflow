"""Optional exploration controls call the real bounded APIs without changing projects."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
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
from nmrnext.spinforge.library import example_project
from nmrnext.spinforge.pathways import analyze_pathways
from nmrnext.spinforge.optimize import optimize
from nmrnext.spinforge.gui import SpinForgeWindow
from nmrnext.spinforge.explore_gui import ExploreDialog, RelaxationDialog
from nmrnext.spinforge.states import example_states_project


class ExploreGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.project=example_project('single-spin'); self.project['acquisition']['points']=16
        self.dialog=ExploreDialog(self.project); self.dialog.show(); self.app.processEvents()

    def wait(self,predicate):
        end=time.monotonic()+8
        while not predicate() and time.monotonic()<end:self.app.processEvents();time.sleep(.002)
        self.app.processEvents();self.assertTrue(predicate(),self.dialog.status.text())

    def tearDown(self):
        self.dialog.cancel();self.wait(lambda:not self.dialog.running)
        self.dialog.close();self.dialog.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.Type.DeferredDelete);self.app.processEvents()

    def test_real_checkpoint_controls_all_curves_and_every_sample(self):
        self.dialog.checkpoint_event.setCurrentIndex(1);self.dialog.order.setValue(-1)
        original=deepcopy(self.project)
        QtTest.QTest.mouseClick(self.dialog.run_button,QtCore.Qt.MouseButton.LeftButton)
        self.wait(lambda:not self.dialog.running)
        self.assertIsNotNone(self.dialog.result)
        expected=analyze_pathways(self.project,[{'after_event':'excite','orders':{'1H':-1}}])
        np.testing.assert_array_equal(self.dialog.result.selected_fid,expected.selected_fid)
        self.assertEqual(self.dialog.table.rowCount(),16)
        curves=self.dialog.plot.listDataItems();self.assertEqual(len(curves),3)
        times=np.arange(16)*self.project['acquisition']['dwell_s']
        for curve,signal in zip(curves,[expected.total_fid,expected.selected_fid,expected.rejected_fid]):
            np.testing.assert_array_equal(curve.xData,times);np.testing.assert_array_equal(curve.yData,signal.real)
        self.dialog.component.setCurrentIndex(1)
        np.testing.assert_array_equal(self.dialog.plot.listDataItems()[1].yData,expected.selected_fid.imag)
        self.assertIn('mathematically selected',self.dialog.legend.text())
        self.assertEqual(self.project,original)

    def test_discrete_signed_search_all_rows_and_winner_match_shared_api(self):
        self.dialog.tabs.setCurrentIndex(1);self.dialog.parameter.setCurrentIndex(0)
        self.dialog.values.setText('0, 90, 180, 270'); self.dialog.run_button.click()
        self.wait(lambda:not self.dialog.running)
        expected=optimize(self.project,[['events',0,'rotations',0,'angle_deg']],[0.,90.,180.,270.]).to_dict()
        self.assertEqual(self.dialog.result.to_dict(),expected)
        self.assertEqual(self.dialog.table.rowCount(),4)
        for row,entry in enumerate(expected['sweep']['rows']):
            for col,key in enumerate(('parameter','real','imag','magnitude')):self.assertEqual(float(self.dialog.table.item(row,col).text()),entry[key])
        self.assertIn('Winner index 1 (zero-based)',self.dialog.legend.text())
        np.testing.assert_array_equal(self.dialog.plot.listDataItems()[0].xData,[0,90,180,270])
        self.dialog.objective.setCurrentText('imag');self.assertIsNone(self.dialog.result)

    def test_empty_nonfinite_and_too_long_search_grids_do_not_launch(self):
        self.dialog.tabs.setCurrentIndex(1)
        for text in ('','nan','1,,2',','.join(['1']*65)):
            self.dialog.values.setText(text);self.dialog.run_button.click()
            self.assertFalse(self.dialog.running);self.assertIsNone(self.dialog.result)
            self.assertIn('INVALID_INPUT',self.dialog.status.text())

    def test_stale_results_cancel_and_close_do_not_deliver(self):
        actual=analyze_pathways(self.project,[{'after_event':'initial','orders':{'1H':0}}])
        for action in ('edit','cancel','close'):
            entered=threading.Event();release=threading.Event();cancel_seen=[]
            def delayed(*args,**kwargs):
                entered.set();release.wait(3);cancel_seen.append(kwargs['cancel']());return actual
            with patch('nmrnext.spinforge.explore_gui.analyze_pathways',side_effect=delayed):
                try:
                    self.dialog.show();self.dialog.run_button.click();self.wait(entered.is_set)
                    if action=='edit':self.dialog.order.setValue(1)
                    elif action=='cancel':self.dialog.cancel_button.click()
                    else:self.dialog.close()
                    release.set();self.wait(lambda:not self.dialog.running)
                finally:release.set()
            self.assertEqual(cancel_seen,[True]);self.assertIsNone(self.dialog.result)

    def test_worker_errors_are_visible_and_recoverable(self):
        with patch('nmrnext.spinforge.explore_gui.analyze_pathways',side_effect=ValueError('declared failure')):
            self.dialog.run_button.click();self.wait(lambda:not self.dialog.running)
        self.assertIn('declared failure',self.dialog.status.text());self.assertTrue(self.dialog.run_button.isEnabled())

    def test_unsupported_projects_refused_without_partial_ui(self):
        for project in (example_states_project(),example_project('cpmg-t2')):
            with self.assertRaisesRegex(ValueError,'closed 1D'):ExploreDialog(project)

    def test_main_hook_invalidation_and_open_error(self):
        window=SpinForgeWindow();window.show()
        try:
            window.explore_button.click();self.assertIsNotNone(window._explore_dialog)
            window.spin_table.item(0,2).setText('150')
            self.assertFalse(window._explore_dialog.run_button.isEnabled())
            window.undo();window.set_project(example_project('cpmg-t2'));window.explore_button.click()
            self.assertIn('closed 1D',window.status.text())
        finally:
            with patch.object(QtWidgets.QMessageBox,'question',return_value=QtWidgets.QMessageBox.StandardButton.Discard):window.close()
            window.deleteLater()

    def test_cpmg_exchange_examples_edit_save_open_preserve_dynamics(self):
        window=SpinForgeWindow()
        try:
            with tempfile.TemporaryDirectory() as folder:
                for name in ('cpmg-t2','cpmg-exchange','two-site-exchange'):
                    window.examples.setCurrentIndex(window.examples.findData(name));window._load_example()
                    dynamics=deepcopy(window.project['dynamics'])
                    self.assertIn('T1=0.7 s',window.model_note.text())
                    if 'exchange' in dynamics:self.assertIn('Initial populations A/B',window.model_note.text())
                    window.spin_table.item(0,2).setText('17');window.apply_system()
                    self.assertEqual(window.project['dynamics'],dynamics)
                    path=Path(folder)/(name+'.json');window.save_project(path)
                    saved=deepcopy(window.project);window.open_project(path);self.assertEqual(window.project,saved)
                previous=deepcopy(window.project)
                bad=Path(folder)/'bad.json';bad.write_text('{}')
                with self.assertRaises(Exception):window.open_project(bad)
                self.assertEqual(window.project,previous)
        finally:
            with patch.object(QtWidgets.QMessageBox,'question',return_value=QtWidgets.QMessageBox.StandardButton.Discard):window.close()
            window.deleteLater()

    def test_relaxation_editor_validates_seconds_and_preserves_exchange(self):
        project=example_project('cpmg-exchange');dialog=RelaxationDialog(project)
        try:
            dialog.table.item(0,2).setText('');dialog.apply();self.assertIsNone(dialog.validated)
            dialog.table.item(0,2).setText('0.5');dialog.table.item(0,3).setText('2')
            dialog.apply();self.assertIsNone(dialog.validated);self.assertIn('T2',dialog.error.text())
            dialog.table.item(0,3).setText('0.2');dialog.apply()
            self.assertEqual(dialog.validated['dynamics']['relaxation'][0],{'spin':'H','t1_s':.5,'t2_s':.2})
            self.assertEqual(dialog.validated['dynamics']['exchange'],project['dynamics']['exchange'])
            self.assertEqual(project['dynamics']['relaxation'][0]['t1_s'],.7)
        finally:dialog.close();dialog.deleteLater()


if __name__=='__main__':unittest.main()

"""Actual controls for signed reference comparison and Workbench views."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6 import QtCore,QtTest,QtWidgets
from nmrnext.gui import Workbench
from nmrnext.io import write_dataset
from nmrnext.model import Axis,Dataset
from nmrnext.spinforge.compare import compare_datasets
from nmrnext.spinforge.compare_gui import ComparisonDialog
from nmrnext.spinforge.gui import SpinForgeWindow


def spectrum(values,ndim=1):
    axes=[Axis('H',len(values),domain='frequency',unit='Hz',nucleus='1H',encoding='real',observation_mhz=600.,reference_ppm=4.7)]
    array=np.asarray(values,dtype=float)
    if ndim==2:
        axes.append(Axis('N',array.shape[1],domain='frequency',unit='Hz',nucleus='15N',encoding='real',observation_mhz=60.,reference_ppm=118.))
    return Dataset(array[None],axes)


class ComparisonGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self.workbench=Workbench()
        self.source=spectrum([1,-2,3,-4])
        self.dialog=ComparisonDialog(self.source,self.workbench)
        self.dialog.show();self.app.processEvents()
        self.directory=tempfile.TemporaryDirectory()
        self.path=Path(self.directory.name)/'reference.nmrh5'
        write_dataset(spectrum([.5,-1,2,-3]),self.path)

    def wait(self,predicate):
        until=time.monotonic()+8
        while not predicate() and time.monotonic()<until:self.app.processEvents();time.sleep(.002)
        self.app.processEvents();self.assertTrue(predicate(),self.dialog.status.text())

    def tearDown(self):
        self.dialog.cancel();self.wait(lambda:not self.dialog.running)
        self.dialog.close();self.workbench.close()
        self.dialog.deleteLater();self.workbench.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.Type.DeferredDelete)
        self.app.processEvents();self.directory.cleanup()

    def compare(self):
        self.dialog.select_reference(self.path)
        QtTest.QTest.mouseClick(self.dialog.compare_button,QtCore.Qt.MouseButton.LeftButton)
        self.wait(lambda:not self.dialog.running)
        self.assertIsNotNone(self.dialog.result,self.dialog.status.text())

    def test_reference_dialog_actual_paired_traces_residual_and_workbench(self):
        with patch.object(QtWidgets.QFileDialog,'getOpenFileName',return_value=(str(self.path),'')):
            self.dialog.open_button.click()
        self.assertEqual(self.dialog.reference_path,str(self.path))
        self.dialog.compare_button.click();self.wait(lambda:not self.dialog.running)
        result=self.dialog.result;self.assertIsNotNone(result)
        curves=self.dialog.plot.listDataItems();self.assertEqual(len(curves),3)
        np.testing.assert_array_equal(curves[2].yData,[.5,-1,1,-1])
        self.dialog.output_buttons[2].click()
        np.testing.assert_array_equal(self.workbench.source.data,result.residual.data)
        self.assertIn('raw signed',self.dialog.status.text().lower())

    def test_grid_error_visible_and_option_changes_clear_old_result(self):
        self.compare()
        self.dialog._rows[0][3].setChecked(True)
        self.assertIsNone(self.dialog.result)
        self.assertFalse(self.dialog.output_buttons[2].isEnabled())
        self.dialog.compare_button.click();self.wait(lambda:not self.dialog.running)
        self.assertIsNone(self.dialog.result)
        self.assertIn('SPINFORGE_COMPARE_GRID',self.dialog.status.text())

    def test_old_worker_delivery_is_rejected_after_controls_change(self):
        result=compare_datasets(self.source,spectrum([.5,-1,2,-3]))
        started=threading.Event();release=threading.Event()
        def paused(*args,**kwargs):started.set();release.wait(3);return result
        self.dialog.select_reference(self.path)
        with patch('nmrnext.spinforge.compare_gui.compare_reference_file',side_effect=paused):
            try:
                self.dialog.compare();self.wait(started.is_set)
                self.dialog.roundoff.setChecked(True)
                release.set();self.wait(lambda:not self.dialog.running)
            finally:release.set()
        self.assertIsNone(self.dialog.result)

    def test_simulation_change_disables_comparison_until_reopened(self):
        self.compare();self.dialog.invalidate_simulation()
        self.assertIsNone(self.dialog.result)
        self.assertFalse(self.dialog.open_button.isEnabled())
        self.assertFalse(self.dialog.compare_button.isEnabled())
        self.assertIn('edited or replaced',self.dialog.status.text())

    def test_complete_2d_views_use_existing_workbench_contours(self):
        self.dialog.close();self.dialog.deleteLater()
        source=spectrum([[1,-2],[3,-4]],ndim=2)
        reference=spectrum([[.5,-1],[2,-3]],ndim=2)
        self.dialog=ComparisonDialog(source,self.workbench);self.dialog.show()
        path=Path(self.directory.name)/'2d.nmrh5';write_dataset(reference,path)
        self.dialog.select_reference(path);self.dialog.compare();self.wait(lambda:not self.dialog.running)
        self.assertIsNotNone(self.dialog.result,self.dialog.status.text())
        self.assertFalse(self.dialog.plot.isVisible())
        for role in ('simulated','reference','residual'):
            self.dialog.show_in_workbench(role)
            np.testing.assert_array_equal(self.workbench.source.data,getattr(self.dialog.result,role).data)
            self.assertEqual(len(self.workbench.source.axes),2)

    def test_spinforge_entry_uses_spectrum_and_invalidates_on_edit(self):
        window=SpinForgeWindow(self.workbench);window.show()
        try:
            window.simulate();self.wait(lambda:not window.running)
            self.assertIsNotNone(window.result)
            window.compare_button.click();dialog=window._comparison_dialog
            self.assertIsNotNone(dialog)
            self.assertEqual(dialog.simulated.axes[0].domain,'frequency')
            window.spin_table.item(0,2).setText('150')
            self.assertFalse(dialog.compare_button.isEnabled())
            self.assertFalse(dialog.open_button.isEnabled())
        finally:
            with patch.object(QtWidgets.QMessageBox,'question',return_value=QtWidgets.QMessageBox.StandardButton.Discard):window.close()
            window.deleteLater()


if __name__=='__main__':unittest.main()

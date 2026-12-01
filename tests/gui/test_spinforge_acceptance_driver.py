"""Source-tree probe of the installed driver's real Qt workflow.

Installed wheel provenance is exercised by the consumer kit; this source probe
replaces only that origin guard. Product widgets and physics stay real.
"""
import importlib.util
import os
from pathlib import Path
import shutil
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


ROOT = Path(__file__).resolve().parents[2]


def driver_module():
    path = ROOT / "tools" / "spinforge_gui_acceptance.py"
    spec = importlib.util.spec_from_file_location("spinforge_gui_acceptance", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_real_offscreen_gui_workflow_source_probe(tmp_path):
    driver = driver_module()
    kit = tmp_path / "kit"
    (kit / "examples").mkdir(parents=True)
    for name in ("inept-hn.json", "hsqc-states.json"):
        shutil.copyfile(ROOT / "examples" / "spinforge" / name, kit / "examples" / name)
    output = tmp_path / "report"
    output.mkdir()
    from nmrnext import __version__
    record = {"version": __version__, "_kit_root": str(kit),
              "examples": {"inept_project": "examples/inept-hn.json",
                           "states_project": "examples/hsqc-states.json"},
              "_installed": {"prefix": os.sys.prefix, "package_path": str(ROOT / "src" / "nmrnext")}}
    # The checkout is not installed as a distribution. Only packaging checks
    # and the installed-Linux X11 admission check are bypassed; all Qt widgets,
    # project events and numerical assertions remain real. Installed kit CI
    # separately exercises the unchanged production xcb guard on actual X11.
    original_require = driver.require
    def source_require(condition, message):
        if message == 'Ubuntu acceptance requires an actual X11 xcb display':
            from PySide6.QtWidgets import QApplication
            assert QApplication.instance().platformName() == 'offscreen'
            return
        original_require(condition, message)
    with patch.object(driver, "_assert_import_origins", return_value={"source_probe": True}), \
         patch("importlib.metadata.version", return_value=__version__), \
         patch.object(driver, 'require', side_effect=source_require):
        report, app, workbench, forge = driver.exercise_gui(record, output)
    try:
        assert report["automated_status"] == "passed"
        assert report["manual_feedback"]["status"] == "pending"
        assert report["checks"]["hn_simulation_inspection"]["max_abs_fid_error"] < 3e-12
        assert report["checks"]["hsqc_raw_inspection"]["shape"] == [4, 64, 256]
        assert report["checks"]["hsqc_workbench_contours"]["peak_bins"] == [16, 144]
        assert report["checks"]["hsqc_workbench_contours"]["fft_backend"] == ["numpy", "numpy"]
        assert (output / "hsqc-spectrum.nmrh5").is_file()
        # Exercise ordinary project opening after the automated HSQC handoff,
        # just as the kit-local manual exercise instructs.
        forge.open_project(kit/'examples/inept-hn.json')
        assert forge.project['name'] == 'inept-hn'
        forge.open_project(kit/'examples/hsqc-states.json')
        assert forge.project['indirect']['encoding'] == 'states'
    finally:
        forge.cancel()
        forge.close()
        workbench.close()
        app.processEvents()

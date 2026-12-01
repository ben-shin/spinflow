"""Installed-wheel SpinForge GUI gate; human feedback always remains pending.

Run from an extracted consumer kit with the installed interpreter:
  python -I -B KIT/spinforge_gui_acceptance.py --manifest KIT/manifest.json --output NEW_DIR
Add --interactive to keep the real windows open for a researcher afterward.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
import time
import traceback

sys.dont_write_bytecode = True


class AcceptanceError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise AcceptanceError(message)


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _load_support():
    """-I excludes checkout paths; load only the adjacent verified kit helper."""
    path = Path(__file__).resolve().with_name("spinforge_test_support.py")
    require(path.is_file(), "The kit integrity helper is missing")
    spec = importlib.util.spec_from_file_location("spinforge_test_support", path)
    require(spec is not None and spec.loader is not None, "Cannot load kit helper")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def new_output(path, kit_root):
    """Create one new report directory, disjoint from the extracted kit."""
    root = Path(kit_root).resolve(strict=True)
    target = Path(path).absolute()
    parent = target.parent.resolve(strict=True)
    require(parent.is_dir() and not target.exists(), "Report directory must be new")
    target = parent / target.name
    require(not target.is_relative_to(root) and not root.is_relative_to(target),
            "Report directory must be outside the test kit")
    target.mkdir(mode=0o700)
    return target


def _write_json_new(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def _assert_import_origins(record, package_path):
    """Check every imported product module against installed wheel bytes."""
    package_path = Path(package_path).resolve(strict=True)
    prefix = Path(record["_installed"]["prefix"]).resolve(strict=True)
    pins = record["production_members"]
    result = {}
    for name, module in sorted(sys.modules.items()):
        if name != "nmrnext" and not name.startswith("nmrnext."):
            continue
        origin = getattr(module, "__file__", None)
        if origin is None:
            continue
        path = Path(origin).resolve(strict=True)
        require(path.is_relative_to(package_path) and path.is_relative_to(prefix),
                f"Product module escaped the installed package: {name}")
        member = "nmrnext/" + path.relative_to(package_path).as_posix()
        require(member in pins and sha256(path) == pins[member],
                f"Imported product module differs from the verified wheel: {name}")
        result[name] = {"member": member, "sha256": pins[member]}
    require("nmrnext.gui" in result and "nmrnext.spinforge.gui" in result and
            "nmrnext.spinforge.states" in result and "nmrnext._native" in result,
            "GUI, States and native modules were not all imported from the wheel")
    return result


def _qt_wait(app, predicate, label, seconds=30):
    from PySide6 import QtTest
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return
        QtTest.QTest.qWait(20)
    app.processEvents()
    require(predicate(), f"Timed out waiting for {label}")


def _click(button):
    from PySide6 import QtCore, QtTest
    require(button is not None and button.isEnabled(), "Expected enabled GUI control")
    button.window().raise_()
    button.window().activateWindow()
    QtTest.QTest.qWait(20)
    QtTest.QTest.mouseClick(button, QtCore.Qt.MouseButton.LeftButton)


def _button_by_text(parent, text):
    from PySide6 import QtWidgets
    buttons = [b for b in parent.findChildren(QtWidgets.QPushButton) if b.text() == text]
    require(len(buttons) == 1, f"Expected one GUI button labelled {text!r}")
    return buttons[0]


def _save_dataset_roundtrip(dataset, path):
    import numpy as np
    from nmrnext.io import read_dataset, write_dataset
    write_dataset(dataset, path, format="native")
    reopened = read_dataset(path, format="native")
    require(np.array_equal(reopened.data, dataset.data), "Native readback changed samples")
    require(reopened.to_metadata() == dataset.to_metadata(),
            "Native readback changed complete metadata or provenance")
    return {"file": Path(path).name, "sha256": sha256(path),
            "shape": list(reopened.data.shape), "complex_axes": list(reopened.complex_axes),
            "complete_samples_and_metadata_equal": True}


def _capture_screen(app, window, output, name):
    """Record pixels on actual X11; no pixel matching or screenshot oracle."""
    screen = app.primaryScreen()
    require(screen is not None, "No Qt display screen")
    window.activateWindow()
    _qt_wait(app, lambda: window.isActiveWindow() and window.windowHandle() is not None
             and window.windowHandle().isExposed(), f"visible {name}", 10)
    app.processEvents()
    pixmap = screen.grabWindow(0)
    require(not pixmap.isNull(), "X11 screenshot capture failed")
    path = output / (name + ".png")
    require(pixmap.save(str(path), "PNG"), "Could not save X11 screenshot")
    return {"file": path.name, "sha256": sha256(path),
            "screen": list(screen.geometry().getRect()),
            "window_frame": list(window.frameGeometry().getRect()),
            "device_pixel_ratio": pixmap.devicePixelRatio()}


def exercise_gui(record, output, *, interactive=False):
    """Operate installed Workbench/SpinForge widgets and assert real results."""
    import importlib.metadata
    import numpy as np
    from PySide6 import QtCore, QtWidgets
    import PySide6
    import nmrnext
    from nmrnext.analysis import dataset_digest
    from nmrnext.gui import Workbench

    prefix = Path(record["_installed"]["prefix"]).resolve(strict=True)
    for module in (QtCore, QtWidgets, PySide6):
        origin = Path(module.__file__).resolve(strict=True)
        require(origin.is_relative_to(prefix), "Qt was not loaded from the installed prefix")
    require(importlib.metadata.version("spinflow") == nmrnext.__version__ ==
            record["version"], "Installed distribution version changed")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setApplicationName("SpinFlow")
    app.setStyle("Fusion")
    qt_platform = app.platformName()
    if platform.system() == "Linux":
        require(qt_platform == "xcb", "Ubuntu acceptance requires an actual X11 xcb display")
    if interactive:
        require(qt_platform != "offscreen", "Interactive mode requires a visible desktop")
    report = {"qt": {"version": QtCore.qVersion(), "binding": PySide6.__version__,
                     "platform": qt_platform}, "checks": {}, "screenshots": [],
              "manual_feedback": {"status": "pending", "operator": None,
                                  "usability_notes": None, "acceptance_decision": None}}
    root = Path(record["_kit_root"])
    inept_path = root / record["examples"]["inept_project"]
    states_path = root / record["examples"]["states_project"]
    win = None
    forge = None
    try:
        win = Workbench()
        win.show()
        app.processEvents()
        _click(win.spinforge_button)
        _qt_wait(app, lambda: win._spinforge is not None and
                 win._spinforge.isVisible(), "Workbench → SpinForge", 10)
        forge = win._spinforge
        require(forge.workbench is win, "SpinForge did not retain Workbench handoff identity")
        report["checks"]["workbench_entry"] = True

        # Project loading is the real GUI's file-open method, using the kit's
        # hash-verified JSON. No fixture data or widget method is mocked.
        forge.open_project(inept_path)
        require(forge._path == inept_path and forge.project["spins"][1]["offset_hz"] == -125,
                "H–N kit project did not open intact")
        original_digest = hashlib.sha256(inept_path.read_bytes()).hexdigest()
        forge.spin_table.item(1, 2).setText("-100")
        require(forge._draft_dirty and not forge.simulate_button.isEnabled(),
                "Scientific edit did not enter pending GUI state")
        apply = _button_by_text(forge, "Apply system changes")
        system_scroll = forge.editor_tabs.widget(0)
        if isinstance(system_scroll, QtWidgets.QScrollArea):
            system_scroll.ensureWidgetVisible(apply)
        _click(apply)
        require(not forge._draft_dirty and forge.project["spins"][1]["offset_hz"] == -100,
                "GUI did not apply the edited 15N offset")
        edited_path = output / "inept-edited.json"
        forge.save_project(edited_path)
        report["checks"]["hn_project_edit"] = {
            "kit_project_sha256": original_digest, "saved_project": edited_path.name,
            "saved_project_sha256": sha256(edited_path),
            "edit": "15N signed offset -125 → -100 Hz through spin table and Apply"}

        _click(forge.simulate_button)
        _qt_wait(app, lambda: not forge.running and forge.result is not None,
                 "edited H–N simulation", 30)
        result = forge.result
        t = np.arange(len(result.fid), dtype=np.float64) * forge.project["acquisition"]["dwell_s"]
        expected = np.exp(-2j * np.pi * 100 * t)
        error = float(np.max(np.abs(result.fid - expected)))
        require(error <= 3e-12 and abs(result.fid[0] - 1) <= 3e-12,
                "GUI H–N FID differs in signed phase/amplitude from the predeclared control")
        forge.select_event(4)
        forge.predict.setChecked(True)
        forge.prediction.setPlainText("Automated prediction: H-to-N transfer yields N coherence.")
        require("Write a prediction" in forge.inspection.toPlainText(),
                "Prediction was revealed before the GUI reveal action")
        _click(forge.reveal_button)
        inspection = forge.inspection.toPlainText()
        require("BEFORE" in inspection and "AFTER" in inspection and
                "Coherence orders" in inspection and forge.prediction.toPlainText(),
                "GUI predict/reveal/inspection did not show actual states")
        report["checks"]["hn_simulation_inspection"] = {
            "max_abs_fid_error": error, "fid0_real": float(result.fid[0].real),
            "fid0_imag": float(result.fid[0].imag),
            "inspection_event_id": forge.project["events"][4]["id"],
            "prediction_visible_before_reveal": False,
            "revealed_product_operators": True}
        if qt_platform == "xcb":
            report["screenshots"].append(_capture_screen(app, forge, output, "hn-inspection"))

        forge.view.setCurrentIndex(0)
        fid_dataset = forge._shown_dataset()
        require(fid_dataset.data.shape == (2, len(result.fid)), "GUI FID lost a quadrature")
        np.testing.assert_allclose(fid_dataset.data[0] + 1j * fid_dataset.data[1],
                                   expected, atol=3e-12, rtol=3e-12)
        report["checks"]["hn_native_roundtrip"] = _save_dataset_roundtrip(
            fid_dataset, output / "hn-fid.nmrh5")
        _click(forge.send_button)
        require(win.source is fid_dataset and win.source.complex_axes == ("t",),
                "Workbench did not receive the actual complete H–N FID object")
        report["checks"]["hn_workbench_handoff"] = {
            "same_dataset_object": True, "numeric_digest": dataset_digest(win.source)}
        forge.view.setCurrentIndex(1)
        _click(forge.send_button)
        require(win.source is forge._spectrum_dataset and
                win.source.axes[0].domain == "frequency", "Workbench did not receive the 1D FFT")

        forge.open_project(states_path)
        require(forge._path == states_path and "indirect" in forge.project,
                "Kit States project did not open as a 2D experiment")
        require(forge.project["spins"][1]["offset_hz"] == -125 and
                forge.project["couplings"][0]["j_hz"] == 90,
                "Frozen States fixture parameters changed")
        _click(forge.simulate_button)
        _qt_wait(app, lambda: not forge.running and forge.result is not None,
                 "64 × 256 States simulation", 60)
        states_result = forge.result
        require(states_result.provenance["ideal_hsqc_profile"] is True,
                "GUI did not run the frozen qualified ideal HSQC profile")
        raw = states_result.data
        require(raw.shape == (4, 64, 256), "GUI States result lost a component or increment")
        t1 = np.arange(64, dtype=np.float64) * 0.002
        t2 = np.arange(256, dtype=np.float64) * 0.0005
        direct = np.exp(2j * np.pi * 125 * t2)[None, :]
        c = np.cos(2 * np.pi * -125 * t1)[:, None] * direct
        s = np.sin(2 * np.pi * -125 * t1)[:, None] * direct
        errors = {name: float(np.max(np.abs(actual - oracle)))
                  for name, actual, oracle in zip(
                      ("RR", "IR", "RI", "II"), raw,
                      (c.real, s.real, c.imag, s.imag))}
        require(all(value <= 3e-12 for value in errors.values()),
                "GUI four-channel States result failed signed closed-form checks")
        forge.select_event(10)
        forge.increment.setValue(1)
        forge.quadrature.setCurrentText("S")
        forge.scan.setCurrentText("B")
        forge.predict.setChecked(True)
        forge.prediction.setPlainText("Automated prediction: selected N longitudinal term survives scan B.")
        require("Write a prediction" in forge.inspection.toPlainText() or
                "Write a prediction" in forge.status.text(),
                "States prediction gate was not visible")
        _click(forge.reveal_button)
        _qt_wait(app, lambda: not forge.running and
                 forge._inspection_cache is not None and
                 forge._inspection_cache[0] == (10, 1, "S", 1),
                 "selected t1/S/B physical inspection", 20)
        require("Physical trajectory: t1 index 1, S readback, scan B" in
                forge.inspection.toPlainText() and "BEFORE" in forge.inspection.toPlainText()
                and "AFTER" in forge.inspection.toPlainText(),
                "Selected States inspection did not show the physical trajectory")
        report["checks"]["hsqc_raw_inspection"] = {
            "kit_project_sha256": sha256(states_path), "shape": list(raw.shape),
            "max_abs_error_by_component": errors, "selected_inspection":
            {"increment": 1, "quadrature": "S", "scan": "B",
             "event_id": forge.project["events"][10]["id"]}}

        forge.view.setCurrentIndex(0)
        raw_dataset = forge._shown_dataset()
        require(raw_dataset.complex_axes == ("N", "H") and
                raw_dataset.data.shape == raw.shape and
                np.array_equal(raw_dataset.data, raw),
                "GUI native bridge changed States component order or values")
        report["checks"]["hsqc_raw_native_roundtrip"] = _save_dataset_roundtrip(
            raw_dataset, output / "hsqc-raw.nmrh5")
        forge.view.setCurrentIndex(1)
        spectrum = forge._shown_dataset()
        require(spectrum.complex_axes == ("N", "H") and
                [axis.domain for axis in spectrum.axes] == ["frequency", "frequency"],
                "GUI did not run both native processing axes")
        fft_history = [entry for entry in spectrum.provenance
                       if entry.get("operation", {}).get("op") == "fft"]
        require([entry["operation"]["axis"] for entry in fft_history] == ["H", "N"]
                and all(entry.get("backend", {}).get("name") == "numpy"
                        for entry in fft_history),
                "GUI spectrum did not record its supported two-axis FFT policy")
        peak = (16, 144)
        delta = np.zeros_like(spectrum.data)
        delta[(0, *peak)] = 16384.
        fft_error = float(np.max(np.abs(spectrum.data - delta)))
        require(fft_error <= 16384 * 2e-11 and
                abs(spectrum.data[0, *peak] - 16384) <= 16384 * 2e-11,
                "GUI two-axis FFT failed the frozen signed peak check")
        require(abs(spectrum.coordinates("N")[16] + 125) < 1e-10 and
                abs(spectrum.coordinates("H")[144] - 125) < 1e-10,
                "HSQC peak coordinates changed")
        report["checks"]["hsqc_processed_native_roundtrip"] = _save_dataset_roundtrip(
            spectrum, output / "hsqc-spectrum.nmrh5")
        _click(forge.send_button)
        require(win.source is spectrum and win.source.complex_axes == ("N", "H"),
                "Workbench did not receive the complete four-channel spectrum")
        contour_index = win.plot_mode_combo.findData("contours")
        require(contour_index >= 0, "Workbench has no contour mode")
        win.plot_mode_combo.setCurrentIndex(contour_index)
        _qt_wait(app, lambda: win._viewport_frame is not None and
                 win._viewport_pending is None and len(win._viewport_contours) > 0,
                 "actual Workbench HSQC contours", 20)
        require(win.component_combo.currentData() == 0 and
                win._viewport_frame.values.size > 0,
                "Workbench contour display changed component or has no source values")
        report["checks"]["hsqc_workbench_contours"] = {
            "same_dataset_object": True, "component": win.component_combo.currentData(),
            "contour_item_count": len(win._viewport_contours),
            "peak_bins": list(peak), "peak_hz": [-125.0, 125.0],
            "peak_amplitude": float(spectrum.data[0, *peak]),
            "max_abs_fft_error": fft_error,
            "fft_backend": [entry["backend"]["name"] for entry in fft_history],
            "fft_axes": [entry["operation"]["axis"] for entry in fft_history],
            "numeric_digest": dataset_digest(win.source)}
        with (output / "hsqc-peak.csv").open("x", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["axis_N_bin", "axis_H_bin", "N_Hz", "H_Hz", "RR", "IR", "RI", "II"])
            writer.writerow([*peak, -125.0, 125.0,
                             *(float(value) for value in spectrum.data[:, *peak])])
        if qt_platform == "xcb":
            report["screenshots"].append(_capture_screen(app, win, output, "hsqc-contours"))
        report["artifacts"] = [
            {"file": name, "sha256": sha256(output / name)}
            for name in ("inept-edited.json", "hn-fid.nmrh5", "hsqc-raw.nmrh5",
                         "hsqc-spectrum.nmrh5", "hsqc-peak.csv")]
        report["installed_imports"] = _assert_import_origins(
            record, record["_installed"]["package_path"])
        report["display_qualified"] = qt_platform == "xcb"
        report["automated_status"] = "passed"
        if interactive:
            report["interactive_note"] = "Automated checks passed. Windows remain open for the researcher; manual feedback is pending."
            return report, app, win, forge
        return report, app, win, forge
    except Exception:
        if forge is not None:
            forge.cancel()
            try:
                _qt_wait(app, lambda: not forge.running, "cancelled SpinForge cleanup", 10)
            except Exception:
                pass
            forge.hide()
            forge.deleteLater()
        if win is not None:
            win.hide()
            win.deleteLater()
        app.processEvents()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args(argv)
    require(sys.flags.isolated == 1, "Run the installed interpreter with -I")
    support = _load_support()
    record = support.verify_installed(args.manifest)
    output = new_output(args.output, record["_kit_root"])
    os.chdir(output)
    report = {"schema_version": "1", "kind": "spinforge_installed_gui_acceptance",
              "recorded_utc": datetime.now(timezone.utc).isoformat(),
              "source_commit": record["source_commit"],
              "source_tree": record["source_tree"],
              "wheel_sha256": record["wheel"]["sha256"],
              "installed": record["_installed"],
              "platform": platform.platform(), "interactive": args.interactive,
              "manual_feedback": {"status": "pending"}, "automated_status": "failed"}
    app = win = forge = None
    try:
        checks, app, win, forge = exercise_gui(record, output, interactive=args.interactive)
        report.update(checks)
        _write_json_new(output / "gui-report.json", report)
        if args.interactive:
            win.show()
            forge.show()
            return app.exec()
        return 0
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc),
                           "traceback": traceback.format_exc(limit=12)}
        _write_json_new(output / "gui-report.json", report)
        print(f"SpinForge installed GUI acceptance failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if app is not None and not args.interactive:
            if forge is not None:
                forge.cancel()
                _qt_wait(app, lambda: not forge.running, "SpinForge worker cleanup", 10)
                forge.close()
                forge.deleteLater()
            if win is not None:
                win.close()
                win.deleteLater()
            app.processEvents()


if __name__ == "__main__":
    raise SystemExit(main())

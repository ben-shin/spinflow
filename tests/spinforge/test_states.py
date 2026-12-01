"""Prospectively frozen signed States oracle, evaluated against physical scans."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from nmrnext.errors import NMRNextError
from nmrnext.io import read_dataset, write_dataset
from nmrnext.spinforge.engine import simulate
from nmrnext.spinforge.states import (
    _row_project, example_states_project, inspect_states, load_states_project,
    save_states_project, simulate_states, states_dataset, states_spectrum,
    validate_states_project,
)


FIXTURE = Path(__file__).parent / "fixtures" / "hsqc-states-conditional-v1.json"
SHA256 = "20208e16a1a7cf2b7e3c677edbcfa56839803683610bf9ce32a85cc4edf41309"
RAW_ATOL = 3e-12
FFT_RTOL = 2e-11


def independent_expected(points1, dwell1, points2, dwell2, f1, f2):
    """Closed-form sampled coherence, independent of simulator event builders."""
    t1 = np.arange(points1, dtype=float) * dwell1
    t2 = np.arange(points2, dtype=float) * dwell2
    direct = np.exp(2j * np.pi * f2 * t2)[None, :]
    return (np.cos(2 * np.pi * f1 * t1)[:, None] * direct,
            np.sin(2 * np.pi * f1 * t1)[:, None] * direct)


class StatesHSQCTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = example_states_project()
        cls.result = simulate_states(cls.project)

    def test_frozen_fixture_and_declared_pulse_train(self):
        self.assertEqual(hashlib.sha256(FIXTURE.read_bytes()).hexdigest(), SHA256)
        fixture = json.loads(FIXTURE.read_text())
        p = self.project
        self.assertEqual(fixture["parameters"]["N_offset_hz"], p["spins"][1]["offset_hz"])
        self.assertEqual(fixture["parameters"]["J_hz"], p["couplings"][0]["j_hz"])
        self.assertEqual(fixture["parameters"]["n1"], p["indirect"]["points"])
        self.assertEqual(fixture["parameters"]["n2"], p["acquisition"]["points"])
        self.assertEqual([event["id"] for event in p["events"]][5:11],
                         ["evolve-a", "evolve-refocus-h", "evolve-b",
                          "readback-n", "select-first-n", "select-second-n"])
        row = _row_project(p, 3, "S")
        self.assertEqual([row["events"][i]["duration_s"] for i in (5, 7)],
                         [3 * .002 / 2] * 2)
        self.assertEqual([c["phase_offsets_deg"]["readback-n"]["N"]
                          for c in row["phase_cycle"]], [90, 90])
        self.assertEqual(row["phase_cycle"][1]["phase_offsets_deg"]
                         ["select-second-n"]["N"], 90)

    def test_four_raw_signed_channels_against_closed_form(self):
        p, r = self.project, self.result
        c, s = independent_expected(64, .002, 256, .0005, -125, 125)
        self.assertEqual(r.data.shape, (4, 64, 256))
        self.assertEqual(r.data.dtype, np.float64)
        for actual, expected in zip(r.data, (c.real, s.real, c.imag, s.imag)):
            np.testing.assert_allclose(actual, expected, atol=RAW_ATOL, rtol=RAW_ATOL)
        self.assertEqual(r.provenance["component_order"],
                         ["RR=ReC", "IR=ReS", "RI=ImC", "II=ImS"])
        self.assertFalse(r.data.flags.writeable)

    def test_two_selection_scans_are_physical_and_cancel_transverse_terms(self):
        z = np.diag([0.5, -0.5])
        selected_basis = 2 * np.kron(z, z)
        for j in (90., -90.):
            p = example_states_project(j_hz=j)
            for quadrature, trig in (("C", np.cos), ("S", np.sin)):
                for increment in (0, 1, 3):
                    row = _row_project(p, increment, quadrature)
                    r = simulate(row)
                    a, b = r.trajectory_states[:, 0, 11]
                    expected = -np.sign(j) * trig(2 * np.pi * -125 * increment * .002) * selected_basis
                    np.testing.assert_allclose((a + b) / 2, expected,
                                               atol=2e-12, rtol=2e-12)
                    self.assertEqual(len(row["phase_cycle"]), 2)
                    self.assertEqual([scan["receiver_phase_deg"]
                                      for scan in row["phase_cycle"]], [0., 0.])
                    self.assertAlmostEqual(r.fid[0].real,
                                           trig(2 * np.pi * -125 * increment * .002),
                                           delta=RAW_ATOL)
        inspection = inspect_states(self.result, 1, "S", 1, 11)
        self.assertEqual(inspection["event_id"], "select-second-n")
        self.assertIn("Individual coherent", inspection["state_scope"])

    def test_native_and_numpy_two_axis_fft_exact_bins(self):
        fixture = json.loads(FIXTURE.read_text())
        peak = tuple(fixture["native_bridge"]["expected_peak_bin"])
        for backend in ("numpy", "native"):
            spectrum = states_spectrum(self.result, backend=backend)
            self.assertEqual(spectrum.data.shape, (4, 64, 256))
            self.assertEqual(spectrum.complex_axes, ("N", "H"))
            self.assertEqual(tuple(a.domain for a in spectrum.axes),
                             ("frequency", "frequency"))
            self.assertEqual(tuple(round(spectrum.coordinates(a.id)[i], 12)
                                   for a, i in zip(spectrum.axes, peak)),
                             (-125., 125.))
            expected = np.zeros_like(spectrum.data)
            expected[(0, *peak)] = 16384.
            np.testing.assert_allclose(spectrum.data, expected,
                                       atol=16384 * FFT_RTOL, rtol=FFT_RTOL)
            self.assertEqual(set(map(tuple, np.argwhere(abs(spectrum.data[0]) > 1e-7))),
                             {peak})

    def test_signed_j_and_off_grid_raw_trajectories(self):
        for j, f1, f2 in ((-90., -123.4, 127.25), (90., -125., 125.)):
            p = example_states_project(j_hz=j, n_offset_hz=f1,
                                       h_offset_hz=f2, points1=7, points2=11)
            r = simulate_states(p)
            c, s = independent_expected(7, .002, 11, .0005, f1, f2)
            for actual, expected in zip(r.data, (c.real, s.real, c.imag, s.imag)):
                np.testing.assert_allclose(actual, expected, atol=RAW_ATOL,
                                           rtol=RAW_ATOL)

    def test_user_editable_transfer_changes_physics_without_ideal_claim(self):
        baseline = example_states_project(points1=8, points2=16)
        original = simulate_states(baseline)
        self.assertTrue(original.provenance["ideal_hsqc_profile"])
        mistimed = deepcopy(baseline)
        mistimed["events"][1]["duration_s"] = 0.0
        mistimed["events"][3]["duration_s"] = 0.0
        changed = simulate_states(mistimed)
        self.assertFalse(changed.provenance["ideal_hsqc_profile"])
        self.assertIn("user-defined", changed.provenance["scope"])
        self.assertGreater(np.max(abs(original.data)), 0.9)
        self.assertLess(np.max(abs(changed.data)), 3e-12)
        edited_pulse = deepcopy(baseline)
        edited_pulse["events"][0]["rotations"][0]["angle_deg"] = 80.0
        self.assertFalse(simulate_states(edited_pulse).provenance["ideal_hsqc_profile"])
        extra_event = deepcopy(baseline)
        extra_event["events"].insert(1, {"id": "user-delay", "kind": "delay",
                                         "duration_s": 0.001})
        self.assertFalse(simulate_states(extra_event).provenance["ideal_hsqc_profile"])

    def test_strict_schema_resource_cancel_and_roundtrip(self):
        p = example_states_project(points1=4, points2=8)
        with tempfile.TemporaryDirectory() as temp:
            project_path = Path(temp) / "states.json"
            save_states_project(p, project_path)
            self.assertEqual(load_states_project(project_path), p)
            with self.assertRaises(NMRNextError) as context:
                save_states_project(p, project_path)
            self.assertEqual(context.exception.code, "OUTPUT_EXISTS")
            project_path.write_text('{"schema_version":"1","schema_version":"1"}')
            with self.assertRaises(NMRNextError):
                load_states_project(project_path)
        for mutate in (
                lambda q: q["indirect"].update(encoding="TPPI"),
                lambda q: q["indirect"].update(points=300),
                lambda q: q["events"][8]["rotations"][0].update(phase_deg=10),
                lambda q: q["phase_cycle"].append(q["phase_cycle"][0]),
                lambda q: q["indirect"].update(extra=True)):
            q = deepcopy(p)
            mutate(q)
            with self.assertRaises(NMRNextError):
                validate_states_project(q)
        with self.assertRaises(NMRNextError) as context:
            validate_states_project(p, max_work=1000)
        self.assertEqual(context.exception.code, "SPINFORGE_RESOURCE_LIMIT")
        count = []
        def progress(record):
            count.append(record["completed"])
        def cancel():
            return len(count) >= 2
        with self.assertRaises(NMRNextError) as context:
            simulate_states(p, progress=progress, cancel=cancel)
        self.assertEqual(context.exception.code, "SIMULATION_CANCELLED")
        self.assertEqual(count, [1, 2])

    def test_native_hdf5_preserves_all_components_and_provenance(self):
        dataset = states_dataset(self.result)
        self.assertEqual(dataset.complex_axes, ("N", "H"))
        self.assertEqual(dataset.axes[0].encoding, "states")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "states.h5"
            write_dataset(dataset, path, format="native")
            reopened = read_dataset(path, format="native")
            self.assertEqual(reopened.complex_axes, ("N", "H"))
            self.assertEqual(reopened.metadata["spinforge_states"]["component_order"],
                             ["RR=ReC", "IR=ReS", "RI=ImC", "II=ImS"])
            np.testing.assert_array_equal(reopened.data, dataset.data)

    def test_ppm_only_from_explicit_isotope_references(self):
        raw = states_dataset(self.result)
        with self.assertRaises(NMRNextError):
            raw.coordinates("N", "ppm")
        p = example_states_project(points1=4, points2=8)
        p["references"] = {
            "1H": {"observation_mhz": 500., "carrier_ppm": 4.7},
            "15N": {"observation_mhz": 50., "carrier_ppm": 120.},
        }
        p["spins"][1].pop("offset_hz")
        p["spins"][1]["shift_ppm"] = 117.5
        result = simulate_states(p)
        self.assertTrue(result.provenance["ideal_hsqc_profile"])
        self.assertEqual(result.project["spins"][1]["offset_hz"], -125.)
        spectrum = states_spectrum(result)
        self.assertAlmostEqual(spectrum.coordinates("N", "ppm")[1], 117.5)
        self.assertAlmostEqual(spectrum.coordinates("H", "ppm")[4], 4.7)

    def test_public_result_bridge_rejects_forged_shape_and_provenance(self):
        for forged in (
                replace(self.result, _shape=(4, 64, 255)),
                replace(self.result, _provenance_json='{"implementation":"fake"}'),
                replace(self.result, _project_json='{"indirect":{}}')):
            with self.assertRaises(NMRNextError):
                states_dataset(forged)
        with self.assertRaises(NMRNextError) as context:
            inspect_states(self.result, 0, "C", 0, 11, cancel=lambda: True)
        self.assertEqual(context.exception.code, "SIMULATION_CANCELLED")


if __name__ == "__main__":
    unittest.main()

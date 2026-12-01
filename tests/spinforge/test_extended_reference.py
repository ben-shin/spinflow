"""Prospectively frozen extra-model controls; no expected simulator snapshots."""
import hashlib
import json
from pathlib import Path
import unittest

import numpy as np

from nmrnext.spinforge.engine import simulate


X = np.array([[0, 1], [1, 0]], dtype=complex) / 2
Y = np.array([[0, -1j], [1j, 0]], dtype=complex) / 2
Z = np.diag([.5, -.5]).astype(complex)
E = np.eye(2, dtype=complex)
GAMMA = {"1H": 267522128., "15N": -27126180.4}


def project(initial="z", isotope="1H", offset=0.):
    return {"schema_version": "1", "kind": "spinforge_project", "name": "independent extra-model oracle",
            "spins": [{"id": "I", "isotope": isotope, "offset_hz": offset}],
            "couplings": [], "initial": [{"coefficient": 1., "operators": {"I": initial}}],
            "events": [], "acquisition": {"spin": "I", "points": 256, "dwell_s": .0005,
                                         "receiver_phase_deg": 0., "decouple": []}}


def check(actual, expected, fid=False):
    tolerance = 3e-12 if fid else 2e-12
    np.testing.assert_allclose(actual, expected, atol=tolerance, rtol=tolerance)


class ExtendedAnalyticalReferenceTests(unittest.TestCase):
    def test_frozen_protocol_repository_copies(self):
        fixtures = Path(__file__).parent / "fixtures"
        for filename, expected in [
                ("analytic-v1.json", "321f2e5d8dfde98f1dea476bf0e5ea6461c0e29f2d5d814d1c877368026bdde8"),
                ("analytic-supplement-v1.json", "432b56ddb415da4d8bff94033db6ad6fb5a3b9180ad82ad4fca604dbc646e863")]:
            self.assertEqual(hashlib.sha256((fixtures / filename).read_bytes()).hexdigest(), expected)

    def test_finite_rectangular_and_equal_area_shaped_rf(self):
        p = project(offset=150.)
        p["events"] = [{"id": "detuned", "kind": "irradiation", "duration_s": .001,
                        "channels": [{"spin": "I", "nutation_hz": 200., "phase_deg": 0.}]}]
        result = simulate(p)
        # Rodrigues rotation around (0.8,0,0.6) through pi/2.
        check(result.event_states[-1], .48 * X - .8 * Y + .36 * Z)
        self.assertAlmostEqual(result.event_times_s[-1], .001, places=15)
        p = project()
        p["events"] = [{"id": "area", "kind": "shaped", "segments": [
            {"duration_s": .0005, "channels": [{"spin": "I", "nutation_hz": nu, "phase_deg": 0.}]}
            for nu in [100., 200., -50., 250.]]}]
        result = simulate(p)
        check(result.event_states[-1], -Y)
        self.assertAlmostEqual(result.event_times_s[-1], .002, places=15)
        p = project(offset=150.)
        p["events"] = [{"id": "zero_rf", "kind": "irradiation", "duration_s": .001,
                        "channels": [{"spin": "I", "nutation_hz": 0., "phase_deg": 0.}]}]
        check(simulate(p).event_states[-1], Z)

    def test_isotropic_swap_and_total_longitudinal_invariance(self):
        for j in [100., -100.]:
            p = project()
            p["spins"].append({"id": "S", "isotope": "13C", "offset_hz": 0.})
            p["couplings"] = [{"spins": ["I", "S"], "j_hz": j, "model": "isotropic"}]
            p["events"] = [{"id": "swap", "kind": "delay", "duration_s": .005}]
            check(simulate(p).event_states[-1], np.kron(E, Z))
            p["couplings"][0]["model"] = "weak"
            check(simulate(p).event_states[-1], np.kron(Z, E))
            p["couplings"][0]["model"] = "isotropic"
            p["initial"].append({"coefficient": 1., "operators": {"S": "z"}})
            p["events"] = [{"id": "invariant", "kind": "delay", "duration_s": .0017}]
            check(simulate(p).event_states[-1], np.kron(Z, E) + np.kron(E, Z))

    def test_gradients_signed_gamma_persistent_positions_and_ensemble(self):
        positions = [-.0002, .0001, .0003]
        weights = [.2, .3, .5]
        for isotope in ["1H", "15N"]:
            p = project(initial="x", isotope=isotope)
            p["ensemble"] = {"positions_m": positions, "weights": weights}
            p["events"] = [{"id": "positive", "kind": "gradient", "duration_s": .0008,
                            "strength_T_per_m": .007}]
            result = simulate(p)
            phases = -GAMMA[isotope] * .007 * np.asarray(positions) * .0008
            expected = sum(w * (np.cos(phi) * X + np.sin(phi) * Y)
                           for phi, w in zip(phases, weights))
            check(result.event_states[-1], expected)
            check(result.fid, np.full(256, np.dot(weights, np.exp(1j * phases))), fid=True)
            for k, phi in enumerate(phases):
                check(result.trajectory_states[0, k, -1], np.cos(phi) * X + np.sin(phi) * Y)
            p["events"].append({"id": "negative", "kind": "gradient", "duration_s": .0008,
                                "strength_T_per_m": -.007})
            result = simulate(p)
            check(result.event_states[-1], X)
            check(result.fid, np.ones(256), fid=True)
            for k in range(3):
                check(result.trajectory_states[0, k, -1], X)
            p["events"][1]["strength_T_per_m"] = .007
            result = simulate(p)
            check(result.fid, np.full(256, np.dot(weights, np.exp(2j * phases))), fid=True)

    def test_phase_cycle_scan_cancellation_and_fixed_receiver_addition(self):
        p = project()
        p["events"] = [{"id": "excite", "kind": "pulse", "rotations": [
            {"spin": "I", "angle_deg": 90., "phase_deg": 0.}]}]
        p["phase_cycle"] = [
            {"weight": .5, "receiver_phase_deg": 0., "phase_offsets_deg": {}},
            {"weight": .5, "receiver_phase_deg": 0., "phase_offsets_deg": {"excite": {"I": 180.}}}]
        result = simulate(p)
        check(result.fid, np.zeros(256), fid=True)
        check(result.trajectory_states[0, 0, -1], -Y)
        check(result.trajectory_states[1, 0, -1], Y)
        p["phase_cycle"][1]["receiver_phase_deg"] = 180.
        result = simulate(p)
        check(result.fid, np.full(256, -1j), fid=True)
        # Receiver selection changes the FID, never the physical spin states.
        check(result.event_states[-1], np.zeros((2, 2)))
        check(result.trajectory_states[0, 0, -1], -Y)
        check(result.trajectory_states[1, 0, -1], Y)

    def test_ideal_acquisition_decoupling_collapses_weak_doublet(self):
        p = project(initial="x", offset=125.)
        p["spins"].append({"id": "S", "isotope": "15N", "offset_hz": -125.})
        p["couplings"] = [{"spins": ["I", "S"], "j_hz": 62.5, "model": "weak"}]
        t = np.arange(256) * .0005
        carrier = np.exp(2j * np.pi * 125 * t)
        coupled = simulate(p)
        check(coupled.fid, carrier * np.cos(np.pi * 62.5 * t), fid=True)
        p["acquisition"]["decouple"] = ["S"]
        decoupled = simulate(p)
        check(decoupled.fid, carrier, fid=True)
        check(coupled.event_states, decoupled.event_states)


if __name__ == "__main__":
    unittest.main()

"""Independent signed analytical oracles; frozen before simulator evaluation.

No production operator builders, eigensolvers or simulated snapshots generate
the expected curves. See docs/spinforge-validation.md for the source protocol.
"""
import itertools
import unittest

import numpy as np

from nmrnext.spinforge.engine import simulate


X = np.array([[0, 1], [1, 0]], dtype=complex) / 2
Y = np.array([[0, -1j], [1j, 0]], dtype=complex) / 2
Z = np.diag([.5, -.5]).astype(complex)
E = np.eye(2, dtype=complex)
ATOL, RTOL = 2e-12, 2e-12
FID_TOL = 3e-12


def op(*factors):
    result = np.array([[1]], dtype=complex)
    for factor in factors:
        result = np.kron(result, factor)
    return result


def pulse(event_id, *rotations):
    return {"id": event_id, "kind": "pulse", "rotations": [
        {"spin": spin, "angle_deg": angle, "phase_deg": phase}
        for spin, angle, phase in rotations]}


def delay(event_id, seconds):
    return {"id": event_id, "kind": "delay", "duration_s": seconds}


def project(*, two=False, initial=None, events=(), f=125., j=62.5,
            isotope="1H", receiver=0., detected="H", points=256, dwell=.0005):
    spins = [{"id": "H", "isotope": isotope, "offset_hz": f}]
    if two:
        spins.append({"id": "N", "isotope": "15N", "offset_hz": -125.})
    return {"schema_version": "1", "kind": "spinforge_project",
            "name": "independent analytical reference", "spins": spins,
            "couplings": ([{"spins": ["H", "N"], "j_hz": j, "model": "weak"}]
                          if two else []),
            "initial": initial or [{"coefficient": 1., "operators": {"H": "x"}}],
            "events": list(events),
            "acquisition": {"spin": detected, "points": points, "dwell_s": dwell,
                            "receiver_phase_deg": receiver, "decouple": []}}


def assert_matrix(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=ATOL, rtol=RTOL)


def assert_fid(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=FID_TOL, rtol=FID_TOL)


class AnalyticalReferenceTests(unittest.TestCase):
    def test_single_spin_rotations_signed_density(self):
        for angle, phase, expected in [
                (90, 0, -Y), (-90, 0, Y), (180, 0, -Z), (360, 0, Z),
                (90, 90, X), (-90, 90, -X)]:
            with self.subTest(angle=angle, phase=phase):
                p = project(initial=[{"coefficient": 1., "operators": {"H": "z"}}],
                            events=[pulse("rotate", ("H", angle, phase))])
                result = simulate(p)
                assert_matrix(result.event_states[0], Z)
                assert_matrix(result.event_states[-1], expected)
                # At t=0 the normalized receiver distinguishes +x,-x,+y,-y.
                assert_fid(result.fid[0], np.trace(expected @ (X + 1j * Y)) / np.trace(X @ X))

    def test_free_precession_signed_isotope_and_receiver(self):
        for isotope, frequency in [("1H", 125.), ("15N", -125.), ("15N", 125.)]:
            for axis, factor in [("x", 1.), ("y", 1j)]:
                with self.subTest(isotope=isotope, frequency=frequency, axis=axis):
                    p = project(isotope=isotope, f=frequency,
                                initial=[{"coefficient": 1., "operators": {"H": axis}}])
                    result = simulate(p)
                    t = np.arange(256) * .0005
                    np.testing.assert_array_equal(result.times_s, t)
                    assert_fid(result.fid, factor * np.exp(2j * np.pi * frequency * t))
                    p["acquisition"]["receiver_phase_deg"] = 90.
                    assert_fid(simulate(p).fid, -1j * factor * np.exp(2j * np.pi * frequency * t))

    def test_coupled_inphase_and_antiphase_complex_fids(self):
        t = np.arange(256) * .0005
        carrier = np.exp(2j * np.pi * 125 * t)
        for j in [62.5, -62.5]:
            with self.subTest(j=j):
                result = simulate(project(two=True, j=j))
                assert_fid(result.fid, carrier * np.cos(np.pi * j * t))
                p = project(two=True, j=j, initial=[
                    {"coefficient": 1., "operators": {"H": "x", "N": "z"}}])
                result = simulate(p)
                assert_matrix(result.event_states[0], 2 * op(X, Z))
                assert_fid(result.fid, 1j * carrier * np.sin(np.pi * j * t))

    def test_spin_echo_refocuses_offset_and_preserves_invariants(self):
        for f in [137., -125.]:
            p = project(f=f, events=[delay("before", .003),
                        pulse("invert", ("H", 180, 0)), delay("after", .003)])
            result = simulate(p)
            assert_matrix(result.event_states[-1], X)
            self.assertEqual(tuple(result.event_ids), ("initial", "before", "invert", "after"))
            np.testing.assert_allclose(result.event_times_s, [0, .003, .003, .006], atol=1e-15)
            for rho in result.event_states:
                assert_matrix(rho, rho.conj().T)
                self.assertLess(abs(np.trace(rho)), 5e-12)
                self.assertLess(abs(np.vdot(rho, rho).real - .5), 5e-12)
                np.testing.assert_allclose(np.linalg.eigvalsh(rho), [-.5, .5], atol=5e-12)

    def test_refocused_inept_both_j_signs_all_checkpoints(self):
        t = np.arange(256) * .0005
        for j in [90., -90.]:
            tau = 1 / (4 * abs(j))
            events = [pulse("H90x", ("H", 90, 0)), delay("J1a", tau),
                      pulse("echo1", ("H", 180, 90), ("N", 180, 0)),
                      delay("J1b", tau),
                      pulse("transfer", ("H", 90, 90), ("N", 90, 0)),
                      delay("J2a", tau),
                      pulse("echo2", ("H", 180, 0), ("N", 180, 0)),
                      delay("J2b", tau)]
            p = project(two=True, f=137., j=j, detected="N", receiver=180.,
                        initial=[{"coefficient": 1., "operators": {"H": "z"}}], events=events)
            result = simulate(p)
            with self.subTest(j=j):
                assert_matrix(result.event_states[0], op(Z, E))
                assert_matrix(result.event_states[1], -op(Y, E))
                assert_matrix(result.event_states[4], np.sign(j) * 2 * op(X, Z))
                assert_matrix(result.event_states[5], np.sign(j) * 2 * op(Z, Y))
                assert_matrix(result.event_states[8], -op(E, X))
                assert_fid(result.fid, np.exp(-2j * np.pi * 125 * t) * np.cos(np.pi * j * t))
                for rho in result.event_states:
                    assert_matrix(rho, rho.conj().T)
                    self.assertLess(abs(np.trace(rho)), 5e-12)
                    self.assertLess(abs(np.vdot(rho, rho).real - 1.), 5e-12)
                    np.testing.assert_allclose(np.linalg.eigvalsh(rho), [-.5, -.5, .5, .5], atol=5e-12)

    def test_cartesian_and_coherence_reconstruction_of_all_states(self):
        # Algebraic reconstruction of simulator states; expected basis is local.
        p = project(two=True, f=137., initial=[{"coefficient": 1., "operators": {"H": "y"}}],
                    events=[delay("mix", .0017), pulse("rotate", ("N", 37., 61.))])
        result = simulate(p)
        from nmrnext.spinforge.engine import inspect
        bases = [op(a, b) for a, b in itertools.product((E, X, Y, Z), repeat=2)]
        for a, b in itertools.combinations(bases, 2):
            self.assertLess(abs(np.vdot(a, b)), 5e-12)
        quantum = np.array([[.5, .5], [.5, -.5], [-.5, .5], [-.5, -.5]])
        order = quantum[:, None, :] - quantum[None, :, :]
        for event_index, rho in enumerate(result.event_states):
            rebuilt = sum(np.vdot(b, rho) / np.vdot(b, b) * b for b in bases)
            assert_matrix(rebuilt, rho)
            blocks = [np.where(np.all(order == q, axis=2), rho, 0)
                      for q in itertools.product((-1, 0, 1), repeat=2)]
            assert_matrix(sum(blocks), rho)
            self.assertLess(abs(sum(np.vdot(b, b).real for b in blocks) - np.vdot(rho, rho).real), 5e-12)
            reported = inspect(result, event_index)
            reported_rho = (np.asarray(reported["density_real"]) +
                            1j * np.asarray(reported["density_imag"]))
            assert_matrix(reported_rho, rho)
            cartesian = np.zeros_like(rho)
            matrices = {"x": X, "y": Y, "z": Z}
            self.assertEqual(len(reported["product_operators"]), 16)
            for term in reported["product_operators"]:
                occupied = term["operators"]
                k = len(occupied)
                basis = op(*(matrices[occupied[s]] if s in occupied else E for s in ("H", "N")))
                if k:
                    basis *= 2 ** (k - 1)
                coefficient = term["coefficient_real"] + 1j * term["coefficient_imag"]
                self.assertLess(abs(coefficient - np.vdot(basis, rho) / np.vdot(basis, basis)), 5e-12)
                cartesian += coefficient * basis
            assert_matrix(cartesian, rho)
            coherent = np.zeros_like(rho)
            for block in reported["coherences"]:
                q = [block["orders"].get(isotope, 0) for isotope in ("1H", "15N")]
                expected = np.where(np.all(order == q, axis=2), rho, 0)
                actual = np.asarray(block["density_real"]) + 1j * np.asarray(block["density_imag"])
                assert_matrix(actual, expected)
                self.assertLess(abs(block["norm_squared"] - np.vdot(expected, expected).real), 5e-12)
                coherent += actual
            assert_matrix(coherent, rho)
        # Receiver I+ reads only q_H=-1 density elements, including all q_N.
        rho = result.event_states[-1]
        selected = np.where(order[:, :, 0] == -1, rho, 0)
        self.assertLess(abs(np.trace((rho - selected) @ op(X + 1j * Y, E))), 5e-12)

    def test_native_fft_exact_signed_bins_and_phase(self):
        from nmrnext.model import Axis, Dataset
        from nmrnext.operations import run_operations
        for kind, frequency, expected in [
                ("single", 125., {144: 256.}), ("single", -125., {112: 256.}),
                ("doublet", 125., {140: 128., 148: 128.}),
                ("antiphase", 125., {140: -128., 148: 128.})]:
            p = project(two=kind != "single", f=frequency)
            if kind == "antiphase":
                p["initial"] = [{"coefficient": 1., "operators": {"H": "x", "N": "z"}}]
            fid = simulate(p).fid
            ds = Dataset(np.stack((fid.real, fid.imag)),
                         [Axis("a0", 256, step=.0005)], complex_axes=("a0",))
            spectrum = run_operations(ds, [{"op": "fft", "axis": "a0"}], backend="native")
            z = spectrum.data[0] + 1j * spectrum.data[1]
            oracle = np.zeros(256, dtype=complex)
            for index, amplitude in expected.items():
                oracle[index] = amplitude
                self.assertAlmostEqual(spectrum.axes[0].start + index * spectrum.axes[0].step,
                                       (index - 128) / (256 * .0005), places=12)
            self.assertEqual(set(np.flatnonzero(abs(z) > 1e-7)), set(expected))
            np.testing.assert_allclose(z, oracle, atol=256 * 2e-11, rtol=2e-11)


if __name__ == "__main__":
    unittest.main()

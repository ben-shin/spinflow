"""Fixed literal reference and ladder expectations, before feature evaluation."""
import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.engine import simulate
from nmrnext.spinforge.library import example_project
from nmrnext.spinforge.operators import LOCAL, spin_operators, tensor_operator
from nmrnext.spinforge.project import validate_project


def test_explicit_ppm_references_normalize_once_with_spectroscopic_sign():
    project = example_project("inept-hn")
    project["references"] = {
        "15N": {"observation_mhz": 60., "carrier_ppm": 120.},
        "1H": {"observation_mhz": 600., "carrier_ppm": 4.7},
    }
    project["spins"][1].pop("offset_hz")
    project["spins"][1]["shift_ppm"] = 120.-125./60.
    normalized = validate_project(project)
    assert abs(normalized["spins"][1]["offset_hz"] + 125.) < 1e-12
    assert normalized == validate_project(normalized)
    assert normalized["references"] == project["references"]
    assert "shift_ppm" not in normalized["spins"][1]
    result = simulate(project)
    np.testing.assert_allclose(result.fid, np.exp(-2j*np.pi*125.*result.times_s), atol=3e-12, rtol=3e-12)


def test_missing_conflicting_or_invalid_reference_is_refused():
    for reference in (None, {"observation_mhz": 0., "carrier_ppm": 120.},
                      {"observation_mhz": -60., "carrier_ppm": 120.}):
        project = example_project("inept-hn")
        project["spins"][1].pop("offset_hz")
        project["spins"][1]["shift_ppm"] = 118.
        if reference is not None:
            project["references"] = {"15N": reference}
        with pytest.raises(NMRNextError):
            validate_project(project)
    project = example_project("inept-hn")
    project["spins"][1]["shift_ppm"] = 118.
    with pytest.raises(NMRNextError):
        validate_project(project)


def test_ladders_against_literal_matrices_and_tensor_normalization():
    plus = np.array([[0., 1.], [0., 0.]], dtype=complex)
    minus = plus.T
    z = np.diag([.5, -.5]).astype(complex)
    operators = spin_operators(("I",))["I"]
    np.testing.assert_array_equal(operators["+"], plus)
    np.testing.assert_array_equal(operators["-"], minus)
    np.testing.assert_array_equal(operators["+"].conj().T, operators["-"])
    np.testing.assert_array_equal(operators["+"]@operators["-"]-operators["-"]@operators["+"], 2*z)
    np.testing.assert_array_equal(tensor_operator(("I", "S"), {"I": "+", "S": "z"}), np.kron(plus, z))
    np.testing.assert_array_equal(tensor_operator(("I", "S"), {"I": "-", "S": "+"}), np.kron(minus, plus))


def test_public_operator_helpers_are_bounded_and_constants_immutable():
    for ids in (tuple(str(i) for i in range(5)), (), ("I", "I")):
        with pytest.raises(NMRNextError):
            spin_operators(ids)
    with pytest.raises(NMRNextError):
        tensor_operator(("I",), {"unknown": "+"})
    with pytest.raises(ValueError):
        LOCAL["x"].setflags(write=True)
    with pytest.raises(TypeError):
        LOCAL["x"] = np.zeros((2, 2))

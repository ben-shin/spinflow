"""Literal exploration expectations fixed before explore.py evaluation.

90y angle sweep: Iz rotates to sin(theta) Ix + cos(theta) Iz; normalized
first sample at [0,90,180,270] degrees is [0,1,0,-1], tolerance 3e-12.
Equal independent +125/-125 Hz Ix systems give cos(2*pi*125*t), 3e-12.
These are analytical laws, not stored simulator-derived expected outputs.
"""
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.explore import simulate_mixture, sweep
from nmrnext.spinforge.library import example_project


def project():
    result = example_project("single-spin")
    result["acquisition"]["points"] = 64
    return result


def test_signed_angle_sweep_and_detached_report():
    result = sweep(project(), [["events", 0, "rotations", 0, "angle_deg"]], [0., 90., 180., 270.])
    rows = result.to_dict()["rows"]
    np.testing.assert_allclose([r["real"] for r in rows], [0, 1, 0, -1], atol=3e-12, rtol=3e-12)
    np.testing.assert_allclose([r["imag"] for r in rows], 0., atol=3e-12, rtol=3e-12)
    np.testing.assert_allclose([r["magnitude"] for r in rows], [0, 1, 0, 1], atol=3e-12, rtol=3e-12)
    rows[0]["real"] = 999.
    assert result.to_dict()["rows"][0]["real"] != 999.


def test_independent_system_mixture_common_grid():
    positive, negative = project(), project()
    negative["spins"][0]["offset_hz"] = -125.
    result = simulate_mixture([positive, negative], [1., 1.])
    np.testing.assert_allclose(result.fid, np.cos(2*np.pi*125*result.times_s), atol=3e-12, rtol=3e-12)
    with pytest.raises(ValueError):
        result.fid.setflags(write=True)
    assert result.provenance["normalized_weights"] == [.5, .5]


def test_entire_sweep_is_admitted_before_any_simulation():
    with patch("nmrnext.spinforge.explore.simulate", side_effect=AssertionError("ran early")):
        for paths, values in [
            ([["events", 0, "rotations", 0, "angle_deg"]], [90., 1e9]),
            ([["name"]], [1.]),
            ([["events", True, "duration_s"]], [1.]),
            ([["spins", 0, "offset_hz"]], [0.]*65),
            ([["spins", 0, "offset_hz"], ["events", 0, "rotations", 0, "angle_deg"]], [1.]),
        ]:
            with pytest.raises(NMRNextError):
                sweep(project(), paths, values)
        with pytest.raises(NMRNextError):
            sweep(project(), [["spins", 0, "offset_hz"]], [0., 1.], max_work=1)


def test_mixture_mismatch_and_weight_errors_precede_simulation():
    with patch("nmrnext.spinforge.explore.simulate", side_effect=AssertionError("ran early")):
        first, second = project(), project()
        second["acquisition"]["receiver_phase_deg"] = 90.
        with pytest.raises(NMRNextError):
            simulate_mixture([first, second], [1., 1.])
        for weights in ([0., 0.], [1., -1.], [1.], [float("nan"), 1.]):
            with pytest.raises(NMRNextError):
                simulate_mixture([first, first], weights)


def test_grouped_inept_delays_remain_one_declared_parameter():
    source = example_project("inept-hn")
    source["acquisition"]["points"] = 16
    paths = [["events", index, "duration_s"] for index in (1, 3, 5, 7)]
    report = sweep(source, paths, [1/360]).to_dict()
    assert report["units"] == "s"
    np.testing.assert_allclose(report["rows"][0]["real"], 1., atol=3e-12, rtol=3e-12)


def test_cancelled_exploration_returns_no_partial_success():
    with pytest.raises(NMRNextError) as caught:
        sweep(project(), [["spins", 0, "offset_hz"]], [0., 125.], cancel=lambda: True)
    assert caught.value.code == "SIMULATION_CANCELLED"

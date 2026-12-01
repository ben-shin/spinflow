"""Independent spin-algebra expectations fixed before pathway implementation.

rho_mn has q=m-n. A positive z rotation multiplies it by exp(-iq phi).
Tr(rho I+) detects the q=-1 matrix element for a single spin. A 180x
rotation swaps q=+1 and q=-1. For 2IxSx, DQ q=-2 and ZQ q=0 each contain
one equal I- term; after 90y(S) and J evolution they each yield half the
detectable first response. The q=+2 term has I+ and cannot be detected.
90y on Iz produces sin(theta) Ix: 0,90,180,270 -> 0,+1,0,-1.
"""
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.library import example_project
from nmrnext.spinforge.engine import simulate
from nmrnext.spinforge.pathways import analyze_pathways
from nmrnext.spinforge.optimize import optimize


def one_spin():
    p = example_project("single-spin")
    p["spins"][0]["offset_hz"] = 0.
    p["acquisition"]["points"] = 8
    return p


def selected(result):
    return result.selected_fid


def test_single_spin_signed_orders_and_reconstruction():
    p = one_spin()
    total = simulate(p).fid
    minus = analyze_pathways(p, [{"after_event": "excite", "orders": {"1H": -1}}])
    plus = analyze_pathways(p, [{"after_event": "excite", "orders": {"1H": +1}}])
    np.testing.assert_allclose(total, 1, atol=3e-12)
    np.testing.assert_allclose(selected(minus), total, atol=3e-12)
    np.testing.assert_allclose(selected(plus), 0, atol=3e-12)
    np.testing.assert_allclose(minus.total_fid, minus.selected_fid + minus.rejected_fid, atol=3e-12)
    assert minus.to_dict()["scope"] == "mathematical_coherence_projection"


def test_multiple_checkpoints_track_order_swap():
    p = one_spin()
    p["events"].append({"id": "flip", "kind": "pulse", "rotations": [
        {"spin": "H", "angle_deg": 180., "phase_deg": 0.}]})
    total = simulate(p).fid
    selected_both = analyze_pathways(p, [
        {"after_event": "excite", "orders": {"1H": +1}},
        {"after_event": "flip", "orders": {"1H": -1}}])
    wrong_second = analyze_pathways(p, [
        {"after_event": "excite", "orders": {"1H": -1}},
        {"after_event": "flip", "orders": {"1H": -1}}])
    np.testing.assert_allclose(selected_both.selected_fid, total, atol=4e-12)
    np.testing.assert_allclose(wrong_second.selected_fid, 0, atol=4e-12)


def test_double_and_zero_quantum_terms_each_half_signal():
    p = one_spin()
    p["spins"].append({"id": "B", "isotope": "1H", "offset_hz": 0.})
    p["couplings"] = [{"spins": ["H", "B"], "j_hz": 10., "model": "weak"}]
    p["initial"] = [{"coefficient": 2., "operators": {"H": "x", "B": "x"}}]
    p["events"] = [
        {"id": "rotate-b", "kind": "pulse", "rotations": [
            {"spin": "B", "angle_deg": 90., "phase_deg": 90.}]},
        {"id": "j-evolve", "kind": "delay", "duration_s": .05}]
    total = simulate(p).fid
    assert abs(total[0]) > .1
    components = {q: analyze_pathways(p, [
        {"after_event": "initial", "orders": {"1H": q}}]).selected_fid
        for q in (-2, -1, 0, +1, +2)}
    np.testing.assert_allclose(components[-2], .5*total, atol=4e-12)
    np.testing.assert_allclose(components[0], .5*total, atol=4e-12)
    for q in (-1, +1, +2):
        np.testing.assert_allclose(components[q], 0, atol=4e-12)
    np.testing.assert_allclose(sum(components.values()), total, atol=4e-12)


def test_pathway_bad_input_and_aggregate_budget_fail_before_simulate():
    p = one_spin()
    with patch("nmrnext.spinforge.pathways.simulate", side_effect=AssertionError("ran early")):
        for checkpoints in (
            [], [{"after_event": "missing", "orders": {"1H": -1}}],
            [{"after_event": "excite", "orders": {"1H": 2}}],
            [{"after_event": "excite", "orders": {"1H": True}}],
        ):
            with pytest.raises(NMRNextError):
                analyze_pathways(p, checkpoints)
        with pytest.raises(NMRNextError) as caught:
            analyze_pathways(p, [{"after_event": "excite", "orders": {"1H": -1}}], max_work=1000)
        assert caught.value.code == "SPINFORGE_RESOURCE_LIMIT"
    p["dynamics"] = {"model": "unsupported"}
    with pytest.raises(NMRNextError):
        analyze_pathways(p, [{"after_event": "excite", "orders": {"1H": -1}}])


def test_physical_scan_cancellation_differs_from_algebraic_filter():
    p = one_spin()
    p["phase_cycle"] = [
        {"weight": 1., "receiver_phase_deg": 0., "phase_offsets_deg": {}},
        {"weight": 1., "receiver_phase_deg": 0.,
         "phase_offsets_deg": {"excite": {"H": 180.}}}]
    physical = simulate(p)
    np.testing.assert_allclose(physical.fid, 0, atol=3e-12)
    np.testing.assert_allclose(physical.trajectory_states[0, 0, 1],
                               -physical.trajectory_states[1, 0, 1], atol=3e-12)
    mathematically_selected = analyze_pathways(p, [
        {"after_event": "excite", "orders": {"1H": -1}}])
    np.testing.assert_allclose(mathematically_selected.selected_fid, 0, atol=3e-12)
    p.pop("phase_cycle")
    one_scan = analyze_pathways(p, [
        {"after_event": "excite", "orders": {"1H": -1}}])
    np.testing.assert_allclose(one_scan.selected_fid, 1, atol=3e-12)


def test_phase_grid_cap_and_cancellation():
    p = one_spin()
    p["spins"].append({"id": "N", "isotope": "15N", "offset_hz": 0.})
    p["events"].extend([
        {"id": "wait-a", "kind": "delay", "duration_s": 0.},
        {"id": "wait-b", "kind": "delay", "duration_s": 0.}])
    checkpoints = [{"after_event": event, "orders": {"1H": -1, "15N": 0}}
                   for event in ("excite", "wait-a", "wait-b")]
    with patch("nmrnext.spinforge.pathways.simulate", side_effect=AssertionError("ran early")):
        with pytest.raises(NMRNextError) as caught:
            analyze_pathways(p, checkpoints)
    assert caught.value.code == "SPINFORGE_RESOURCE_LIMIT"
    with pytest.raises(NMRNextError) as caught:
        analyze_pathways(one_spin(), [{"after_event": "excite", "orders": {"1H": -1}}],
                         cancel=lambda: True)
    assert caught.value.code == "SIMULATION_CANCELLED"


def test_optimizer_signed_objectives_and_first_tie():
    p = one_spin()
    path = [["events", 0, "rotations", 0, "angle_deg"]]
    values = [0., 90., 180., 270.]
    best = optimize(p, path, values, metric="real", sense="max").to_dict()
    worst = optimize(p, path, values, metric="real", sense="min").to_dict()
    magnitude = optimize(p, path, values, metric="magnitude", sense="max").to_dict()
    assert best["winner"]["index"] == 1 and best["winner"]["parameter"] == 90.
    assert worst["winner"]["index"] == 3 and worst["winner"]["parameter"] == 270.
    assert magnitude["winner"]["index"] == 1
    assert [row["real"] for row in best["sweep"]["rows"]] == pytest.approx([0, 1, 0, -1], abs=3e-12)
    tied = optimize(p, path, [90., 90.], metric="real", sense="max").to_dict()
    assert tied["winner"]["index"] == 0
    with pytest.raises(NMRNextError):
        optimize(p, path, values, metric="unsupported")

"""Exact legacy recurrence equivalence for open-state packing optimization."""
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.engine import simulate
from nmrnext.spinforge.library import example_project
from nmrnext.spinforge.open_dynamics import _OpenPropagators


def legacy_apply(self, propagator, densities):
    """Frozen pre-optimization action, including its site and F-order layout."""
    vector = np.concatenate([density.reshape(-1, order="F") for density in densities])
    evolved = propagator @ vector
    return np.stack([part.reshape((self.dimension, self.dimension), order="F")
                     for part in np.split(evolved, self.site_count)])


@pytest.mark.parametrize("sites", [1, 2])
@pytest.mark.parametrize("dimension", [2, 4])
@pytest.mark.parametrize("layout", ["C", "F", "strided"])
def test_packed_action_matches_legacy_bytes_layout_and_ownership(sites, dimension, layout):
    rng = np.random.default_rng(48126)
    density = rng.normal(size=(sites, dimension, dimension)) + 1j * rng.normal(size=(sites, dimension, dimension))
    if layout == "F":
        density = np.asfortranarray(density)
    elif layout == "strided":
        density = density[:, ::-1, ::-1]
    vector_size = sites * dimension ** 2
    matrix = (rng.normal(size=(vector_size, vector_size)) +
              1j * rng.normal(size=(vector_size, vector_size))) / vector_size
    # No Hamiltonian/propagator creation is involved in this layout control.
    propagators = object.__new__(_OpenPropagators)
    propagators.dimension, propagators.site_count = dimension, sites
    before = density.tobytes()
    old = legacy_apply(propagators, matrix, density)
    new = propagators.apply(matrix, density)
    assert old.tobytes() == new.tobytes()
    assert old.strides == new.strides
    assert not np.shares_memory(new, density)
    assert not np.shares_memory(new, matrix)
    assert np.shares_memory(new.swapaxes(1, 2).reshape(-1), new)
    # Multiple recurrences catch site mixing and changed accumulation order.
    for _ in range(35):
        old = legacy_apply(propagators, matrix, old)
        new = propagators.apply(matrix, new)
    assert old.tobytes() == new.tobytes()
    assert density.tobytes() == before


def projects():
    cases = [example_project("cpmg-t2"), example_project("two-site-exchange")]
    pair = example_project("inept-hn")
    pair["dynamics"] = {"model": "local_unital_lindblad_v1", "relaxation": [
        {"spin": "H", "t1_s": .7, "t2_s": .1}, {"spin": "N", "t1_s": .9, "t2_s": .2}]}
    pair["acquisition"]["points"] = 4096
    cases.append(pair)
    # Nontrivial phase/spatial accumulation and signed J remain ordinary IR.
    mixed = example_project("cpmg-exchange")
    mixed["acquisition"]["points"] = 65
    mixed["ensemble"] = {"positions_m": [-.0002, .0001], "weights": [.3, .7]}
    mixed["phase_cycle"] = [
        {"weight": .4, "receiver_phase_deg": 13., "phase_offsets_deg": {}},
        {"weight": -.6, "receiver_phase_deg": -19., "phase_offsets_deg": {}}]
    cases.append(mixed)
    return cases


@pytest.mark.parametrize("project", projects(), ids=["CPMG1024", "exchange1024", "two-spin4096", "spatial-signed-cycle65"])
def test_full_results_provenance_and_progress_bitwise_match(project):
    old_progress, new_progress = [], []
    with patch.object(_OpenPropagators, "apply", legacy_apply):
        old = simulate(project, progress=old_progress.append)
    new = simulate(project, progress=new_progress.append)
    for name in ("fid", "times_s", "event_states", "trajectory_states", "site_event_states", "site_populations", "event_times_s"):
        assert getattr(old, name).dtype == getattr(new, name).dtype
        assert getattr(old, name).shape == getattr(new, name).shape
        assert getattr(old, name).tobytes() == getattr(new, name).tobytes()
    assert old.project == new.project
    assert old.provenance == new.provenance
    assert old.event_ids == new.event_ids
    assert old.spin_ids == new.spin_ids
    assert old_progress == new_progress


def test_acquisition_cancel_checks_and_progress_failures_unchanged():
    project = example_project("two-site-exchange")
    progress_log, counts = [], []
    for use_legacy in (True, False):
        calls = [0]
        def cancel():
            calls[0] += 1
            return calls[0] == 5
        progress = []
        action = legacy_apply if use_legacy else _OpenPropagators.apply
        with patch.object(_OpenPropagators, "apply", action):
            with pytest.raises(NMRNextError) as caught:
                simulate(project, progress=progress.append, cancel=cancel)
        assert caught.value.code == "SIMULATION_CANCELLED"
        progress_log.append(progress)
        counts.append(calls[0])
    assert counts == [5, 5]
    assert progress_log[0] == progress_log[1]
    def failed_progress(value):
        raise RuntimeError("callback control")
    with pytest.raises(NMRNextError) as caught:
        simulate(project, progress=failed_progress)
    assert caught.value.code == "SPINFORGE_CALLBACK_FAILED"

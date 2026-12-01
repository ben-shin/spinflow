"""API admission, ownership, progress and library regression checks."""
import copy
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.engine import _Propagators, inspect, simulate
from nmrnext.spinforge.library import EXAMPLE_NAMES, example_project
from nmrnext.spinforge.project import (
    MAX_PROJECT_BYTES, MAX_WORK, load_project, resource_plan,
    save_project, validate_project,
)


def small_project():
    project = example_project("single-spin")
    project["acquisition"]["points"] = 64
    return project


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_examples_use_the_public_immutable_engine(name):
    project = example_project(name)
    original = copy.deepcopy(project)
    result = simulate(project)
    assert project == original
    assert result.fid.dtype == np.complex128
    assert np.isfinite(result.fid).all()
    assert result.event_states.shape[0] == len(project["events"]) + 1
    assert not result.trajectory_states.flags.writeable
    assert result.project == validate_project(project)


def test_inept_library_has_absolute_positive_inphase_signal():
    for name in ("inept-hn", "inept-hc"):
        result = simulate(example_project(name))
        expected = np.exp(-2j * np.pi * 125. * result.times_s)
        np.testing.assert_allclose(result.fid, expected, atol=3e-12, rtol=3e-12)


def test_methyl_carbon_quartet_analytic_fid():
    result = simulate(example_project("methyl"))
    expected = np.exp(2j * np.pi * 125. * result.times_s) * np.cos(np.pi * 140. * result.times_s)**3
    np.testing.assert_allclose(result.fid, expected, atol=3e-12, rtol=3e-12)


@pytest.mark.parametrize("bad", [None, True, "", [], 0, float("nan"), float("inf"), 10**1000])
def test_top_level_bad_json_is_structured(bad):
    with pytest.raises(NMRNextError):
        validate_project(bad)


def test_every_field_rejects_wrong_types_before_operator_allocation():
    original = small_project()
    paths = [
        ("schema_version",), ("spins",), ("spins", 0, "isotope"),
        ("spins", 0, "offset_hz"), ("events", 0, "kind"),
        ("events", 0, "rotations", 0, "spin"),
        ("events", 0, "rotations", 0, "angle_deg"),
        ("initial", 0, "operators"), ("acquisition", "points"),
        ("acquisition", "decouple"), ("ensemble", "positions_m"),
    ]
    for path in paths:
        for bad in (None, True, {}, [], float("nan"), float("inf"), 10**1000):
            if path == ("acquisition", "decouple") and bad == []:
                continue  # The empty decoupling list is valid schema data.
            project = copy.deepcopy(original)
            target = project
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = bad
            with patch("nmrnext.spinforge.engine.spin_operators", side_effect=AssertionError("allocated")):
                with pytest.raises(NMRNextError):
                    simulate(project)
    assert original == small_project()


def test_unknown_unsupported_and_conflicting_fields():
    mutations = [
        lambda p: p.update(relaxation={"T1": 1.}),
        lambda p: p["events"][0].update(kind="eval"),
        lambda p: p["events"][0]["rotations"].append(p["events"][0]["rotations"][0]),
        lambda p: p["acquisition"].update(decouple=["H"]),
        lambda p: p["phase_cycle"][0].update(phase_offsets_deg={"excite": {"missing": 90.}}),
    ]
    for mutate in mutations:
        project = small_project()
        mutate(project)
        with pytest.raises(NMRNextError):
            validate_project(project)


def test_resources_are_checked_before_dense_allocation():
    project = small_project()
    plan = resource_plan(project)
    for limits in ({"max_work": 1}, {"max_memory_bytes": 1}):
        with patch("nmrnext.spinforge.engine.spin_operators", side_effect=AssertionError("allocated")):
            with pytest.raises(NMRNextError, match="work/memory"):
                simulate(project, **limits)
    with pytest.raises(NMRNextError):
        validate_project(project, max_work=MAX_WORK+1)
    assert resource_plan(project, max_work=plan["estimated_work"])["max_work"] == plan["estimated_work"]
    project = example_project("methyl")
    project["ensemble"] = {"positions_m": [0.]*33, "weights": [1.]*33}
    with pytest.raises(NMRNextError) as caught:
        validate_project(project)
    assert caught.value.code == "SPINFORGE_RESOURCE_LIMIT"


def test_results_and_normalized_inputs_are_detached_and_irreversibly_readonly():
    project = small_project()
    result = simulate(project)
    for array in (result.fid, result.times_s, result.event_states,
                  result.trajectory_states, result.event_times_s, *result.spectrum()):
        with pytest.raises(ValueError):
            array.setflags(write=True)
    project["spins"][0]["offset_hz"] = -900.
    result.project["spins"][0]["offset_hz"] = -901.
    result.provenance["gamma_hz_per_t"]["H"] = 0.
    assert result.project["spins"][0]["offset_hz"] == 125.
    assert result.provenance["gamma_hz_per_t"]["H"] > 0.
    inspection = inspect(result, 1)
    inspection["density_real"][0][0] = 999.
    assert inspect(result, 1)["density_real"][0][0] != 999.


def test_normalization_is_idempotent_and_signed_cycles_are_explicit():
    project = small_project()
    project["ensemble"] = {"positions_m": [0.]*33, "weights": [1.]*33}
    project["phase_cycle"] = [
        {"weight": weight, "receiver_phase_deg": 0., "phase_offsets_deg": {}}
        for weight in (1., -2., 3.)
    ]
    normalized = validate_project(project)
    assert validate_project(normalized) == normalized
    assert normalized["phase_cycle"][1]["weight"] < 0.


def test_progress_cancellation_callbacks_and_partial_result_policy():
    project = small_project()
    progress = []
    simulate(project, progress=progress.append)
    assert progress[-1]["completed"] == progress[-1]["total"]
    assert [p["completed"] for p in progress] == sorted(p["completed"] for p in progress)
    progress.clear()
    with pytest.raises(NMRNextError) as caught:
        simulate(project, progress=progress.append, cancel=lambda: bool(progress))
    assert caught.value.code == "SIMULATION_CANCELLED"
    for callback in (lambda: np.array([False, True]), lambda: 1):
        with pytest.raises(NMRNextError) as caught:
            simulate(project, cancel=callback)
        assert caught.value.code == "SPINFORGE_CALLBACK_FAILED"
    with pytest.raises(NMRNextError) as caught:
        simulate(project, progress=123)
    assert caught.value.code == "SPINFORGE_CALLBACK_FAILED"


def test_cache_is_bounded_and_retains_distinct_hamiltonians():
    cache = _Propagators()
    for value in range(80):
        matrix = np.diag([float(value), -float(value)]).astype(complex)
        cache.get(matrix, .001)
    assert len(cache.cache) == 64


def test_bounded_json_io_and_no_overwrite(tmp_path):
    path = tmp_path / "project.json"
    saved = save_project(small_project(), path)
    assert load_project(path) == saved
    original = path.read_bytes()
    with pytest.raises(NMRNextError) as caught:
        save_project(saved, path)
    assert caught.value.code == "OUTPUT_EXISTS"
    assert path.read_bytes() == original
    for raw in (b'{"kind":1,"kind":2}', b'{', b'['*100, b'x'*(MAX_PROJECT_BYTES+1)):
        path.write_bytes(raw)
        with pytest.raises(NMRNextError):
            load_project(path)
    with pytest.raises(NMRNextError):
        load_project(None)
    with pytest.raises(NMRNextError):
        save_project(saved, None)


def test_inspection_rejects_partial_or_out_of_bounds_selection():
    result = simulate(small_project())
    for index, selection in ((-1, {}), (99, {}), (True, {}), (0, {"cycle": 0}), (0, {"cycle": 9, "position": 0})):
        with pytest.raises(NMRNextError):
            inspect(result, index, **selection)

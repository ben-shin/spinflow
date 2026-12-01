"""Exact controls for bounded coherent setup reuse and acquisition batching."""
import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.engine import simulate, _CoherentContext, _acquire_coherent_batch
from nmrnext.spinforge.states import example_states_project, simulate_states, _row_project


@pytest.mark.parametrize('points1,points2,j,offset', [(7, 11, -90., -83.25), (8, 64, 90., 125.), (64, 256, -90., -125.)])
def test_batch_and_callback_rows_are_bitwise_uncached_public_core(points1, points2, j, offset):
    project = example_states_project(points1=points1, points2=points2)
    project['couplings'][0]['j_hz'] = j
    project['spins'][1]['offset_hz'] = offset
    batched = simulate_states(project)
    progress = []
    scalar = simulate_states(project, progress=progress.append, cancel=lambda: False)
    expected = np.empty_like(batched.data)
    for increment in range(points1):
        for quadrature, slot in (('C', 0), ('S', 1)):
            fid = simulate(_row_project(project, increment, quadrature)).fid
            expected[slot, increment] = fid.real
            expected[slot+2, increment] = fid.imag
    np.testing.assert_array_equal(batched.data, expected)
    np.testing.assert_array_equal(scalar.data, expected)
    assert batched.project == scalar.project
    assert batched.provenance == scalar.provenance
    assert [event['completed'] for event in progress] == list(range(1, 2*points1+1))
    with pytest.raises(ValueError):
        batched.data.setflags(write=True)


def test_edited_event_physics_and_separate_experiments_do_not_share_cached_state():
    project = example_states_project(points1=3, points2=17)
    first = simulate_states(project)
    project['events'][0]['rotations'][0]['angle_deg'] = 71.
    project['events'].append({'id': 'finite-tail', 'kind': 'irradiation', 'duration_s': .00013,
                              'channels': [{'spin': 'H', 'nutation_hz': 93., 'phase_deg': 47.}]})
    edited = simulate_states(project)
    scalar = simulate_states(project, cancel=lambda: False)
    np.testing.assert_array_equal(edited.data, scalar.data)
    assert edited.provenance == scalar.provenance
    assert not np.array_equal(first.data, edited.data)
    np.testing.assert_array_equal(first.data, simulate_states(example_states_project(points1=3, points2=17)).data)


def test_batch_bound_and_callback_failure_path_are_explicit():
    project = example_states_project(points1=2, points2=4)
    context = _CoherentContext(_row_project(project, 0, 'C'))
    with pytest.raises(NMRNextError) as caught:
        _acquire_coherent_batch(context, np.zeros((9, 4, 4), dtype=complex), [1.]*9)
    assert caught.value.code == 'SPINFORGE_RESOURCE_LIMIT'
    calls = []
    with pytest.raises(NMRNextError) as caught:
        simulate_states(project, progress=calls.append, cancel=lambda: bool(calls))
    assert caught.value.code == 'SIMULATION_CANCELLED'
    assert len(calls) == 1

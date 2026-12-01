"""Analytical laws frozen in dynamics/analytic-v1.json before evaluation."""
import copy
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge.engine import simulate
from nmrnext.spinforge.library import example_project
from nmrnext.spinforge.project import resource_plan, validate_project

X = np.array([[0, 1], [1, 0]], dtype=complex)/2
Y = np.array([[0, -1j], [1j, 0]], dtype=complex)/2
Z = np.diag([.5, -.5]).astype(complex)
MATRIX_TOL = 3e-12
FID_TOL = 4e-12


def project(axis='x', offset=0., t1=.7, t2=.3):
    value = example_project('single-spin')
    value['spins'][0]['offset_hz'] = offset
    value['initial'] = [{'coefficient': 1., 'operators': {'H': axis}}]
    value['events'] = []
    value['acquisition']['points'] = 256
    value['dynamics'] = {'model': 'local_unital_lindblad_v1',
                         'relaxation': [{'spin': 'H', 't1_s': t1, 't2_s': t2}]}
    return value


def exchange_project(f_a, f_b, k_ab, k_ba, populations):
    value = project(offset=f_a)
    value['dynamics']['relaxation'] = []
    value['dynamics']['exchange'] = {
        'k_ab_per_s': k_ab, 'k_ba_per_s': k_ba,
        'offsets_b_hz': {'H': f_b}, 'initial_populations': populations,
    }
    return value


def check(actual, expected, *, fid=False):
    tolerance = FID_TOL if fid else MATRIX_TOL
    np.testing.assert_allclose(actual, expected, atol=tolerance, rtol=tolerance)


def test_signed_transverse_fid_and_longitudinal_zero_deviation_recovery():
    transverse = simulate(project(offset=-125.))
    check(transverse.fid, np.exp(-transverse.times_s/.3)*np.exp(-2j*np.pi*125*transverse.times_s), fid=True)
    longitudinal = project(axis='z')
    longitudinal['events'] = [{'id': 'wait', 'kind': 'delay', 'duration_s': .37}]
    result = simulate(longitudinal)
    check(result.event_states[-1], np.exp(-.37/.7)*Z)
    check(result.fid, np.zeros(256), fid=True)
    longitudinal['initial'][0]['coefficient'] = 0.
    check(simulate(longitudinal).event_states, np.zeros((2, 2, 2)))


def test_finite_rf_uses_simultaneous_bloch_generator_not_posthoc_decay():
    value = project(axis='z', t1=.4, t2=.1)
    duration, angular = .0017, 2*np.pi*80.
    value['events'] = [{'id': 'finite', 'kind': 'irradiation', 'duration_s': duration,
                        'channels': [{'spin': 'H', 'nutation_hz': 80., 'phase_deg': 0.}]}]
    average, difference = (2.5+10.)/2, (2.5-10.)/2
    frequency = np.sqrt(angular**2-difference**2)
    y = -np.exp(-average*duration)*angular/frequency*np.sin(frequency*duration)
    z = np.exp(-average*duration)*(np.cos(frequency*duration)-difference/frequency*np.sin(frequency*duration))
    check(simulate(value).event_states[-1], y*Y+z*Z)
    value['events'] = [{'id': 'shape', 'kind': 'shaped', 'segments': [
        {'duration_s': duration/3, 'channels': [{'spin': 'H', 'nutation_hz': 80., 'phase_deg': 0.}]}
        for _ in range(3)]}]
    check(simulate(value).event_states[-1], y*Y+z*Z)


def test_two_spin_local_product_decay():
    value = project(t2=.2)
    value['spins'].append({'id': 'N', 'isotope': '15N', 'offset_hz': 0.})
    value['initial'][0]['operators']['N'] = 'z'
    value['dynamics']['relaxation'].append({'spin': 'N', 't1_s': .8, 't2_s': .3})
    value['events'] = [{'id': 'wait', 'kind': 'delay', 'duration_s': .12}]
    check(simulate(value).event_states[-1], np.exp(-.12*(1/.2+1/.8))*2*np.kron(X, Z))


def test_gradients_relaxation_and_instantaneous_zero_duration_controls():
    value = project()
    value['ensemble'] = {'positions_m': [.0001], 'weights': [1.]}
    value['events'] = [{'id': 'gradient', 'kind': 'gradient', 'duration_s': .0008, 'strength_T_per_m': .007}]
    phase = -267522128.*.007*.0001*.0008
    check(simulate(value).event_states[-1], np.exp(-.0008/.3)*(np.cos(phase)*X+np.sin(phase)*Y))
    value = project(axis='z', t1=1e-5, t2=1e-5)
    value['events'] = [
        {'id': 'instant', 'kind': 'pulse', 'rotations': [{'spin': 'H', 'angle_deg': 90., 'phase_deg': 90.}]},
        {'id': 'zero', 'kind': 'delay', 'duration_s': 0.},
    ]
    result = simulate(value)
    check(result.event_states[1], X)
    np.testing.assert_array_equal(result.event_states[2], result.event_states[1])


def test_exchange_zero_and_symmetric_signed_analytic_fids():
    zero = simulate(exchange_project(125., -125., 0., 0., [.5, .5]))
    check(zero.fid, np.cos(2*np.pi*125*zero.times_s), fid=True)
    symmetric = simulate(exchange_project(25., -25., 40., 40., [.5, .5]))
    frequency = np.sqrt((2*np.pi*25.)**2-40.**2)
    expected = np.exp(-40*symmetric.times_s)*(np.cos(frequency*symmetric.times_s)+40/frequency*np.sin(frequency*symmetric.times_s))
    check(symmetric.fid, expected, fid=True)


def test_exchange_populations_site_deviations_trace_and_positivity():
    value = exchange_project(125., 125., 3., 7., [1., 0.])
    value['events'] = [{'id': 'wait', 'kind': 'delay', 'duration_s': .2}]
    result = simulate(value)
    population_a = .7+.3*np.exp(-2.)
    check(result.site_populations[-1], [population_a, 1-population_a])
    density = np.cos(2*np.pi*125*.2)*X+np.sin(2*np.pi*125*.2)*Y
    check(result.site_event_states[0, 0, -1, 0], population_a*density)
    check(result.site_event_states[0, 0, -1, 1], (1-population_a)*density)
    check(result.fid, np.exp(2j*np.pi*125*(result.times_s+.2)), fid=True)
    check(result.site_event_states.sum(axis=3), result.trajectory_states)
    for event in range(2):
        total_trace = 0.
        for site in range(2):
            deviation = result.site_event_states[0, 0, event, site]
            check(np.trace(deviation), 0.)
            physical = result.site_populations[event, site]*np.eye(2)/2 + .2*deviation
            assert np.linalg.eigvalsh(physical).min() >= -2e-12
            total_trace += np.trace(physical)
        check(total_trace, 1.)
    for array in (result.site_event_states, result.site_populations):
        with pytest.raises(ValueError):
            array.setflags(write=True)


def test_t2_boundary_and_invalid_rates_are_structured_before_allocations():
    value = project(t1=.1, t2=.2)
    assert validate_project(value)['dynamics'] == value['dynamics']
    for field, bad in (('t1_s', 0.), ('t2_s', .201), ('t2_s', float('nan')), ('t1_s', True)):
        broken = copy.deepcopy(value)
        broken['dynamics']['relaxation'][0][field] = bad
        with patch('nmrnext.spinforge.open_dynamics.spin_operators', side_effect=AssertionError('allocated')):
            with pytest.raises(NMRNextError):
                simulate(broken)
    for bad in (-1., float('inf'), None):
        broken = exchange_project(1., -1., 0., 0., [.5, .5])
        broken['dynamics']['exchange']['k_ab_per_s'] = bad
        with pytest.raises(NMRNextError):
            validate_project(broken)
    for populations in ([.1, .1], [-.1, 1.1], [1.], [True, False]):
        broken = exchange_project(1., -1., 0., 0., populations)
        with pytest.raises(NMRNextError):
            validate_project(broken)


def test_liouville_admission_limits_and_cancellation():
    value = exchange_project(1., -1., 3., 7., [.5, .5])
    plan = resource_plan(value)
    assert plan['liouville_dimension'] == 8
    assert plan['sites'] == 2
    assert plan['cache_entries'] == 32
    with patch('nmrnext.spinforge.open_dynamics.spin_operators', side_effect=AssertionError('allocated')):
        with pytest.raises(NMRNextError) as caught:
            simulate(value, max_work=plan['estimated_work']-1)
        assert caught.value.code == 'SPINFORGE_RESOURCE_LIMIT'
    with pytest.raises(NMRNextError) as caught:
        simulate(value, cancel=lambda: True)
    assert caught.value.code == 'SIMULATION_CANCELLED'
    value['spins'] += [{'id': 'N', 'isotope': '15N', 'offset_hz': 0.},
                       {'id': 'C', 'isotope': '13C', 'offset_hz': 0.}]
    with pytest.raises(NMRNextError):
        validate_project(value)


def test_cpmg_echo_train_is_refocused_with_true_continuous_t2_decay():
    value = example_project('cpmg-t2')
    result = simulate(value)
    for echo in range(1, 17):
        index = result.event_ids.index(f'echo-{echo:02d}-b')
        check(result.event_states[index], -Y*np.exp(-echo*.005/.1))
    expected = np.exp(-.08/.1)*np.exp(-result.times_s/.1)*np.exp(2j*np.pi*125*result.times_s)
    check(result.fid, expected, fid=True)


def test_unrefocused_inept_library_has_antiphase_checkpoint():
    result = simulate(example_project('inept-unrefocused'))
    check(result.event_states[-1], -2*np.kron(Z, Y))
    check(result.fid[0], 0., fid=True)


def test_zero_relaxation_unitary_j_control_keeps_both_inept_signs():
    for coupling in (-90., 90.):
        value = example_project('inept-hn')
        value['couplings'][0]['j_hz'] = coupling
        value['acquisition']['points'] = 64
        closed = simulate(value)
        value['dynamics'] = {'model': 'local_unital_lindblad_v1', 'relaxation': []}
        opened = simulate(value)
        check(opened.event_states, closed.event_states)
        check(opened.fid, closed.fid, fid=True)


def test_open_cache_is_bounded_and_physical_density_stays_positive():
    from nmrnext.spinforge.open_dynamics import _OpenPropagators
    from nmrnext.spinforge.operators import spin_operators
    value = validate_project(project(t1=.4, t2=.1))
    propagators = _OpenPropagators(value, spin_operators(('H',)))
    physical = np.array([np.eye(2)/2+.8*Z])
    for index in range(40):
        hamiltonian = 2*np.pi*(17*X+index*Z)
        physical = propagators.apply(propagators.get(hamiltonian, .001), physical)
        assert np.linalg.eigvalsh(physical[0]).min() >= -2e-12
        check(np.trace(physical[0]), 1.)
    assert len(propagators.cache) == 32

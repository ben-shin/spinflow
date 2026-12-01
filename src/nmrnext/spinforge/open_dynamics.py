"""Small unital Lindblad systems and classical two-site chemical exchange.

This is an explicit high-temperature, local Markov model. It does not recover
an arbitrary Boltzmann density, implement Redfield cross-relaxation, or infer
rates from a molecule. Deviations are traceless; identity is the equilibrium.
"""
from collections import OrderedDict
import json
import math

import numpy as np
import scipy
from scipy.linalg import expm

from ..errors import NMRNextError
from .operators import product_operator, spin_operators
from .project import GAMMA_RAD_S_T, GAMMA_HZ_T


def _dissipator(collapse):
    dimension = len(collapse)
    identity = np.eye(dimension, dtype=np.complex128)
    squared = collapse.conj().T @ collapse
    return (np.kron(collapse.conj(), collapse)
            - .5*np.kron(identity, squared) - .5*np.kron(squared.T, identity))


class _OpenPropagators:
    """One project-local cache of at most 32 coupled Liouville propagators."""

    def __init__(self, project, operators):
        if not 1 <= len(project['spins']) <= 2:
            raise NMRNextError('INVALID_SPINFORGE_PROJECT', 'Open propagators support one or two spins only')
        self.dimension = 2**len(project['spins'])
        dimension = self.dimension
        self.identity = np.eye(dimension, dtype=np.complex128)
        self.relaxation = np.zeros((dimension**2, dimension**2), dtype=np.complex128)
        dynamics = project['dynamics']
        self.rates = []
        for entry in dynamics['relaxation']:
            t1, t2 = entry['t1_s'], entry['t2_s']
            rphi = (2*t1-t2)/(2*t1*t2)
            selected = operators[entry['spin']]
            for collapse in (math.sqrt(.5/t1)*selected['+'],
                             math.sqrt(.5/t1)*selected['-'],
                             math.sqrt(2*rphi)*selected['z']):
                self.relaxation += _dissipator(collapse)
            self.rates.append({'spin': entry['spin'], 'r1_per_s': 1/t1,
                               'r2_per_s': 1/t2, 'rphi_per_s': rphi})
        self.exchange = dynamics.get('exchange')
        self.site_count = 2 if self.exchange is not None else 1
        self.offset_difference = np.zeros((dimension, dimension), dtype=np.complex128)
        if self.exchange is not None:
            for spin in project['spins']:
                delta = self.exchange['offsets_b_hz'][spin['id']]-spin['offset_hz']
                self.offset_difference += 2*np.pi*delta*operators[spin['id']]['z']
        self.cache = OrderedDict()

    def _local(self, hamiltonian):
        coherent = -1j*(np.kron(self.identity, hamiltonian)
                        - np.kron(hamiltonian.T, self.identity))
        return coherent + self.relaxation

    def generator(self, hamiltonian):
        site_a = self._local(hamiltonian)
        if self.exchange is None:
            return site_a
        site_b = self._local(hamiltonian+self.offset_difference)
        k_ab = self.exchange['k_ab_per_s']
        k_ba = self.exchange['k_ba_per_s']
        identity = np.eye(self.dimension**2, dtype=np.complex128)
        return np.block([[site_a-k_ab*identity, k_ba*identity],
                         [k_ab*identity, site_b-k_ba*identity]])

    def get(self, hamiltonian, duration):
        key = (float(duration), hamiltonian.tobytes())
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        try:
            propagator = expm(self.generator(hamiltonian)*duration)
        except (ValueError, np.linalg.LinAlgError) as exc:
            raise NMRNextError('SPINFORGE_NUMERICAL_FAILURE', 'Liouville propagation failed') from exc
        if not np.isfinite(propagator).all():
            raise NMRNextError('SPINFORGE_NUMERICAL_FAILURE', 'Liouville propagator is not finite')
        if len(self.cache) >= 32:
            self.cache.popitem(last=False)
        self.cache[key] = propagator
        return propagator

    def apply(self, propagator, densities):
        # Each site is column-major, with whole sites concatenated in A/B
        # order. Swapping only the matrix axes gives that same packed order.
        # After the first propagation this is already a contiguous view, so
        # acquisition keeps the packed state without copying it each dwell.
        vector = densities.swapaxes(1, 2).reshape(-1)
        evolved = propagator @ vector
        # Match the former per-site F strides exactly; the fresh matvec result
        # owns the storage, independently of both input state and propagator.
        return evolved.reshape(self.site_count, self.dimension, self.dimension).swapaxes(1, 2)


def _populations(exchange, times):
    if exchange is None:
        return np.ones((len(times), 1), dtype=np.float64)
    initial = np.asarray(exchange['initial_populations'], dtype=np.float64)
    initial = initial/math.fsum(initial)
    total_rate = exchange['k_ab_per_s']+exchange['k_ba_per_s']
    if total_rate == 0:
        return np.tile(initial, (len(times), 1))
    equilibrium_a = exchange['k_ba_per_s']/total_rate
    population_a = equilibrium_a+(initial[0]-equilibrium_a)*np.exp(-total_rate*np.asarray(times))
    return np.column_stack((population_a, 1-population_a))


def _simulate_open(project, plan, *, progress=None, cancel=None):
    """Execute only an already validated/admitted one-dimensional project."""
    from .engine import SimulationResult, _Propagators, _callback, _cancel, _hamiltonian, _rf

    _cancel(cancel)
    spin_ids = tuple(spin['id'] for spin in project['spins'])
    operators = spin_operators(spin_ids)
    dimension = 2**len(spin_ids)
    initial = sum((term['coefficient']*product_operator(spin_ids, term['operators'])
                   for term in project['initial']), np.zeros((dimension, dimension), dtype=np.complex128))
    base = _hamiltonian(project, operators)
    acquisition = project['acquisition']
    acquisition_h = _hamiltonian(project, operators, acquisition['decouple'])
    selected = operators[acquisition['spin']]
    detect = selected['+']
    normalization = float(np.trace(selected['x']@selected['x']).real)
    propagators = _OpenPropagators(project, operators)
    ideal = _Propagators()
    acquire = propagators.get(acquisition_h, acquisition['dwell_s'])
    positions = project['ensemble']['positions_m']
    weights = project['ensemble']['weights']
    cycles = project['phase_cycle']
    times = [0.]
    for event in project['events']:
        duration = (sum(segment['duration_s'] for segment in event['segments'])
                    if event['kind'] == 'shaped' else event.get('duration_s', 0.))
        times.append(times[-1]+duration)
    populations = _populations(propagators.exchange, times)
    history = np.empty((len(cycles), len(positions), len(times), propagators.site_count,
                        dimension, dimension), dtype=np.complex128)
    cycle_fids = np.zeros((len(cycles), acquisition['points']), dtype=np.complex128)
    total = len(cycles)*len(positions)*(len(project['events'])+acquisition['points'])
    completed = 0
    for cycle_index, cycle in enumerate(cycles):
        for position_index, position in enumerate(positions):
            densities = populations[0, :, None, None]*initial
            history[cycle_index, position_index, 0] = densities
            for index, event in enumerate(project['events']):
                _cancel(cancel)
                kind = event['kind']
                phases = cycle['phase_offsets_deg'].get(event['id'], {})
                if kind == 'pulse':
                    rotation = ideal.get(_rf(event['rotations'], operators, phases, ideal=True), 1.)
                    densities = rotation @ densities @ rotation.conj().T
                    segments = ()
                elif kind == 'gradient':
                    hamiltonian = base.copy()
                    for spin in project['spins']:
                        hamiltonian -= (GAMMA_RAD_S_T[spin['isotope']]*event['strength_T_per_m']
                                        *position*operators[spin['id']]['z'])
                    segments = ((hamiltonian, event['duration_s']),)
                elif kind == 'shaped':
                    segments = ((base+_rf(segment['channels'], operators, phases), segment['duration_s'])
                                for segment in event['segments'])
                elif kind == 'irradiation':
                    segments = ((base+_rf(event['channels'], operators, phases), event['duration_s']),)
                else:
                    segments = ((base, event['duration_s']),)
                for hamiltonian, duration in segments:
                    _cancel(cancel)
                    if duration != 0:
                        densities = propagators.apply(propagators.get(hamiltonian, duration), densities)
                history[cycle_index, position_index, index+1] = densities
                completed += 1
                _callback(progress, {'stage': 'sequence', 'completed': completed, 'total': total,
                                     'event_id': event['id'], 'cycle': cycle_index, 'position': position_index})
            receiver = np.exp(-1j*math.radians(acquisition['receiver_phase_deg']+cycle['receiver_phase_deg']))
            for point in range(acquisition['points']):
                if point % 32 == 0:
                    _cancel(cancel)
                cycle_fids[cycle_index, point] += weights[position_index]*receiver*np.trace(densities.sum(axis=0)@detect)/normalization
                if point+1 < acquisition['points']:
                    densities = propagators.apply(acquire, densities)
                completed += 1
                if point % 32 == 31 or point+1 == acquisition['points']:
                    _callback(progress, {'stage': 'acquisition', 'completed': completed, 'total': total,
                                         'event_id': 'acquisition', 'cycle': cycle_index, 'position': position_index})
    _cancel(cancel)
    total_history = history.sum(axis=3)
    cycle_weights = np.asarray([cycle['weight'] for cycle in cycles])
    events = np.einsum('c,p,cpijk->ijk', cycle_weights, np.asarray(weights), total_history)
    fid = cycle_weights @ cycle_fids
    if not np.isfinite(fid).all() or not np.isfinite(history).all():
        raise NMRNextError('SPINFORGE_NUMERICAL_FAILURE', 'Open dynamics exceeded finite range')
    provenance = {
        'implementation': 'spinforge.local_unital_lindblad/1',
        'state_model': 'Traceless high-temperature deviations; identity/D equilibrium; no Boltzmann recovery',
        'tensor_order': list(spin_ids), 'hamiltonian_units': 'rad/s; declared Hz multiplied by 2*pi',
        'evolution': 'd rho/dt=-i[H,rho]+sum(C rho Cdag-{Cdag C,rho}/2); simultaneous finite-segment expm',
        'collapse_operators': 'Cplus=Iplus/sqrt(2T1), Cminus=Iminus/sqrt(2T1), Cz=sqrt(2Rphi)*Iz',
        'local_rates': propagators.rates,
        'equilibrium': 'T1 returns deviation to zero; unlisted spins have no local relaxation',
        'exchange': project['dynamics'].get('exchange'),
        'exchange_equation': 'A_dot=LA*A-kAB*A+kBA*B; B_dot=LB*B+kAB*A-kBA*B; same J/RF/relaxation in both sites',
        'population_policy': 'Initial populations explicitly normalized by their sum; both rates zero preserves them; nonzero rates evolve by the two-state classical master equation',
        'vectorization': 'Column-major per site, site A then B; detection sums site deviations',
        'detection': 'Tr(rho I+)/Tr(Ix^2); receiver exp(-i phase)',
        'rf_units': 'calibrated signed angles or nutation_hz; ideal pulses instantaneous',
        'gamma_source': 'IUPAC 2001 Table 1; gradient H=-gamma_rad*G*z*Iz',
        'gamma_hz_per_t': {spin['id']: GAMMA_HZ_T[spin['isotope']] for spin in project['spins']},
        'state_scope': 'Total site deviation averaged with real spatial/cycle weights before receiver phases; not physical pathways',
        'site_state_scope': 'Individual site deviations; physical state is population*identity/D plus suitably small deviation',
        'decoupling': 'Ideal weak heteronuclear J removal during acquisition; local relaxation and exchange continue',
        'references': project.get('references', {}), 'resource_plan': plan,
        'numpy_version': np.__version__, 'scipy_version': scipy.__version__,
    }
    return SimulationResult(
        json.dumps(project, sort_keys=True), json.dumps(provenance, sort_keys=True), fid.tobytes(),
        (np.arange(acquisition['points'], dtype=np.float64)*acquisition['dwell_s']).tobytes(),
        events.tobytes(), events.shape, total_history.tobytes(), total_history.shape,
        np.asarray(times, dtype=np.float64).tobytes(), ('initial', *(event['id'] for event in project['events'])),
        spin_ids, history.tobytes(), history.shape, populations.tobytes(), populations.shape,
    )

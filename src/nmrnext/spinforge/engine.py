"""Bounded closed-system density-matrix simulation; no GUI dependency."""
from collections import OrderedDict
from dataclasses import dataclass
import json
import math
import numpy as np
import scipy
from scipy.linalg import eigh
from ..errors import NMRNextError
from .operators import coherences, decompose, product_operator, spin_operators
from .project import GAMMA_HZ_T, GAMMA_RAD_S_T, MAX_MEMORY_BYTES, MAX_WORK, resource_plan, validate_project

def _owned(array, dtype):
    value = np.asarray(array, dtype=dtype)
    return (value.tobytes(), value.shape)

@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Immutable FID and raw sequence-state histories, before acquisition.

    Event zero is the initial density. Spatial/cycle averages are not physical
    pathways; individual trajectories remain available separately. Array views
    are backed by immutable bytes and JSON properties are detached copies.
    """
    _project_json: str
    _provenance_json: str
    _fid: bytes
    _times: bytes
    _events: bytes
    _event_shape: tuple
    _trajectory: bytes
    _trajectory_shape: tuple
    _event_times: bytes
    event_ids: tuple
    spin_ids: tuple
    _site_events: bytes = b''
    _site_shape: tuple = (0,)
    _site_populations: bytes = b''
    _population_shape: tuple = (0,)

    @property
    def fid(self):
        return np.frombuffer(self._fid, dtype=np.complex128)

    @property
    def times_s(self):
        return np.frombuffer(self._times, dtype=np.float64)

    @property
    def event_states(self):
        return np.frombuffer(self._events, dtype=np.complex128).reshape(self._event_shape)

    @property
    def trajectory_states(self):
        return np.frombuffer(self._trajectory, dtype=np.complex128).reshape(self._trajectory_shape)

    @property
    def event_times_s(self):
        return np.frombuffer(self._event_times, dtype=np.float64)

    @property
    def site_event_states(self):
        """Open-model site deviations [cycle,position,event,site,row,column]."""
        return np.frombuffer(self._site_events, dtype=np.complex128).reshape(self._site_shape)

    @property
    def site_populations(self):
        """Classical site occupancies [event,site], separate from traceless deviations."""
        return np.frombuffer(self._site_populations, dtype=np.float64).reshape(self._population_shape)

    @property
    def project(self):
        return json.loads(self._project_json)

    @property
    def provenance(self):
        return json.loads(self._provenance_json)

    def spectrum(self):
        frequency = np.fft.fftshift(np.fft.fftfreq(len(self.fid), self.project['acquisition']['dwell_s']))
        spectrum = np.fft.fftshift(np.fft.fft(self.fid))
        return (np.frombuffer(frequency.tobytes(), dtype=np.float64), np.frombuffer(spectrum.tobytes(), dtype=np.complex128))

class _Propagators:

    def __init__(self):
        self.cache = OrderedDict()

    def get(self, hamiltonian, duration):
        key = (float(duration), hamiltonian.tobytes())
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        try:
            values, vectors = eigh(hamiltonian, check_finite=True)
        except (ValueError, np.linalg.LinAlgError) as exc:
            raise NMRNextError('SPINFORGE_NUMERICAL_FAILURE', 'Hermitian propagation failed') from exc
        value = vectors * np.exp(-1j * values * duration) @ vectors.conj().T
        if len(self.cache) >= 64:
            self.cache.popitem(last=False)
        self.cache[key] = value
        return value

def _hamiltonian(project, operators, decouple=()):
    """Build signed offsets and weak/isotropic scalar couplings in rad/s."""
    dimension = len(next(iter(operators.values()))['z'])
    hamiltonian = np.zeros((dimension, dimension), dtype=np.complex128)
    for spin in project['spins']:
        hamiltonian += spin['offset_hz'] * operators[spin['id']]['z']
    for coupling in project['couplings']:
        left, right = coupling['spins']
        if left in decouple or right in decouple:
            continue
        for axis in 'z' if coupling['model'] == 'weak' else 'xyz':
            hamiltonian += coupling['j_hz'] * (operators[left][axis] @ operators[right][axis])
    return 2 * np.pi * hamiltonian

def _rf(channels, operators, phase_offsets, *, ideal=False):
    """Sum simultaneous calibrated RF generators; no gamma sign is reapplied."""
    dimension = len(next(iter(operators.values()))['z'])
    hamiltonian = np.zeros((dimension, dimension), dtype=np.complex128)
    for channel in channels:
        spin = channel['spin']
        phase = math.radians(channel['phase_deg'] + phase_offsets.get(spin, 0.0))
        amplitude = math.radians(channel['angle_deg']) if ideal else 2 * np.pi * channel['nutation_hz']
        hamiltonian += amplitude * (math.cos(phase) * operators[spin]['x'] + math.sin(phase) * operators[spin]['y'])
    return hamiltonian

def _callback(function, *args):
    if function is None:
        return None
    try:
        return function(*args)
    except Exception as exc:
        raise NMRNextError('SPINFORGE_CALLBACK_FAILED', 'Simulation callback failed') from exc

def _cancel(cancel):
    answer = _callback(cancel)
    if answer is not None and type(answer) is not bool:
        raise NMRNextError('SPINFORGE_CALLBACK_FAILED', 'Cancellation callback must return a boolean')
    if answer:
        raise NMRNextError('SIMULATION_CANCELLED', 'Simulation was cancelled; no complete result')

class _CoherentContext:
    """Bounded setup shared only by rows of one admitted States experiment.

    States changes event durations and cycle RF phases, not the spin system,
    initial density, acquisition, or detection. No cache survives a public call.
    """

    def __init__(self, normalized):
        spin_ids = tuple((spin['id'] for spin in normalized['spins']))
        operators = spin_operators(spin_ids)
        dimension = 2 ** len(spin_ids)
        initial_density = sum((term['coefficient'] * product_operator(spin_ids, term['operators']) for term in normalized['initial']), np.zeros((dimension, dimension), dtype=np.complex128))
        base = _hamiltonian(normalized, operators)
        acquisition = normalized['acquisition']
        acquisition_h = _hamiltonian(normalized, operators, acquisition['decouple'])
        selected = operators[acquisition['spin']]
        detect = selected['x'] + 1j * selected['y']
        normalization = float(np.trace(selected['x'] @ selected['x']).real)
        self.spin_ids = spin_ids
        self.operators = operators
        self.dimension = dimension
        self.initial_density = initial_density
        self.base = base
        self.acquisition = acquisition
        self.acquisition_h = acquisition_h
        self.selected = selected
        self.detect = detect
        self.normalization = normalization
        self.propagators = _Propagators()


def simulate(project, *, progress=None, cancel=None, max_memory_bytes=MAX_MEMORY_BYTES, max_work=MAX_WORK):
    """Propagate a finite project after admission; callbacks receive no arrays.

    Detection starts at t=0 after the last event. No window, artificial decay,
    transform or phase correction is applied to the returned complex128 FID.
    """
    normalized = validate_project(project, max_memory_bytes=max_memory_bytes, max_work=max_work)
    plan = resource_plan(normalized, max_memory_bytes=max_memory_bytes, max_work=max_work)
    _cancel(cancel)
    if 'dynamics' in normalized:
        from .open_dynamics import _simulate_open
        return _simulate_open(normalized, plan, progress=progress, cancel=cancel)
    return _simulate_coherent(normalized, plan, progress=progress, cancel=cancel)


def _evolve_coherent_sequence(normalized, context, cycle, position, history, *,
                              cycle_index=0, position_index=0, completed=0,
                              total=0, progress=None, cancel=None):
    """Ordinary event propagation, shared by retained and temporary histories."""
    initial_density = context.initial_density
    operators, base, propagators = context.operators, context.base, context.propagators
    density = initial_density.copy()
    history[0] = density
    for index, event in enumerate(normalized['events']):
        _cancel(cancel)
        kind = event['kind']
        phases = cycle['phase_offsets_deg'].get(event['id'], {})
        if kind == 'pulse':
            segments = [(_rf(event['rotations'], operators, phases, ideal=True), 1.0)]
        elif kind == 'gradient':
            hamiltonian = base.copy()
            for spin in normalized['spins']:
                hamiltonian -= GAMMA_RAD_S_T[spin['isotope']] * event['strength_T_per_m'] * position * operators[spin['id']]['z']
            segments = [(hamiltonian, event['duration_s'])]
        elif kind == 'shaped':
            segments = ((base + _rf(segment['channels'], operators, phases), segment['duration_s']) for segment in event['segments'])
        elif kind == 'irradiation':
            segments = [(base + _rf(event['channels'], operators, phases), event['duration_s'])]
        else:
            segments = [(base, event['duration_s'])]
        for hamiltonian, duration in segments:
            _cancel(cancel)
            propagator = propagators.get(hamiltonian, duration)
            density = propagator @ density @ propagator.conj().T
        history[index + 1] = density
        completed += 1
        _callback(progress, {'stage': 'sequence', 'completed': completed, 'total': total, 'event_id': event['id'], 'cycle': cycle_index, 'position': position_index})
    return density, completed


def _acquire_coherent_batch(context, densities, receiver_weights):
    """At most eight independent scans, with unchanged per-dwell recurrence.

    Matrix products and traces use NumPy's ordinary batched matrix operations.
    Receiver arithmetic remains scalar: vectorized complex multiplication can
    round differently. Callers with progress/cancellation use the scalar path.
    The largest temporary FID is 8*4096*16 = 512 KiB, within the existing
    4 MiB working-array allowance in each admitted row plan.
    """
    count = len(densities)
    if not 1 <= count <= 8:
        raise NMRNextError('SPINFORGE_RESOURCE_LIMIT', 'Coherent acquisition batch exceeds eight scans')
    points = context.acquisition['points']
    propagator = context.propagators.get(context.acquisition_h, context.acquisition['dwell_s'])
    adjoint = propagator.conj().T
    fids = np.zeros((count, points), dtype=np.complex128)
    for point in range(points):
        traces = (densities @ context.detect).trace(axis1=-2, axis2=-1)
        for scan in range(count):
            fids[scan, point] += receiver_weights[scan] * traces[scan] / context.normalization
        if point + 1 < points:
            densities = propagator @ densities @ adjoint
    return fids


def _simulate_coherent(normalized, plan, *, progress=None, cancel=None, context=None):
    """Private executor for detached, fully admitted coherent project rows."""
    if context is None:
        context = _CoherentContext(normalized)
    spin_ids = context.spin_ids
    operators = context.operators
    dimension = context.dimension
    initial_density = context.initial_density
    base = context.base
    acquisition = context.acquisition
    acquisition_h = context.acquisition_h
    selected = context.selected
    detect = context.detect
    normalization = context.normalization
    positions = normalized['ensemble']['positions_m']
    weights = normalized['ensemble']['weights']
    cycles = normalized['phase_cycle']
    history = np.empty((len(cycles), len(positions), len(normalized['events']) + 1, dimension, dimension), dtype=np.complex128)
    cycle_fids = np.zeros((len(cycles), acquisition['points']), dtype=np.complex128)
    times = [0.0]
    for event in normalized['events']:
        elapsed = sum((s['duration_s'] for s in event['segments'])) if event['kind'] == 'shaped' else event.get('duration_s', 0.0)
        times.append(times[-1] + elapsed)
    propagators = context.propagators
    acquire_u = propagators.get(acquisition_h, acquisition['dwell_s'])
    acquire_adjoint = acquire_u.conj().T
    total = len(cycles) * len(positions) * (len(normalized['events']) + acquisition['points'])
    completed = 0
    for cycle_index, cycle in enumerate(cycles):
        for position_index, position in enumerate(positions):
            density, completed = _evolve_coherent_sequence(
                normalized, context, cycle, position, history[cycle_index, position_index],
                cycle_index=cycle_index, position_index=position_index,
                completed=completed, total=total, progress=progress, cancel=cancel)
            phase = np.exp(-1j * math.radians(acquisition['receiver_phase_deg'] + cycle['receiver_phase_deg']))
            receiver_weight = weights[position_index] * phase
            for point in range(acquisition['points']):
                if point % 32 == 0:
                    _cancel(cancel)
                cycle_fids[cycle_index, point] += receiver_weight * (density @ detect).trace() / normalization
                if point + 1 < acquisition['points']:
                    density = acquire_u @ density @ acquire_adjoint
                completed += 1
                if point % 32 == 31 or point + 1 == acquisition['points']:
                    _callback(progress, {'stage': 'acquisition', 'completed': completed, 'total': total, 'event_id': 'acquisition', 'cycle': cycle_index, 'position': position_index})
    _cancel(cancel)
    cycle_weights = np.asarray([cycle['weight'] for cycle in cycles])
    fid = cycle_weights @ cycle_fids
    events = np.einsum('c,p,cpijk->ijk', cycle_weights, np.asarray(weights), history)
    if not np.isfinite(fid).all() or not np.isfinite(history).all():
        raise NMRNextError('SPINFORGE_NUMERICAL_FAILURE', 'Simulation exceeded finite numerical range')
    provenance = {'implementation': 'spinforge.dense/1',
        'state_model': 'closed spin-1/2 deviation density; no relaxation/exchange',
        'tensor_order': list(spin_ids),
        'hamiltonian_units': 'rad/s; declared Hz multiplied by 2*pi',
        'evolution': 'U=exp(-i H t); rho=U rho Udag',
        'detection': 'Tr(rho I+)/Tr(Ix^2); receiver exp(-i phase)',
        'rf_units': 'calibrated signed angles or nutation_hz; physical B1 Tesla unsupported',
        'gamma_source': 'IUPAC 2001 Table 1; gradient H=-gamma_rad*G*z*Iz',
        'gamma_hz_per_t': {spin['id']: GAMMA_HZ_T[spin['isotope']] for spin in normalized['spins']},
        'state_scope': 'event_states average raw density with real spatial/cycle weights BEFORE receiver phases; not individual pathways',
        'decoupling': 'ideal removal of declared weak heteronuclear J terms during acquisition only',
        'references': normalized.get('references', {}),
        'resource_plan': plan,
        'numpy_version': np.__version__, 'scipy_version': scipy.__version__}
    event_bytes, event_shape = _owned(events, np.complex128)
    history_bytes, history_shape = _owned(history, np.complex128)
    return SimulationResult(json.dumps(normalized, sort_keys=True),
        json.dumps(provenance, sort_keys=True),
        fid.tobytes(),
        (np.arange(acquisition['points'], dtype=np.float64) * acquisition['dwell_s']).tobytes(),
        event_bytes,
        event_shape,
        history_bytes,
        history_shape,
        np.asarray(times, dtype=np.float64).tobytes(),
        ('initial', *(e['id'] for e in normalized['events'])),
        spin_ids)

def inspect(result, event_index, *, cycle=None, position=None):
    if type(result) is not SimulationResult or type(event_index) is not int or (not 0 <= event_index < len(result.event_ids)):
        raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'Select an existing event index')
    normalized = result.project
    if cycle is None and position is None:
        density = result.event_states[event_index]
        scope = result.provenance['state_scope']
    else:
        if type(cycle) is not int or type(position) is not int or (not 0 <= cycle < len(normalized['phase_cycle'])) or (not 0 <= position < len(normalized['ensemble']['positions_m'])):
            raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'Select both an existing cycle and spatial position')
        density = result.trajectory_states[cycle, position, event_index]
        scope = 'Individual coherent spatial/cycle trajectory; no pathway projection'
        if 'dynamics' in normalized:
            scope = 'Individual spatial/cycle total site deviation under open dynamics; not a pure trajectory or pathway'
    trace = np.trace(density)
    return {'event_id': result.event_ids[event_index],
        'event_index': event_index,
        'time_s': float(result.event_times_s[event_index]),
        'state_scope': scope,
        'dimension': len(density),
        'trace': {'real': float(trace.real), 'imag': float(trace.imag)},
        'norm_squared': float(np.vdot(density, density).real),
        'hermiticity_error': float(np.max(np.abs(density - density.conj().T))),
        'density_real': density.real.tolist(),
        'density_imag': density.imag.tolist(),
        'product_operators': decompose(density, result.spin_ids),
        'coherences': coherences(density, normalized['spins'])}

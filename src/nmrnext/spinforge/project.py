"""Finite schema-1 SpinForge projects. JSON is data, never executable code."""
import json
import math
import os
from pathlib import Path
from types import MappingProxyType
from ..errors import NMRNextError
MAX_PROJECT_BYTES = 1 << 20
MAX_SPINS = 4
MAX_EVENTS = 128
MAX_POINTS = 4096
MAX_MEMORY_BYTES = 128 << 20
MAX_WORK = 200000000
# IUPAC Recommendations 2001, Table 1, gamma in rad s^-1 T^-1.
# https://publications.iupac.org/publications/pac/2001/pdf/7311x1795.pdf
GAMMA_RAD_S_T = MappingProxyType({'1H': 267522128.0, '13C': 67282840.0, '15N': -27126180.4, '19F': 251814800.0, '31P': 108394000.0})
GAMMA_HZ_T = MappingProxyType({isotope: gamma / (2 * math.pi) for isotope, gamma in GAMMA_RAD_S_T.items()})

def _fail(message, code='INVALID_SPINFORGE_PROJECT'):
    raise NMRNextError(code, message)

def _keys(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        _fail('Missing or unknown project fields')

def _number(value, name, maximum=1000000.0, minimum=None):
    if type(value) not in (int, float) or abs(value) > maximum or (not math.isfinite(value)) or (minimum is not None and value < minimum):
        _fail(f'{name} must be finite and within its declared bounds')
    return float(value)

def _list(value, name, maximum, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        _fail(f'{name} requires {minimum}..{maximum} entries')

def _text(value, name, maximum=128):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        _fail(f'Invalid {name}')

def _channels(channels, ids):
    _list(channels, 'RF channels', MAX_SPINS, 1)
    seen = set()
    for channel in channels:
        _keys(channel, {'spin', 'nutation_hz', 'phase_deg'})
        if channel['spin'] not in ids or channel['spin'] in seen:
            _fail('RF channels must name distinct existing spins')
        seen.add(channel['spin'])
        _number(channel['nutation_hz'], 'calibrated nutation Hz')
        _number(channel['phase_deg'], 'RF phase', 360000.0)

def _validate_project(project, *, max_memory_bytes=MAX_MEMORY_BYTES, max_work=MAX_WORK):
    """Return a detached normalized project after scalar admission checks.

    The work/memory policy bounds dense arrays and retained histories; it is
    not a whole-process RSS limit. Validation allocates no spin matrices.
    """
    _keys(project,
        {'schema_version', 'kind', 'name', 'spins', 'couplings', 'initial', 'events', 'acquisition'},
        {'description', 'ensemble', 'phase_cycle', 'references', 'dynamics'})
    if project['schema_version'] != '1' or project['kind'] != 'spinforge_project':
        _fail('Expected spinforge_project schema 1')
    _text(project['name'], 'project name')
    if 'description' in project:
        _text(project['description'], 'description', 4096)
    spins = project['spins']
    _list(spins, 'spins', MAX_SPINS, 1)
    references = project.get('references', {})
    if not isinstance(references, dict) or set(references) - set(GAMMA_HZ_T):
        _fail('References must name supported isotopes')
    for reference in references.values():
        _keys(reference, {'observation_mhz', 'carrier_ppm'})
        _number(reference['observation_mhz'], 'positive observation MHz', 1e6, 1e-9)
        _number(reference['carrier_ppm'], 'carrier ppm')
    ids = []
    spin_offsets = []
    for spin in spins:
        _keys(spin, {'id', 'isotope'}, {'offset_hz', 'shift_ppm'})
        _text(spin['id'], 'spin ID', 32)
        if spin['id'] in ids:
            _fail('Spin IDs must be unique')
        ids.append(spin['id'])
        if not isinstance(spin['isotope'], str) or spin['isotope'] not in GAMMA_HZ_T:
            _fail('Only declared spin-1/2 isotopes are supported')
        if ('offset_hz' in spin) == ('shift_ppm' in spin):
            _fail('Each spin requires exactly one of offset_hz or shift_ppm')
        if 'shift_ppm' in spin:
            if spin['isotope'] not in references:
                _fail('Chemical shifts require an explicit matching isotope reference')
            reference = references[spin['isotope']]
            shift = _number(spin['shift_ppm'], 'chemical shift ppm')
            offset = (shift-reference['carrier_ppm'])*reference['observation_mhz']
        else:
            offset = spin['offset_hz']
        spin_offsets.append(_number(offset, 'signed Hamiltonian offset Hz'))
    _list(project['couplings'], 'couplings', MAX_SPINS * (MAX_SPINS - 1) // 2)
    pairs = set()
    for coupling in project['couplings']:
        _keys(coupling, {'spins', 'j_hz', 'model'})
        pair = coupling['spins']
        if not isinstance(pair, list) or len(pair) != 2 or any((s not in ids for s in pair)) or (pair[0] == pair[1]):
            _fail('Coupling requires two distinct existing spins')
        key = tuple(sorted(pair))
        if key in pairs:
            _fail('Duplicate coupling pair')
        pairs.add(key)
        _number(coupling['j_hz'], 'signed J Hz', 100000.0)
        if coupling['model'] not in ('weak', 'isotropic'):
            _fail('Unsupported coupling model')
    _list(project['initial'], 'initial product terms', 256, 1)
    for term in project['initial']:
        _keys(term, {'coefficient', 'operators'})
        _number(term['coefficient'], 'initial coefficient', 100.0)
        operators = term['operators']
        if not isinstance(operators, dict) or not operators or set(operators) - set(ids) or any((v not in ('x', 'y', 'z') for v in operators.values())):
            _fail('Initial terms require explicit Cartesian spin operators')
    events = project['events']
    _list(events, 'events', MAX_EVENTS)
    event_ids = set()
    event_spins = {}
    steps = 0
    duration = 0.0
    for event in events:
        if not isinstance(event, dict):
            _fail('Each event must be an object')
        kind = event.get('kind')
        fields = {'pulse': {'rotations'},
            'delay': {'duration_s'},
            'gradient': {'duration_s', 'strength_T_per_m'},
            'irradiation': {'duration_s', 'channels'},
            'shaped': {'segments'}}
        if not isinstance(kind, str) or kind not in fields:
            _fail('Unsupported event; relaxation/exchange and arbitrary code are not supported')
        _keys(event, {'id', 'kind'} | fields[kind])
        _text(event['id'], 'event ID', 64)
        if event['id'] in event_ids or event['id'] == 'initial':
            _fail('Event IDs must be unique and not initial')
        event_ids.add(event['id'])
        targets = set()
        steps += 1
        if kind == 'pulse':
            _list(event['rotations'], 'simultaneous rotations', MAX_SPINS, 1)
            for rotation in event['rotations']:
                _keys(rotation, {'spin', 'angle_deg', 'phase_deg'})
                if rotation['spin'] not in ids or rotation['spin'] in targets:
                    _fail('Simultaneous rotations need distinct spins')
                targets.add(rotation['spin'])
                _number(rotation['angle_deg'], 'calibrated rotation angle', 360000.0)
                _number(rotation['phase_deg'], 'rotation phase', 360000.0)
        elif kind == 'shaped':
            _list(event['segments'], 'piecewise constant shape segments', 256, 1)
            steps += len(event['segments']) - 1
            for segment in event['segments']:
                _keys(segment, {'duration_s', 'channels'})
                duration += _number(segment['duration_s'], 'segment duration', 10.0, 1e-09)
                _channels(segment['channels'], ids)
                targets.update((c['spin'] for c in segment['channels']))
        else:
            duration += _number(event['duration_s'], 'duration', 10.0, 0.0)
            if kind == 'gradient':
                _number(event['strength_T_per_m'], 'gradient strength', 10.0)
            if kind == 'irradiation':
                _channels(event['channels'], ids)
                targets.update((c['spin'] for c in event['channels']))
        event_spins[event['id']] = targets
    if duration > 60.0 or steps > 2048:
        _fail('Sequence exceeds duration/segment limit', 'SPINFORGE_RESOURCE_LIMIT')
    acq = project['acquisition']
    _keys(acq, {'spin', 'points', 'dwell_s', 'receiver_phase_deg', 'decouple'})
    if acq['spin'] not in ids:
        _fail('Acquisition must name an existing spin')
    if type(acq['points']) is not int or not 2 <= acq['points'] <= MAX_POINTS:
        _fail('Acquisition requires 2..4096 points')
    _number(acq['dwell_s'], 'dwell seconds', 1.0, 1e-09)
    _number(acq['receiver_phase_deg'], 'receiver phase', 360000.0)
    decouple = acq['decouple']
    if not isinstance(decouple, list) or any((s not in ids for s in decouple)) or len(set(decouple)) != len(decouple):
        _fail('Invalid ideal decoupling spin list')
    isotope = {s['id']: s['isotope'] for s in spins}
    if any((isotope[s] == isotope[acq['spin']] for s in decouple)):
        _fail('Only ideal heteronuclear acquisition decoupling is supported')
    if any((c['model'] != 'weak' and set(c['spins']) & set(decouple) for c in project['couplings'])):
        _fail('Ideal decoupling is qualified only for weak heteronuclear J terms')
    ensemble = project.get('ensemble', {'positions_m': [0.0], 'weights': [1.0]})
    _keys(ensemble, {'positions_m', 'weights'})
    _list(ensemble['positions_m'], 'spatial positions', 33, 1)
    _list(ensemble['weights'], 'spatial weights', 33, 1)
    if len(ensemble['positions_m']) != len(ensemble['weights']):
        _fail('Spatial position/weight lengths differ')
    for value in ensemble['positions_m']:
        _number(value, 'position metres', 0.1)
    for value in ensemble['weights']:
        _number(value, 'spatial weight', 1000000.0, 0.0)
    if sum(ensemble['weights']) <= 0:
        _fail('Spatial weights must have positive total')
    cycles = project.get('phase_cycle', [{'weight': 1.0, 'receiver_phase_deg': 0.0, 'phase_offsets_deg': {}}])
    _list(cycles, 'phase cycle rows', 16, 1)
    for cycle in cycles:
        _keys(cycle, {'weight', 'receiver_phase_deg', 'phase_offsets_deg'})
        _number(cycle['weight'], 'cycle weight', 1000000.0)
        _number(cycle['receiver_phase_deg'], 'cycle receiver phase', 360000.0)
        offsets = cycle['phase_offsets_deg']
        if not isinstance(offsets, dict) or set(offsets) - event_ids:
            _fail('Phase offsets must refer to existing RF events')
        for event_id, channels in offsets.items():
            if not isinstance(channels, dict) or set(channels) - event_spins[event_id]:
                _fail('Phase cycle names a spin not irradiated in that event')
            for value in channels.values():
                _number(value, 'cycle RF phase', 360000.0)
    if sum((abs(c['weight']) for c in cycles)) <= 0:
        _fail('Phase-cycle absolute weights must have positive total')
    dynamics = project.get('dynamics')
    if 'dynamics' in project:
        _validate_dynamics(dynamics, ids)
    plan = _admission(len(spins), len(events), steps, acq['points'], len(ensemble['weights']), len(cycles), dynamics)
    if plan['estimated_memory_bytes'] > max_memory_bytes or plan['estimated_work'] > max_work:
        _fail('Dense simulation exceeds declared work/memory policy', 'SPINFORGE_RESOURCE_LIMIT')
    raw = json.dumps(project, allow_nan=False, separators=(',', ':'))
    if len(raw.encode('utf-8')) > MAX_PROJECT_BYTES:
        _fail('Project exceeds 1 MiB')
    result = json.loads(raw)
    for spin, offset in zip(result['spins'], spin_offsets):
        spin.pop('shift_ppm', None)
        spin['offset_hz'] = offset
    result['ensemble'] = json.loads(json.dumps(ensemble))
    result['phase_cycle'] = json.loads(json.dumps(cycles))
    result['ensemble']['weights'] = _normalize(result['ensemble']['weights'])
    cycle_weights = _normalize([c['weight'] for c in result['phase_cycle']])
    for cycle, weight in zip(result['phase_cycle'], cycle_weights):
        cycle['weight'] = weight
    return result

def _normalize(weights):
    total = math.fsum((abs(weight) for weight in weights))
    if total == 1.0:
        return list(weights)
    result = [weight / total for weight in weights]
    largest = max(range(len(result)), key=lambda index: abs(result[index]))
    remainder = 1.0 - math.fsum((abs(value) for index, value in enumerate(result) if index != largest))
    result[largest] = math.copysign(remainder, result[largest])
    return result

def _json_structure(value, depth=0, budget=None):
    """Bound recursion and reject non-JSON objects before any schema work."""
    if budget is None:
        budget = [100000]
    budget[0] -= 1
    if depth > 12 or budget[0] < 0:
        _fail('Project nesting or element budget exceeded')
    if type(value) is dict:
        if len(value) > 4096:
            _fail('Project object exceeds field budget')
        for key, item in value.items():
            if type(key) is not str or len(key) > 128:
                _fail('JSON keys must be bounded strings')
            _json_structure(item, depth + 1, budget)
    elif type(value) is list:
        if len(value) > 4096:
            _fail('Project list exceeds entry budget')
        for item in value:
            _json_structure(item, depth + 1, budget)
    elif type(value) is str:
        if len(value) > 4096:
            _fail('Project string exceeds length budget')
    elif type(value) in (int, float):
        _number(value, 'JSON number', 1000000000000.0)
    else:
        _fail('Only finite schema-1 JSON data is accepted')

def validate_project(project, *, max_memory_bytes=MAX_MEMORY_BYTES, max_work=MAX_WORK):
    """Validate and detach JSON; optional resource ceilings may only decrease."""
    for value, ceiling in ((max_memory_bytes, MAX_MEMORY_BYTES), (max_work, MAX_WORK)):
        if type(value) is not int or not 0 < value <= ceiling:
            _fail('Resource ceilings must be positive integers no larger than defaults')
    try:
        _json_structure(project)
        return _validate_project(project, max_memory_bytes=max_memory_bytes, max_work=max_work)
    except NMRNextError:
        raise
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise NMRNextError('INVALID_SPINFORGE_PROJECT', 'Malformed finite project JSON') from exc

def _validate_dynamics(dynamics, spin_ids):
    """Scalar-only admission of the explicit infinite-temperature model."""
    _keys(dynamics, {'model', 'relaxation'}, {'exchange'})
    if dynamics['model'] != 'local_unital_lindblad_v1' or len(spin_ids) > 2:
        _fail('Open dynamics supports local_unital_lindblad_v1 on one or two spins only')
    _list(dynamics['relaxation'], 'local relaxation entries', len(spin_ids))
    seen = set()
    for entry in dynamics['relaxation']:
        _keys(entry, {'spin', 't1_s', 't2_s'})
        if entry['spin'] not in spin_ids or entry['spin'] in seen:
            _fail('Relaxation entries require distinct existing spins')
        seen.add(entry['spin'])
        t1 = _number(entry['t1_s'], 'T1 seconds', 1e6, 1e-5)
        t2 = _number(entry['t2_s'], 'T2 seconds', 1e6, 1e-5)
        if t2 > 2*t1:
            _fail('Complete positivity requires T2 <= 2*T1')
    if 'exchange' not in dynamics:
        return
    exchange = dynamics['exchange']
    _keys(exchange, {'k_ab_per_s', 'k_ba_per_s', 'offsets_b_hz', 'initial_populations'})
    for field in ('k_ab_per_s', 'k_ba_per_s'):
        _number(exchange[field], field, 1e5, 0.)
    _keys(exchange['offsets_b_hz'], set(spin_ids))
    for offset in exchange['offsets_b_hz'].values():
        _number(offset, 'absolute site B offset Hz')
    populations = exchange['initial_populations']
    _list(populations, 'explicit A/B initial populations', 2, 2)
    for population in populations:
        _number(population, 'site population', 1., 0.)
    if abs(math.fsum(populations)-1.) > 1e-12:
        _fail('Initial A/B populations must sum to one')


def _admission(spins, events, steps, points, positions, cycles, dynamics=None):
    dimension = 2 ** spins
    history = cycles * positions * (events + 1) * dimension ** 2 * 16
    plan = {'dimension': dimension,
        'estimated_memory_bytes': 2 * history + 64 * dimension ** 2 * 32 + (events + 1) * dimension ** 2 * 32 + cycles * points * 64 + (4 << 20),
        'estimated_work': cycles * positions * (steps + points) * dimension ** 3 * 4,
        'max_memory_bytes': MAX_MEMORY_BYTES,
        'max_work': MAX_WORK,
        'cache_entries': 64,
        'scope': 'Dense working arrays and history accounting; not process RSS'}
    if dynamics is not None:
        sites = 2 if 'exchange' in dynamics else 1
        liouville = sites*dimension**2
        site_history = history*sites
        plan.update(
            liouville_dimension=liouville,
            sites=sites,
            cache_entries=32,
            estimated_memory_bytes=plan['estimated_memory_bytes'] + 2*site_history
                + 80*liouville**2*16 + (events+1)*sites*32,
            estimated_work=cycles*positions*((steps+1)*liouville**3*64 + points*liouville**2*8),
            scope='Dense Liouvillian/expm working arrays, bounded caches and total/site histories; not process RSS',
        )
    return plan

def resource_plan(project, *, max_memory_bytes=MAX_MEMORY_BYTES, max_work=MAX_WORK):
    p = validate_project(project, max_memory_bytes=max_memory_bytes, max_work=max_work)
    steps = sum((len(e['segments']) if e['kind'] == 'shaped' else 1 for e in p['events']))
    plan = _admission(len(p['spins']),
        len(p['events']),
        steps,
        p['acquisition']['points'],
        len(p['ensemble']['weights']),
        len(p['phase_cycle']),
        p.get('dynamics'))
    plan.update(max_memory_bytes=max_memory_bytes, max_work=max_work)
    return plan

def read_project_json(path):
    """Read bounded finite JSON without selecting a 1D or States schema."""

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                _fail('Duplicate JSON field')
            result[key] = value
        return result
    try:
        with Path(path).open('rb') as stream:
            raw = stream.read(MAX_PROJECT_BYTES + 1)
        if len(raw) > MAX_PROJECT_BYTES:
            _fail('Project exceeds 1 MiB')
        value = json.loads(raw, object_pairs_hook=unique)
    except (OSError, TypeError, ValueError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, NMRNextError):
            raise
        raise NMRNextError('INVALID_SPINFORGE_PROJECT', 'Cannot load finite project JSON') from exc
    _json_structure(value)
    return value


def load_project(path):
    return validate_project(read_project_json(path))


def save_project(project, path):
    value = validate_project(project)
    raw = (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()
    if len(raw) > MAX_PROJECT_BYTES:
        _fail('Serialized project exceeds 1 MiB')
    try:
        with Path(path).open('xb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise NMRNextError('OUTPUT_EXISTS', 'Project destination exists') from exc
    except (OSError, TypeError, ValueError) as exc:
        raise NMRNextError('SPINFORGE_WRITE_FAILED', 'Cannot write project') from exc
    return value

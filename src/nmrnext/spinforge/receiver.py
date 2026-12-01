"""Explicit synthetic receiver noise after physical ensemble/scan averaging."""
import hashlib
import json
import math

import numpy as np

from ..errors import NMRNextError
from ..model import Axis, Dataset
from .project import MAX_MEMORY_BYTES, validate_project


def _invalid(message):
    raise NMRNextError('INVALID_SPINFORGE_NOISE', message)


def _fresh_simulation(dataset):
    if type(dataset) is not Dataset:
        _invalid('Receiver noise requires a complete SpinForge Dataset')
    if (len(dataset.axes) not in (1, 2) or dataset.data.dtype != np.dtype('float64')
            or any(axis.domain != 'time' or axis.role != 'spectral' for axis in dataset.axes)
            or dataset.complex_axes != tuple(axis.id for axis in dataset.axes)):
        _invalid('Receiver noise requires all complex time-domain components before processing')
    metadata, provenance = dataset.metadata, dataset.provenance
    if metadata.get('synthetic') is not True or len(provenance) != 1:
        _invalid('Only a fresh simulated FID with its original provenance is supported')
    if len(dataset.axes) == 1:
        record = metadata.get('spinforge')
        if type(record) is not dict:
            _invalid('Missing SpinForge source record')
        project = validate_project(record.get('project'))
        digest = hashlib.sha256(json.dumps(project, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        simulation = record.get('simulation')
        if (type(simulation) is not dict or simulation.get('implementation') not in
                ('spinforge.dense/1', 'spinforge.local_unital_lindblad/1')
                or record.get('project_sha256') != digest
                or provenance != [{'operation': {'op': 'spinforge_simulate', 'version': '1', 'project_sha256': digest}, 'model': simulation}]):
            _invalid('SpinForge project or simulation provenance is inconsistent')
        acquisition = project['acquisition']
        spin = next(spin for spin in project['spins'] if spin['id'] == acquisition['spin'])
        reference = project.get('references', {}).get(spin['isotope'])
        axes = (Axis('t', acquisition['points'], label=spin['id'], nucleus=spin['isotope'],
                     step=acquisition['dwell_s'], dwell_seconds=acquisition['dwell_s'],
                     observation_mhz=reference['observation_mhz'] if reference else None,
                     reference_ppm=reference['carrier_ppm'] if reference else None),)
        if dataset.axes != axes:
            _invalid('Time axes do not match the simulated acquisition')
    else:
        from .states import validate_states_project
        project = validate_states_project(metadata.get('spinforge_states_project'))
        digest = hashlib.sha256(json.dumps(project, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        simulation = metadata.get('spinforge_states')
        if (type(simulation) is not dict or simulation.get('implementation') != 'spinforge.states/1'
                or simulation.get('source_project_sha256') != digest
                or provenance != [{'source': 'spinforge_states', 'source_project_sha256': digest,
                                   'encoding': 'states', 'component_order': ['RR', 'IR', 'RI', 'II']}]):
            _invalid('States project or simulation provenance is inconsistent')
        references = project.get('references', {})
        for axis, spin, points, dwell in (
                (dataset.axes[0], 'N', project['indirect']['points'], project['indirect']['dwell_s']),
                (dataset.axes[1], 'H', project['acquisition']['points'], project['acquisition']['dwell_s'])):
            isotope = '15N' if spin == 'N' else '1H'
            reference = references.get(isotope)
            expected = Axis(
                spin, points, role='spectral', domain='time',
                label='15N indirect' if spin == 'N' else '1H direct',
                nucleus=isotope, unit='s', start=0., step=dwell,
                encoding='states' if spin == 'N' else 'complex',
                time_origin_seconds=0., dwell_seconds=dwell,
                observation_mhz=reference['observation_mhz'] if reference else None,
                reference_ppm=reference['carrier_ppm'] if reference else None,
            )
            if axis != expected:
                _invalid('Time axes do not match the simulated States acquisition')
    return metadata, provenance, digest


def add_receiver_noise(dataset, *, sigma, seed, memory_bytes=MAX_MEMORY_BYTES):
    """Add iid Gaussian noise with std ``sigma`` per stored real component.

    PCG64 uses the explicit uint64 seed. Draw order is C-order over the entire
    float64 tensor: channel first, then logical axes, last axis varying fastest.
    Each complex pair has E|noise|^2=2*sigma^2. This is modeled receiver noise,
    not a measurement of instrument noise or noise inside physical scans.
    Sigma zero returns the validated input unchanged, without RNG draws.
    """
    if type(sigma) not in (int, float) or not 0 <= sigma <= 1e6 or not math.isfinite(sigma):
        _invalid('sigma must be finite within 0..1e6 normalized signal units')
    if type(seed) is not int or not 0 <= seed < 2**64:
        _invalid('seed must be an unsigned 64-bit integer')
    if type(memory_bytes) is not int or not 0 < memory_bytes <= MAX_MEMORY_BYTES:
        _invalid('memory_bytes must be a positive integer no larger than 128 MiB')
    metadata, provenance, digest = _fresh_simulation(dataset)
    metadata_bytes = len(json.dumps([metadata, provenance], allow_nan=False).encode())
    estimated = 3*dataset.data.nbytes + 4*metadata_bytes + (4 << 20)
    if estimated > memory_bytes:
        raise NMRNextError('SPINFORGE_RESOURCE_LIMIT', 'Receiver-noise allocation exceeds the declared memory budget')
    if sigma == 0:
        return dataset
    rng = np.random.Generator(np.random.PCG64(seed))
    noisy = rng.standard_normal(dataset.data.shape, dtype=np.float64)
    noisy *= float(sigma)
    noisy += dataset.data
    record = {
        'op': 'spinforge_receiver_noise', 'version': '1', 'model': 'iid real Gaussian receiver components',
        'sigma_per_real_component': float(sigma), 'seed_uint64': seed, 'bit_generator': 'PCG64',
        'numpy_version': np.__version__, 'draw_order': 'C-order over stored channel-first float64 tensor',
        'component_shape': list(dataset.data.shape), 'complex_axes': list(dataset.complex_axes),
        'stage': 'After physical ensemble/phase-cycle receiver averaging; before Fourier transform',
        'source_project_sha256': digest, 'estimated_memory_bytes': estimated,
        'variance_per_complex_pair': 2*float(sigma)**2,
    }
    metadata['spinforge_receiver_noise'] = record
    provenance.append({'operation': record})
    return Dataset(noisy, dataset.axes, dataset.complex_axes, metadata=metadata, provenance=provenance)

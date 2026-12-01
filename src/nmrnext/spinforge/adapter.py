"""Lossless bridge from the declared simulator receiver to SpinFlow datasets."""
import hashlib
import json

import numpy as np

from ..errors import NMRNextError
from ..model import Axis, Dataset
from ..operations import run_operations
from .engine import SimulationResult
from .project import validate_project


def result_to_dataset(result):
    """Preserve the complex FID as real/imaginary float64 channels in seconds.

    Offsets are signed Hz relative to the model carrier. No absolute field or
    ppm calibration is inferred, and no conjugation, scaling or phase is added.
    """
    if not isinstance(result, SimulationResult):
        from .states import StatesResult, states_dataset
        if type(result) is StatesResult:
            return states_dataset(result)
        raise NMRNextError('INVALID_SPINFORGE_RESULT', 'Expected a complete SpinForge simulation result')
    project = validate_project(result.project)
    acquisition = project['acquisition']
    spin = next(s for s in project['spins'] if s['id'] == acquisition['spin'])
    fid = result.fid
    if fid.shape != (acquisition['points'],):
        raise NMRNextError('INVALID_SPINFORGE_RESULT', 'FID length differs from its project')
    encoded = json.dumps(project, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    digest = hashlib.sha256(encoded).hexdigest()
    simulation = result.provenance
    reference = project.get('references', {}).get(spin['isotope'])
    axis = Axis('t', len(fid), label=spin['id'], nucleus=spin['isotope'],
                step=acquisition['dwell_s'], dwell_seconds=acquisition['dwell_s'],
                observation_mhz=reference['observation_mhz'] if reference else None,
                reference_ppm=reference['carrier_ppm'] if reference else None)
    return Dataset(np.stack((fid.real, fid.imag)), [axis], ['t'],
                   metadata={'synthetic': True, 'spinforge': {
                       'project': project, 'project_sha256': digest,
                       'simulation': simulation, 'frequency_reference': ('explicit isotope carrier ppm and observation MHz'
                         if reference else 'signed offset Hz from model carrier; ppm uncalibrated')}},
                   provenance=[{'operation': {'op': 'spinforge_simulate', 'version': '1',
                                              'project_sha256': digest},
                                'model': simulation}])


def spectrum_dataset(result, *, backend='numpy', threads=1, memory_bytes=256 << 20):
    """Apply SpinFlow's existing unnormalized forward FFT to the exact FID."""
    dataset = result_to_dataset(result)
    return run_operations(dataset, [{'op': 'fft', 'axis': a.id} for a in reversed(dataset.axes)], backend=backend,
                          threads=threads, memory_bytes=memory_bytes)

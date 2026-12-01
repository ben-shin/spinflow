"""Exact complex bridge through SpinFlow's actual native file and FFT paths."""
import hashlib
import json

import numpy as np
import pytest

from nmrnext.io import read_dataset, write_dataset
from nmrnext.errors import NMRNextError
from nmrnext.spinforge.engine import simulate
from nmrnext.spinforge.library import example_project


def test_complex_fid_and_native_metadata_roundtrip(tmp_path):
    from nmrnext.spinforge.adapter import result_to_dataset
    result = simulate(example_project())
    dataset = result_to_dataset(result)
    np.testing.assert_array_equal(dataset.data[0], result.fid.real)
    np.testing.assert_array_equal(dataset.data[1], result.fid.imag)
    assert dataset.complex_axes == ('t',)
    axis = dataset.axes[0]
    assert axis.nucleus == '15N' and axis.domain == 'time' and axis.unit == 's'
    assert axis.step == result.project['acquisition']['dwell_s']
    np.testing.assert_array_equal(dataset.coordinates('t'), result.times_s)
    meta = dataset.metadata['spinforge']
    assert meta['project'] == result.project
    assert meta['simulation'] == result.provenance
    digest = hashlib.sha256(json.dumps(result.project, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    assert meta['project_sha256'] == digest
    assert dataset.metadata['synthetic'] is True
    target = tmp_path / 'fid.nmrh5'
    write_dataset(dataset, target, format='native')
    restored = read_dataset(target)
    np.testing.assert_array_equal(restored.data, dataset.data)
    assert restored.to_metadata() == dataset.to_metadata()


@pytest.mark.parametrize('backend', ['numpy', 'native'])
def test_existing_fft_signed_bin_phase_and_unnormalized_amplitude(backend):
    from nmrnext.spinforge.adapter import spectrum_dataset
    project = example_project('single-spin')
    project['acquisition'].update(points=256)
    result = simulate(project)
    spectrum = spectrum_dataset(result, backend=backend)
    f, z = result.spectrum()
    np.testing.assert_array_equal(spectrum.coordinates('t'), f)
    np.testing.assert_allclose(spectrum.data[0] + 1j*spectrum.data[1], z, rtol=2e-12, atol=2e-12)
    assert np.argmax(abs(z)) == 144
    np.testing.assert_allclose(z[144], 256, rtol=2e-12, atol=2e-12)
    assert spectrum.provenance[-1]['operation']['op'] == 'fft'


def test_adapter_rejects_unqualified_indirect_project():
    from nmrnext.spinforge.adapter import result_to_dataset
    # A forged result must never silently shed an indirect sampling declaration.
    class IndirectResult:
        project = {'indirect': {'points': 8}}
    with pytest.raises(NMRNextError, match='complete SpinForge'):
        result_to_dataset(IndirectResult())


def test_explicit_negative_nitrogen_ppm_survives_native_fft(tmp_path):
    from nmrnext.spinforge.adapter import result_to_dataset, spectrum_dataset
    project = example_project()
    project['references'] = {'15N': {'observation_mhz': 60., 'carrier_ppm': 120.}}
    project['spins'][1].pop('offset_hz')
    project['spins'][1]['shift_ppm'] = 120. - 125./60.
    result = simulate(project)
    dataset = result_to_dataset(result)
    axis = dataset.axes[0]
    assert (axis.observation_mhz, axis.reference_ppm, axis.reference_hz) == (60., 120., 0.)
    spectrum = spectrum_dataset(result, backend='native')
    peak = np.argmax(np.hypot(*spectrum.data))
    assert spectrum.coordinates('t')[peak] == -125.
    assert spectrum.coordinates('t', unit='ppm')[peak] == pytest.approx(120.-125./60.)
    target = tmp_path/'calibrated.nmrh5'
    write_dataset(spectrum, target, format='native')
    reopened = read_dataset(target)
    assert reopened.to_metadata() == spectrum.to_metadata()
    assert reopened.metadata['spinforge']['project']['references'] == project['references']


def test_shared_facade_preserves_states_project_and_four_channels():
    from nmrnext.spinforge import example_project as shared_example, simulate as shared_simulate
    from nmrnext.spinforge import result_to_dataset, spectrum_dataset
    project = shared_example('hsqc-states')
    project['indirect']['points'] = 8
    project['acquisition']['points'] = 16
    result = shared_simulate(project)
    source = result_to_dataset(result)
    assert source.data.shape == (4, 8, 16)
    assert source.complex_axes == ('N', 'H')
    assert result.project['indirect'] == project['indirect']
    assert all(a.domain == 'frequency' for a in spectrum_dataset(result).axes)

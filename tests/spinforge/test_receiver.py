"""Deterministic post-receiver noise contracts, separate from spin physics."""
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pytest

from nmrnext.errors import NMRNextError
from nmrnext.model import Axis, Dataset
from nmrnext.operations import run_operations
from nmrnext.spinforge import example_project, result_to_dataset, simulate
from nmrnext.spinforge.receiver import add_receiver_noise


def source(points=64):
    project = example_project('single-spin')
    project['acquisition']['points'] = points
    return result_to_dataset(simulate(project))


def test_receiver_seed_draw_order_reproducibility_and_zero_identity():
    original = source()
    before = original.data.tobytes(), original.metadata, original.provenance
    first = add_receiver_noise(original, sigma=.1, seed=109)
    second = add_receiver_noise(original, sigma=.1, seed=109)
    expected = np.random.Generator(np.random.PCG64(109)).standard_normal(original.data.shape)*.1 + original.data
    np.testing.assert_array_equal(first.data, expected)
    np.testing.assert_array_equal(first.data, second.data)
    assert first.metadata == second.metadata
    assert first.provenance == second.provenance
    assert add_receiver_noise(original, sigma=0., seed=109) is original
    assert before == (original.data.tobytes(), original.metadata, original.provenance)
    assert not np.array_equal(first.data, add_receiver_noise(original, sigma=.1, seed=110).data)
    with pytest.raises(ValueError):
        first.data.setflags(write=True)
    with pytest.raises(NMRNextError):
        add_receiver_noise(first, sigma=.1, seed=109)


def test_independent_real_imaginary_streams_and_complex_variance():
    original = source(4096)
    noise = add_receiver_noise(original, sigma=.2, seed=173).data-original.data
    assert abs(noise.mean()) < .01
    np.testing.assert_allclose(noise.var(axis=1), [.04, .04], atol=0., rtol=.08)
    assert abs(np.corrcoef(noise)[0, 1]) < .06
    assert abs(np.mean(noise[0]**2+noise[1]**2)-.08) < .0064


def test_all_four_states_components_use_one_declared_c_order_stream():
    project = example_project('hsqc-states')
    project['indirect']['points'] = 3
    project['acquisition']['points'] = 8
    original = result_to_dataset(simulate(project))
    noisy = add_receiver_noise(original, sigma=.03, seed=2**64-1)
    expected = np.random.Generator(np.random.PCG64(2**64-1)).standard_normal((4, 3, 8))*.03+original.data
    np.testing.assert_array_equal(noisy.data, expected)
    assert all(np.any(noisy.data[index] != original.data[index]) for index in range(4))


def test_invalid_sigma_seed_budget_and_input_provenance_are_rejected():
    original = source()
    for sigma in (-1., float('nan'), float('inf'), True, '1'):
        with pytest.raises(NMRNextError):
            add_receiver_noise(original, sigma=sigma, seed=1)
    for seed in (-1, 2**64, 1.5, True, None):
        with pytest.raises(NMRNextError):
            add_receiver_noise(original, sigma=.1, seed=seed)
    with patch('nmrnext.spinforge.receiver.np.random.PCG64', side_effect=AssertionError('allocated')):
        with pytest.raises(NMRNextError) as caught:
            add_receiver_noise(original, sigma=.1, seed=1, memory_bytes=1)
        assert caught.value.code == 'SPINFORGE_RESOURCE_LIMIT'
    real = Dataset(np.zeros((1, 8)), [Axis('t', 8, encoding='real')])
    experimental = Dataset(original.data, original.axes, original.complex_axes)
    frequency = run_operations(original, [{'op': 'fft', 'axis': 't'}], backend='numpy')
    altered = Dataset(original.data, [replace(original.axes[0], step=.0009)], original.complex_axes,
                      original.metadata, original.provenance)
    for invalid in (None, real, experimental, frequency, altered):
        with pytest.raises(NMRNextError):
            add_receiver_noise(invalid, sigma=.1, seed=1)


def test_noise_is_transformed_by_existing_fft_after_addition():
    original = source()
    noisy = add_receiver_noise(original, sigma=.1, seed=91)
    spectrum = run_operations(noisy, [{'op': 'fft', 'axis': 't'}], backend='numpy')
    expected = np.fft.fftshift(np.fft.fft(noisy.data[0]+1j*noisy.data[1]))
    np.testing.assert_array_equal(spectrum.data, np.stack((expected.real, expected.imag)))
    assert spectrum.provenance[-2]['operation']['op'] == 'spinforge_receiver_noise'

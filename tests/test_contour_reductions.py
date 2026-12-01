"""Signed display blocks preserve scalar extrema, tails, and bounded views."""
from types import SimpleNamespace

import numpy as np
import pytest

from nmrnext._viewport import contour_frame, display_frame
from nmrnext.model import Axis, Dataset


@pytest.mark.parametrize('dtype', [np.float32, np.float64])
@pytest.mark.parametrize('shape,starts,stops,cap', [
    ((19, 23), (0, 0), (19, 23), 5),  # Both partial edges.
    ((20, 24), (1, 2), (19, 22), 5),  # Cropped, noncontiguous, partial row.
    ((20, 24), (2, 3), (18, 22), 5),  # Cropped, partial column.
    ((20, 24), (2, 2), (18, 22), 5),  # Cropped full blocks.
    ((1, 23), (0, 2), (1, 22), 5),
    ((19, 1), (2, 0), (18, 1), 5),
])
def test_contour_reductions_match_independent_scalar_blocks(dtype, shape, starts, stops, cap):
    values = np.random.default_rng(1234).normal(size=shape).astype(dtype)
    values[::2, ::3] = -0.
    values[1::2, 1::3] = 0.
    values.flat[0] = np.finfo(dtype).max
    values.flat[-1] = -np.finfo(dtype).tiny
    source = Dataset(values[None], tuple(Axis(name, size, domain='frequency', unit='Hz',
                                            step=step) for name, size, step in
                                        zip(('y', 'x'), shape, (-2., 3.))))
    before = source.data.tobytes()
    ranges = [sorted((axis.start + start * axis.step, axis.start + (stop - 1) * axis.step))
              for axis, start, stop in zip(source.axes, starts, stops)]
    frame = display_frame(source, 0, ranges)
    result = contour_frame(source, 0, frame, max_samples=cap)
    expected_positive = np.zeros(result.positive.shape, dtype=dtype)
    expected_negative = np.zeros(result.negative.shape, dtype=dtype)
    for y, x in np.ndindex(result.positive.shape):
        y0, x0 = starts[0] + y * result.strides[0], starts[1] + x * result.strides[1]
        block = values[y0:min(y0 + result.strides[0], stops[0]),
                       x0:min(x0 + result.strides[1], stops[1])]
        expected_positive[y, x] = max(0., max(float(v) for v in block.flat))
        expected_negative[y, x] = min(0., min(float(v) for v in block.flat))
    assert result.positive.tobytes() == expected_positive.tobytes()
    assert result.negative.tobytes() == expected_negative.tobytes()
    assert source.data.tobytes() == before
    assert not result.positive.flags.writeable and not result.negative.flags.writeable
    for actual in (result.positive, result.negative, *result.coordinates, *result.edges):
        assert not np.shares_memory(actual, source.data)


@pytest.mark.parametrize('zero', [0., -0.])
def test_contour_fallback_zero_ties_keep_positive_zero_bytes(zero):
    source = Dataset(np.full((1, 19, 23), zero), (Axis('y', 19), Axis('x', 23)))
    result = contour_frame(source, 0, display_frame(source, 0), max_samples=5)
    for actual in (result.positive, result.negative):
        assert actual.tobytes() == np.zeros(actual.shape, dtype=actual.dtype).tobytes()


def test_contour_partial_block_reshapes_share_source_storage():
    source = Dataset(np.arange(211 * 419, dtype=np.float32).reshape(1, 211, 419),
                     (Axis('y', 211), Axis('x', 419)))
    frame = display_frame(source, 0, [(3000., 207000.), (5000., 413000.)])
    source_array = source.data
    views = []

    class Tracked(np.ndarray):
        def reshape(self, *args, **kwargs):
            result = super().reshape(*args, **kwargs)
            views.append(np.shares_memory(result, source_array))
            return result

    proxy = SimpleNamespace(axes=source.axes, data=source_array.view(Tracked))
    result = contour_frame(proxy, 0, frame, max_samples=17)
    assert views and all(views)
    assert max(result.positive.shape) <= 17
    assert max(result.negative.shape) <= 17

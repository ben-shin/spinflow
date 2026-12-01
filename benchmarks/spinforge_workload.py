"""Reproduce bounded synthetic simulation→SpinFlow FFT→native output/hash.

No timing gate or speedup claim. Imports, setup, cleanup and checks are outside
the clock; validation, dense propagation, bridge, FFT, writing and rehash are in.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--example', default='inept-hn')
    parser.add_argument('--points', type=int, default=1024)
    parser.add_argument('--repeats', type=int, default=7)
    parser.add_argument('--backend', choices=['numpy', 'native'], default='numpy')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 21:
        parser.error('--repeats must be between 1 and 21')
    if args.output and (args.output.exists() or args.output.is_symlink()):
        parser.error('--output must be a new path')
    sys.path.insert(0, str(args.source_root.resolve()/'src'))
    import numpy as np
    import scipy
    import h5py
    from nmrnext.analysis import dataset_digest
    from nmrnext.io import read_dataset, write_dataset
    from nmrnext.spinforge import example_project, simulate, spectrum_dataset, resource_plan, validate_project
    project = example_project(args.example)
    project['acquisition']['points'] = args.points
    project = validate_project(project)
    plan = resource_plan(project)
    source_paths = [p for p in sorted((args.source_root/'src/nmrnext/spinforge').glob('*.py')) if p.name != 'gui.py']
    source_paths += [args.source_root/p for p in ('src/nmrnext/model.py', 'src/nmrnext/operations.py', 'src/nmrnext/io/__init__.py')]
    source_hashes = {p.relative_to(args.source_root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths}
    durations, hashes, scientific = [], [], []
    for trial in range(args.repeats + 1):
        with tempfile.TemporaryDirectory(prefix='spinforge-bench-') as directory:
            target = Path(directory)/'spectrum.nmrh5'
            start = time.perf_counter_ns()
            result = simulate(project)
            dataset = spectrum_dataset(result, backend=args.backend, threads=1, memory_bytes=128 << 20)
            report = write_dataset(dataset, target, format='native')
            elapsed = (time.perf_counter_ns()-start)/1e6
            restored = read_dataset(target)
            assert np.array_equal(restored.data, dataset.data)
            assert restored.to_metadata() == dataset.to_metadata()
            if 'indirect' in result.project:
                expected = result.data.copy()
                for axis, pairs in [(-1, ((0,2),(1,3))), (0, ((0,1),(2,3)))]:
                    for real, imag in pairs:
                        z = expected[real]+1j*expected[imag]
                        transformed = np.fft.fftshift(np.fft.fft(z, axis=axis), axes=axis)
                        expected[real], expected[imag] = transformed.real, transformed.imag
                np.testing.assert_allclose(dataset.data, expected, atol=3e-12, rtol=3e-12)
            else:
                expected = np.fft.fftshift(np.fft.fft(result.fid))
                np.testing.assert_allclose(dataset.data[0]+1j*dataset.data[1], expected, atol=3e-12, rtol=3e-12)
            if trial:
                durations.append(elapsed)
                hashes.append(report['output_sha256'])
                scientific.append(dataset_digest(dataset))
    assert len(set(scientific)) == 1
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == source_hashes[p.relative_to(args.source_root).as_posix()] for p in source_paths)
    try:
        import resource
        rss = {'raw_ru_maxrss': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
               'units': 'KiB on Linux; bytes on macOS',
               'scope': 'whole-process lifetime including imports, setup and checks; not incremental or a cap'}
    except ImportError:
        rss = {'scope': 'not measured on this platform'}
    record = {'kind': 'spinforge_synthetic_pipeline_timing', 'project': project,
              'backend': args.backend, 'threads': 1, 'warmups': 1,
              'milliseconds': durations, 'median_ms': statistics.median(durations),
              'range_ms': [min(durations), max(durations)], 'resource_plan': plan,
              'rss': rss, 'scientific_digest': scientific[0], 'output_file_sha256': hashes,
              'source_sha256': source_hashes,
              'environment': {'python': platform.python_version(), 'platform': platform.system(),
                              'machine': platform.machine(), 'numpy': np.__version__,
                              'scipy': scipy.__version__, 'h5py': h5py.__version__},
              'scope': 'same-process synthetic normal API pipeline, validation+simulation+bridge+FFT+native write/hash; no controlled speedup or interactive-latency claim'}
    if args.backend == 'native':
        from nmrnext import _native
        record['native_sha256'] = hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest()
    output = json.dumps(record, indent=2, allow_nan=False)+'\n'
    if args.output:
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(output)
    else:
        print(output, end='')


if __name__ == '__main__':
    main()

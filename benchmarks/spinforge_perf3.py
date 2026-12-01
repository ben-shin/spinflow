"""Controlled Linux comparison of frozen SpinForge sources; no timing gate.

Use two immutable source exports, one unchanged interpreter/native module,
and a new work directory outside both exports. See the prospective protocol.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import statistics
import subprocess
import sys
import time
import traceback

THREADS = ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS',
           'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'BLIS_NUM_THREADS')
ENTRY = """import sys,runpy
sys.path.insert(0,sys.argv.pop(1))
import nmrnext
nmrnext.__path__.append(sys.argv.pop(1))
sys.argv[0]='nmrnext'
runpy.run_module('nmrnext',run_name='__main__')
"""


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def save_json(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')


def source_pins(root):
    paths = sorted(p for p in Path(root).rglob('*') if p.is_file())
    if any('__pycache__' in p.parts or p.is_symlink() for p in paths):
        raise ValueError('Use a sealed export without bytecode or symlinks')
    return {p.relative_to(root).as_posix(): sha(p) for p in paths}


def bootstrap(root, native):
    sys.path.insert(0, str(root/'src'))
    import nmrnext
    nmrnext.__path__.append(str(native))
    from nmrnext import _native
    if Path(nmrnext.__file__).resolve().parent != root/'src/nmrnext':
        raise ValueError('Package origin differs from selected export')
    if not Path(_native.__file__).resolve().is_relative_to(native):
        raise ValueError('Native origin differs from the common module')
    if _native.__version__ != nmrnext.__version__:
        raise ValueError('Python/native versions differ')
    return sha(_native.__file__)


def blas_threads():
    import ctypes
    import numpy
    import scipy.linalg
    import scipy
    rows = []
    for package in (numpy, scipy):
        directory = Path(package.__file__).parent.parent/(package.__name__+'.libs')
        for path in sorted(directory.glob('*openblas*.so')):
            library = ctypes.CDLL(str(path))
            for name in ('scipy_openblas_get_num_threads64_', 'scipy_openblas_get_num_threads',
                         'openblas_get_num_threads64_', 'openblas_get_num_threads'):
                query = getattr(library, name, None)
                if query is not None:
                    query.restype = ctypes.c_int
                    count = query()
                    if count != 1:
                        raise ValueError('Numerical worker BLAS thread count is not one')
                    rows.append({'package': package.__name__, 'library': path.name,
                                 'query': name, 'threads': count})
                    break
    if {r['package'] for r in rows} != {'numpy', 'scipy'}:
        raise ValueError('Could not verify both NumPy/SciPy BLAS thread counts')
    return rows


def numpy_fft(raw):
    import numpy as np
    values = np.array(raw.data, copy=True)
    for axis_index in reversed(range(len(raw.axes))):
        bit = 1 << raw.complex_axes.index(raw.axes[axis_index].id)
        for component in range(values.shape[0]):
            if component & bit:
                continue
            transformed = np.fft.fftshift(np.fft.fft(
                values[component]+1j*values[component | bit], axis=axis_index), axes=axis_index)
            values[component], values[component | bit] = transformed.real, transformed.imag
    return values


def witness_result(result, raw, spectrum, folder):
    import numpy as np
    arrays = {'raw_data': raw.data, 'spectrum_data': spectrum.data}
    for name in ('fid', 'times_s', 'event_states', 'trajectory_states', 'event_times_s',
                 'site_event_states', 'site_populations'):
        if hasattr(result, name):
            arrays[name] = getattr(result, name)
    if any(value.flags.writeable for value in arrays.values()):
        raise ValueError('A public result/Dataset array became mutable')
    if any(not np.all(np.isfinite(value)) for value in arrays.values()):
        raise ValueError('A scientific result contains nonfinite values')
    np.savez(folder/'arrays.npz', **arrays)
    record = {'project': result.project, 'provenance': result.provenance,
              'event_ids': list(getattr(result, 'event_ids', ())),
              'spin_ids': list(getattr(result, 'spin_ids', ())),
              'raw_metadata': raw.to_metadata(), 'spectrum_metadata': spectrum.to_metadata()}
    save_json(folder/'metadata.json', record)


def worker(args):
    import resource
    import numpy as np
    import scipy
    import h5py
    native_sha = bootstrap(args.source_root, args.native_package)
    from nmrnext.spinforge import simulate, result_to_dataset, spectrum_dataset
    from nmrnext.io import read_dataset, write_dataset
    project = json.loads(args.project.read_text())
    original = encoded(project)
    counts = blas_threads()
    ready = {'ready': True, 'native_sha256': native_sha, 'blas': counts,
             'versions': {'python': sys.version.split()[0], 'numpy': np.__version__,
                          'scipy': scipy.__version__, 'h5py': h5py.__version__},
             'affinity': sorted(os.sched_getaffinity(0))}
    print(json.dumps(ready), flush=True)
    for line in sys.stdin:
        command = json.loads(line)
        if command['op'] == 'close':
            return
        folder = Path(command['folder'])
        folder.mkdir()
        result = raw = spectrum = restored = expected = None
        transcript = []
        def progress(value):
            transcript.append(['progress', dict(value)])
        def cancel():
            transcript.append(['cancel'])
            return False
        kwargs = {'progress': progress, 'cancel': cancel} if args.lane == 'warm_callbacks' else {}
        start_cpu, start = time.process_time_ns(), time.perf_counter_ns()
        result = simulate(project, **kwargs)
        spectrum, output = None, folder/'spectrum.nmrh5'
        if args.lane == 'warm_pipeline':
            spectrum = spectrum_dataset(result, backend='native', threads=1, memory_bytes=128 << 20)
            report = write_dataset(spectrum, output, format='native')
        elapsed = (time.perf_counter_ns()-start)/1e6
        cpu = (time.process_time_ns()-start_cpu)/1e6
        rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # All scientific witnesses and independent checks below are outside
        # the operation clock. The fresh-memory lane records its peak above.
        raw = result_to_dataset(result)
        if spectrum is None:
            spectrum = spectrum_dataset(result, backend='native', threads=1, memory_bytes=128 << 20)
            report = write_dataset(spectrum, output, format='native')
        expected = numpy_fft(raw)
        np.testing.assert_allclose(spectrum.data, expected, atol=2e-11, rtol=2e-11)
        restored = read_dataset(output)
        np.testing.assert_array_equal(restored.data, spectrum.data)
        if restored.to_metadata() != spectrum.to_metadata() or report['output_sha256'] != sha(output):
            raise ValueError('Native metadata/writer hash roundtrip failed')
        if encoded(project) != original:
            raise ValueError('Simulation mutated its input project')
        witness_result(result, raw, spectrum, folder)
        save_json(folder/'callbacks.json', transcript)
        reply = {'milliseconds': elapsed, 'process_cpu_ms': cpu, 'rss_after_task_kib': rss_after,
                 'rss_final_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                 'callbacks_sha256': hashlib.sha256(encoded(transcript)).hexdigest(),
                 'callback_records': len(transcript), 'native_file_sha256': sha(output),
                 'cancel_calls': sum(row[0] == 'cancel' for row in transcript),
                 'progress_calls': sum(row[0] == 'progress' for row in transcript),
                 'witness': str(folder)}
        print(json.dumps(reply), flush=True)


def compare_witnesses(first, second):
    import numpy as np
    before, after = Path(first), Path(second)
    left = json.loads((before/'metadata.json').read_text())
    right = json.loads((after/'metadata.json').read_text())
    if left != right:
        raise ValueError('Full project/metadata/provenance agreement failed')
    if json.loads((before/'callbacks.json').read_text()) != json.loads((after/'callbacks.json').read_text()):
        raise ValueError('Ordered progress/cancel transcript changed')
    rows = {}
    with np.load(before/'arrays.npz', allow_pickle=False) as a, np.load(after/'arrays.npz', allow_pickle=False) as b:
        if set(a.files) != set(b.files):
            raise ValueError('Returned array inventory changed')
        for name in a.files:
            x, y = a[name], b[name]
            if x.shape != y.shape or x.dtype != y.dtype:
                raise ValueError('Returned array layout/precision changed')
            if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
                raise ValueError('Agreement witness contains nonfinite values')
            if name in ('times_s', 'event_times_s'):
                np.testing.assert_array_equal(x, y)
            else:
                tolerance = 3e-12 if name in ('fid', 'raw_data') else 2e-12
                absolute = tolerance
                if name == 'spectrum_data':
                    tolerance, absolute = 2e-11, np.prod(x.shape[1:])*2e-11
                np.testing.assert_allclose(y, x, atol=absolute, rtol=tolerance)
            rows[name] = {'exact': bool(np.array_equal(x, y)),
                          'byte_identical': x.tobytes() == y.tobytes(),
                          'max_abs_error': float(np.max(np.abs(x-y))) if x.size else 0.0}
    return {'arrays': rows, 'complete_metadata_provenance': 'exact', 'callbacks': 'exact',
            'native_file_exact': sha(before/'spectrum.nmrh5') == sha(after/'spectrum.nmrh5')}


class Session:
    def __init__(self, args, source, project, lane, directory, env):
        self.errors = (directory/f'worker-{time.monotonic_ns()}.log').open('x')
        self.process = subprocess.Popen([sys.executable, '-X', 'pycache_prefix='+str(args.work_dir/'pycache'),
            str(Path(__file__).resolve()), '--worker', '--source-root', str(source), '--native-package',
            str(args.native_package), '--project', str(project), '--lane', lane],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors, text=True, env=env)
        self.ready = self.read()

    def read(self):
        if not select.select([self.process.stdout], [], [], 180)[0]:
            raise TimeoutError('Worker response exceeded 180 seconds; retain log and cohort')
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError('Worker exited without response; see its retained log')
        return json.loads(line)

    def trial(self, folder):
        self.process.stdin.write(json.dumps({'op': 'trial', 'folder': str(folder)})+'\n')
        self.process.stdin.flush()
        return self.read()

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.write('{"op":"close"}\n')
            self.process.stdin.flush()
            self.process.wait(timeout=15)
        self.errors.close()


def distribution(values):
    return {'milliseconds': values, 'median_ms': statistics.median(values),
            'range_ms': [min(values), max(values)]}


def cli_trial(args, source, project, lane, folder, env):
    folder.mkdir()
    command = [sys.executable, '-X', 'pycache_prefix='+str(args.work_dir/'pycache')]
    if lane == 'fresh_python_noop':
        command += ['-c', 'pass']
    else:
        command += ['-c', ENTRY, str(source/'src'), str(args.native_package)]
        if lane == 'fresh_cli_help':
            command += ['--help']
        elif lane == 'fresh_cli_validate':
            command += ['forge', 'validate', str(project)]
        else:
            command += ['forge', 'simulate', str(project), str(folder/'spectrum.nmrh5'),
                        '--spectrum', '--backend', 'native', '--threads', '1', '--memory', '128MiB']
    with (folder/'stdout.txt').open('xb') as out, (folder/'stderr.txt').open('xb') as err:
        start = time.perf_counter_ns()
        process = subprocess.Popen(command, stdout=out, stderr=err, env=env)
        _, status, usage = os.wait4(process.pid, 0)
        process.returncode = os.waitstatus_to_exitcode(status)
        elapsed = (time.perf_counter_ns()-start)/1e6
    if process.returncode:
        raise RuntimeError('Real CLI failed; retain stdout/stderr and all trials')
    return {'milliseconds': elapsed, 'process_cpu_ms': 1000*(usage.ru_utime+usage.ru_stime),
            'rss_lifetime_kib': usage.ru_maxrss, 'exit': process.returncode, 'witness': str(folder)}


def compare_cli(before, after, lane):
    import numpy as np
    a, b = Path(before), Path(after)
    if lane == 'fresh_cli_simulate':
        from nmrnext.io import read_dataset
        x, y = read_dataset(a/'spectrum.nmrh5'), read_dataset(b/'spectrum.nmrh5')
        if x.to_metadata() != y.to_metadata():
            raise ValueError('Fresh CLI complete metadata/provenance differs')
        np.testing.assert_allclose(x.data, y.data, rtol=2e-11, atol=np.prod(x.data.shape[1:])*2e-11)
        return {'arrays_exact': bool(np.array_equal(x.data, y.data)),
                'array_bytes_identical': x.data.tobytes() == y.data.tobytes(),
                'max_abs_error': float(np.max(np.abs(x.data-y.data))), 'metadata_provenance': 'exact',
                'native_file_exact': sha(a/'spectrum.nmrh5') == sha(b/'spectrum.nmrh5')}
    if (a/'stdout.txt').read_bytes() != (b/'stdout.txt').read_bytes():
        raise ValueError('Fresh help/validation/no-op output differs')
    return {'stdout': 'exact'}


def compare(args):
    if sys.platform != 'linux':
        raise ValueError('This controlled driver requires Linux affinity/wait4/RSS semantics')
    if args.work_dir.exists() or args.work_dir.is_symlink() or args.output.exists() or args.output.is_symlink():
        raise ValueError('Work directory and output must be new')
    roots = {'A': args.before_root.resolve(strict=True), 'B': args.after_root.resolve(strict=True)}
    args.work_dir = args.work_dir.absolute()
    if any(args.work_dir.resolve().is_relative_to(root) for root in roots.values()):
        raise ValueError('Work directory must be outside immutable exports')
    args.work_dir.mkdir(parents=True)
    args.native_package = args.native_package.resolve(strict=True)
    pins = {arm: source_pins(root) for arm, root in roots.items()}
    allowed = os.sched_getaffinity(0)
    cpu = min(allowed) if args.cpu is None else args.cpu
    if cpu not in allowed:
        raise ValueError('Requested CPU is not in the allowed affinity')
    os.sched_setaffinity(0, {cpu})
    env = {**os.environ, **{key: '1' for key in THREADS}, 'PYTHONHASHSEED': '0'}
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    # Parent agreement checks use the exact same runtime/module; no candidate
    # simulation is executed in this process and its time/RSS is not reported.
    for key in THREADS:
        os.environ[key] = '1'
    sys.pycache_prefix = str(args.work_dir/'pycache')
    native_sha = bootstrap(roots['A'], args.native_package)
    protocol = json.loads(args.protocol.read_text())
    for case in protocol['cases'].values():
        if hashlib.sha256(encoded(case['project'])).hexdigest() != case['project_sha256']:
            raise ValueError('A prospective project differs from its frozen fingerprint')
    save_json(args.work_dir/'protocol.json', protocol)
    results = {}
    for lane, setup in protocol['lanes'].items():
        selected = [c for c in setup['cases'] if not args.cases or c in args.cases]
        if args.lanes and lane not in args.lanes:
            continue
        for case in selected:
            directory = args.work_dir/lane/case
            directory.mkdir(parents=True)
            project = directory/'project.json'
            save_json(project, protocol['cases'][case]['project'])
            sessions, ready = {}, {}
            observations, agreements, memory = {'A': [], 'B': []}, [], {}
            for arm in ('A', 'B'):
                (directory/arm).mkdir()
            try:
                if lane.startswith('warm_'):
                    for arm in ('A', 'B'):
                        sessions[arm] = Session(args, roots[arm], project, lane, directory/arm, env)
                        ready[arm] = sessions[arm].ready
                        if ready[arm]['native_sha256'] != native_sha or ready[arm]['affinity'] != [cpu]:
                            raise ValueError('Worker native identity or CPU affinity differs')
                    if ready['A'] != ready['B']:
                        raise ValueError('Numerical worker environments differ between arms')
                    for arm in ('A', 'B'):
                        sessions[arm].trial(directory/arm/'warmup')
                    agreements.append(compare_witnesses(directory/'A/warmup', directory/'B/warmup'))
                else:
                    for arm in ('A', 'B'):
                        cli_trial(args, roots[arm], project, lane, directory/arm/'warmup', env)
                    agreements.append(compare_cli(directory/'A/warmup', directory/'B/warmup', lane))
                for index, order in enumerate(protocol['cohort']['pair_order']):
                    pair = {}
                    for arm in order:
                        folder = directory/arm/f'trial-{index}'
                        value = (sessions[arm].trial(folder) if sessions else
                                 cli_trial(args, roots[arm], project, lane, folder, env))
                        observations[arm].append(value)
                        pair[arm] = value
                    check = compare_witnesses if sessions else lambda a, b: compare_cli(a, b, lane)
                    agreements.append(check(pair['A']['witness'], pair['B']['witness']))
                if sessions:
                    for session in sessions.values():
                        session.close()
                    sessions = {}
                    for arm in ('A', 'B'):
                        session = Session(args, roots[arm], project, lane, directory/arm, env)
                        try:
                            memory[arm] = session.trial(directory/arm/'fresh-memory')
                        finally:
                            session.close()
                    agreements.append(compare_witnesses(directory/'A/fresh-memory', directory/'B/fresh-memory'))
            finally:
                for session in sessions.values():
                    session.close()
            a = distribution([v['milliseconds'] for v in observations['A']])
            b = distribution([v['milliseconds'] for v in observations['B']])
            # Public results omit private source/output paths. Full local
            # stdout, matrices, native files and callback transcripts remain.
            stripped = {arm: [{k: v for k, v in row.items() if k != 'witness'} for row in values]
                        for arm, values in observations.items()}
            result = {'before': a, 'after': b, 'median_speedup': a['median_ms']/b['median_ms'],
                      'paired_speedups': [x['milliseconds']/y['milliseconds']
                                          for x, y in zip(observations['A'], observations['B'])],
                      'raw': stripped, 'agreement': agreements, 'worker_setup': ready,
                      'fresh_memory': {arm: {k: v for k, v in row.items() if k != 'witness'}
                                       for arm, row in memory.items()}}
            save_json(directory/'result.json', result)
            results[lane+'/'+case] = result
            print(json.dumps({'completed': lane+'/'+case, 'before_ms': a['median_ms'],
                              'after_ms': b['median_ms'], 'ratio': result['median_speedup']}), flush=True)
    if any(source_pins(root) != pins[arm] for arm, root in roots.items()):
        raise ValueError('Source snapshot changed during cohort')
    from nmrnext import _native
    if sha(_native.__file__) != native_sha:
        raise ValueError('The common native module changed during the cohort')
    record = {'kind': 'spinforge_perf3_controlled_comparison', 'protocol_sha256': sha(args.protocol),
              'cpu_affinity': [cpu], 'threads': 1, 'platform': __import__('platform').platform(),
              'native_sha256': native_sha,
              'source_manifest_sha256': {arm: hashlib.sha256(encoded(value)).hexdigest() for arm, value in pins.items()},
              'results': results, 'scope': 'Same-runtime WSL/source exports; all raw trials retained; no UI-latency or hard-RSS claim'}
    save_json(args.output, record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--source-root', type=Path)
    parser.add_argument('--before-root', type=Path)
    parser.add_argument('--after-root', type=Path)
    parser.add_argument('--native-package', type=Path, required=True)
    parser.add_argument('--project', type=Path)
    parser.add_argument('--lane')
    parser.add_argument('--protocol', type=Path, default=Path(__file__).with_name('fixtures')/'spinforge-perf3.json')
    parser.add_argument('--work-dir', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--cpu', type=int)
    parser.add_argument('--cases', nargs='+')
    parser.add_argument('--lanes', nargs='+')
    args = parser.parse_args()
    try:
        if args.worker:
            worker(args)
        else:
            if None in (args.before_root, args.after_root, args.work_dir, args.output):
                parser.error('Comparison requires before/after roots, new work-dir and output')
            compare(args)
    except Exception:
        traceback.print_exc()
        raise SystemExit(2)


if __name__ == '__main__':
    main()

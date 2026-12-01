"""Separate post-exec Linux memory supplement; deliberately records no timings."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import resource
import subprocess
import sys

CLI = r'''
import sys,json,resource,runpy
report,source,native,scope,project,target=sys.argv[1:]
status=0
try:
    if scope!='fresh_python_noop':
        sys.path.insert(0,source+'/src')
        import nmrnext
        nmrnext.__path__.append(native)
        sys.argv=['nmrnext','forge','validate',project] if scope=='fresh_cli_validate' else [
            'nmrnext','forge','simulate',project,target,'--spectrum','--backend','native','--threads','1','--memory','128MiB']
        runpy.run_module('nmrnext',run_name='__main__')
except SystemExit as exc:
    status=exc.code or 0
finally:
    fields={}
    with open('/proc/self/status')as stream:
        for line in stream:
            if line.startswith(('VmHWM:','VmRSS:')):
                key,value,*_=line.split();fields[key.rstrip(':')+'_kib']=int(value)
    fields['ru_maxrss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    fields['loaded']={name:name in sys.modules for name in ('numpy','scipy','h5py','PySide6')}
    package=sys.modules.get('nmrnext')
    fields['package_origin']=getattr(package,'__file__',None)
    fields['exit']=status
    with open(report,'x')as stream:json.dump(fields,stream,sort_keys=True)
sys.exit(status)
'''


def load_driver(path):
    spec = importlib.util.spec_from_file_location('frozen_perf3_driver', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot():
    fields = {'ru_maxrss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    for line in Path('/proc/self/status').read_text().splitlines():
        if line.startswith(('VmHWM:', 'VmRSS:')):
            key, value, *_ = line.split()
            fields[key.rstrip(':')+'_kib'] = int(value)
    return fields


def warm_worker(args):
    import numpy as np
    helper = load_driver(args.driver)
    native = helper.bootstrap(args.source_root, args.native_package)
    from nmrnext.spinforge import simulate, result_to_dataset, spectrum_dataset
    from nmrnext.io import read_dataset, write_dataset
    project = json.loads(args.project.read_text())
    threads = helper.blas_threads()
    result = simulate(project)
    spectrum = None
    if args.scope == 'warm_pipeline':
        spectrum = spectrum_dataset(result, backend='native', threads=1, memory_bytes=128 << 20)
        write_dataset(spectrum, args.work_dir/'spectrum.nmrh5', format='native')
    after_task = snapshot()
    raw = result_to_dataset(result)
    if spectrum is None:
        spectrum = spectrum_dataset(result, backend='native', threads=1, memory_bytes=128 << 20)
        write_dataset(spectrum, args.work_dir/'spectrum.nmrh5', format='native')
    restored = read_dataset(args.work_dir/'spectrum.nmrh5')
    np.testing.assert_array_equal(spectrum.data, restored.data)
    assert spectrum.to_metadata() == restored.to_metadata()
    np.testing.assert_allclose(spectrum.data, helper.numpy_fft(raw), atol=2e-11, rtol=2e-11)
    helper.witness_result(result, raw, spectrum, args.work_dir)
    helper.save_json(args.work_dir/'callbacks.json', [])
    helper.save_json(args.work_dir/'memory.json', {'after_task_before_checks': after_task,
                      'after_checks': snapshot(), 'native_sha256': native, 'blas': threads})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', action='store_true')
    for name in ('driver', 'before-root', 'after-root', 'source-root', 'native-package',
                 'project', 'work-dir', 'output', 'protocol', 'cache'):
        parser.add_argument('--'+name, type=Path)
    parser.add_argument('--scope')
    parser.add_argument('--cpu', type=int, default=0)
    args = parser.parse_args()
    if args.worker:
        warm_worker(args)
        return
    if args.work_dir.exists() or args.output.exists():
        parser.error('Memory supplement paths must be new')
    args.work_dir.mkdir(parents=True)
    os.sched_setaffinity(0, {args.cpu})
    helper = load_driver(args.driver)
    protocol = json.loads(args.protocol.read_text())
    original = json.loads((args.protocol.parent/'spinforge-perf3.json').read_text())
    roots = {'A': args.before_root, 'B': args.after_root}
    pins = {arm: helper.source_pins(root) for arm, root in roots.items()}
    env = {**os.environ, **{key:'1' for key in helper.THREADS}, 'PYTHONHASHSEED':'0'}
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    records = {}
    # Every child measurement is complete before the parent imports numerical
    # verification libraries. /proc VmHWM is additionally post-exec accounting.
    for scope, case in protocol['scopes'].items():
        directory = args.work_dir/scope
        directory.mkdir()
        project = directory/'project.json'
        helper.save_json(project, original['cases'][case]['project'])
        records[scope] = {'A': [], 'B': [], 'agreement': []}
        for trial, order in enumerate(protocol['pair_order']):
            for arm in order:
                folder = directory/f'{arm}-{trial}'
                folder.mkdir()
                command = [sys.executable, '-X', 'pycache_prefix='+str(args.cache)]
                if scope.startswith('warm_'):
                    command += [str(Path(__file__).resolve()), '--worker', '--driver', str(args.driver),
                                '--source-root', str(roots[arm]), '--native-package', str(args.native_package),
                                '--project', str(project), '--scope', scope, '--work-dir', str(folder)]
                else:
                    command += ['-c', CLI, str(folder/'memory.json'), str(roots[arm]),
                                str(args.native_package), scope, str(project), str(folder/'spectrum.nmrh5')]
                with (folder/'stdout.txt').open('xb') as out, (folder/'stderr.txt').open('xb') as err:
                    code = subprocess.run(command, stdout=out, stderr=err, env=env).returncode
                if code:
                    raise RuntimeError('Memory child failed; all evidence retained')
                record = json.loads((folder/'memory.json').read_text())
                if not scope.startswith('warm_') and scope != 'fresh_python_noop':
                    if Path(record['package_origin']).resolve() != roots[arm]/'src/nmrnext/__init__.py':
                        raise ValueError('Fresh memory child imported the wrong source export')
                record.pop('package_origin', None)
                records[scope][arm].append(record)
    sys.pycache_prefix = str(args.cache)
    helper.bootstrap(args.before_root, args.native_package)
    for scope in records:
        directory = args.work_dir/scope
        for trial in range(3):
            a, b = directory/f'A-{trial}', directory/f'B-{trial}'
            agreement = (helper.compare_witnesses(a,b) if scope.startswith('warm_') else
                         helper.compare_cli(a,b,scope))
            records[scope]['agreement'].append(agreement)
    assert all(helper.source_pins(root)==pins[arm] for arm,root in roots.items())
    helper.save_json(args.output, {'kind':'spinforge_perf3_postexec_memory_supplement',
         'protocol_sha256':helper.sha(args.protocol),'driver_sha256':helper.sha(Path(__file__)),
         'records':records,'scope':'three fresh processes/arm, post-exec /proc VmHWM; no retiming or replacement of original ru_maxrss observations'})


if __name__ == '__main__':
    main()

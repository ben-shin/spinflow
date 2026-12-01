"""Objective installed CLI/array checks for the named portable teaching cases."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    helper_path = args.manifest.resolve().parent / 'spinforge_test_support.py'
    spec = importlib.util.spec_from_file_location('spinforge_test_support', helper_path)
    support = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(support)
    finally:
        sys.dont_write_bytecode = previous
    record = support.verify_installed(args.manifest)
    kit = Path(record['_kit_root'])
    output = args.output.expanduser().absolute()
    support.require(not output.exists() and (not output.is_symlink()) and (not output.resolve().is_relative_to(kit)), 'Objective outputs must use a new directory outside the kit')
    output.mkdir(parents=True)
    import numpy as np
    from nmrnext.io import read_dataset
    from nmrnext.spinforge import load_project
    checks = []
    commands = []

    def cli(*items):
        run = subprocess.run([sys.executable, '-I', '-m', 'nmrnext', *map(str, items)], cwd=output, capture_output=True, text=True, timeout=90)
        commands.append({'arguments': [str(p) for p in items], 'exit': run.returncode})
        support.require(run.returncode == 0, f'Installed CLI failed: {items[0]}: {run.stderr}')
        return json.loads(run.stdout)
    for key, stem in [('inept_project', 'inept'), ('states_project', 'states')]:
        source = support.checked_path(kit, record['examples'][key])
        project = load_project(source)
        project_copy = output / (stem + '.json')
        with project_copy.open('xb') as stream:
            stream.write(source.read_bytes())
        support.require(cli('forge', 'validate', project_copy)['valid'] is True, 'Project validation failed')
        fid_path, spectrum_path = (output / (stem + '-fid.nmrh5'), output / (stem + '-spectrum.nmrh5'))
        cli('forge', 'simulate', project_copy, fid_path)
        cli('forge', 'simulate', project_copy, spectrum_path, '--spectrum', '--backend', 'native')
        raw, spectrum = (read_dataset(fid_path), read_dataset(spectrum_path))
        support.require(raw.data.dtype == spectrum.data.dtype == np.dtype('float64'), 'Precision changed')
        support.require(all((a.domain == 'time' for a in raw.axes)) and all((a.domain == 'frequency' for a in spectrum.axes)), 'Dataset domain/axes changed')
        if stem == 'inept':
            support.require(raw.data.shape == (2, 1024) and raw.axes[0].nucleus == '15N', 'Wrong INEPT layout')
            t = np.arange(1024) * 0.0005
            expected = np.exp(-2j * np.pi * 125 * t)
            np.testing.assert_allclose(raw.data[0] + 1j * raw.data[1], expected, rtol=3e-12, atol=3e-12)
            fourier = np.fft.fftshift(np.fft.fft(expected))
            np.testing.assert_allclose(spectrum.data[0] + 1j * spectrum.data[1], fourier, rtol=2e-11, atol=2e-11)
            support.require(spectrum.coordinates('t')[int(np.argmax(abs(fourier)))] == -125.0, 'Signed N offset changed')
        else:
            support.require(raw.data.shape == (4, 64, 256) and raw.complex_axes == ('N', 'H'), 'Wrong States layout')
            t1 = np.arange(64) * 0.002
            t2 = np.arange(256) * 0.0005
            direct = np.exp(2j * np.pi * 125 * t2)
            c = np.cos(-2 * np.pi * 125 * t1)[:, None] * direct
            s = np.sin(-2 * np.pi * 125 * t1)[:, None] * direct
            expected = np.stack((c.real, s.real, c.imag, s.imag))
            np.testing.assert_allclose(raw.data, expected, rtol=3e-12, atol=3e-12)
            for axis, pairs in [(-1, ((0, 2), (1, 3))), (0, ((0, 1), (2, 3)))]:
                for real, imag in pairs:
                    z = expected[real] + 1j * expected[imag]
                    transformed = np.fft.fftshift(np.fft.fft(z, axis=axis), axes=axis)
                    expected[real], expected[imag] = (transformed.real, transformed.imag)
            np.testing.assert_allclose(spectrum.data, expected, rtol=2e-11, atol=2e-11)
            support.require(np.unravel_index(np.argmax(spectrum.data[0]), (64, 256)) == (16, 144), 'Signed States peak moved')
            support.require(project['indirect'] == raw.metadata['spinforge_states_project']['indirect'], 'Indirect settings were lost')
        checks.append({'case': stem, 'status': 'PASS', 'shape': list(raw.data.shape), 'scope': 'Named signed analytical FID and full existing-FFT result; all quadrature components checked'})
        before = support.digest(fid_path)
        refused = subprocess.run([sys.executable, '-I', '-m', 'nmrnext', 'forge', 'simulate', str(project_copy), str(fid_path)], cwd=output, capture_output=True, text=True, timeout=90)
        support.require(refused.returncode == 2 and json.loads(refused.stderr)['error']['code'] == 'OUTPUT_EXISTS' and (support.digest(fid_path) == before), 'No-overwrite guard failed')
        checks.append({'case': stem + '-no-overwrite', 'status': 'PASS'})
        comparison, residual = (output / (stem + '-comparison.json'), output / (stem + '-residual.nmrh5'))
        cli('forge', 'compare', spectrum_path, spectrum_path, '--output', comparison, '--residual', residual, '--allow-relative-hz')
        support.require(np.count_nonzero(read_dataset(residual).data) == 0, 'Exact self-comparison residual is nonzero')
        checks.append({'case': stem + '-explicit-relative-Hz-comparison', 'status': 'PASS', 'scope': 'Mechanical exact-self comparison; not acquired-sample agreement'})
        for name, path in [('raw', fid_path), ('spectrum', spectrum_path)]:
            back = read_dataset(path)
            reference = raw if name == 'raw' else spectrum
            np.testing.assert_array_equal(back.data, reference.data)
            support.require(back.to_metadata() == reference.to_metadata(), 'Native complete metadata changed')
    support.require(not any((name.startswith(('PySide6', 'pyqtgraph', 'matplotlib')) for name in sys.modules)), 'Headless objective worker imported an optional GUI/plot package')
    provenance = support.verify_installed(args.manifest)['_installed']
    report = {'schema_version': '1', 'source_commit': record['source_commit'], 'source_tree': record['source_tree'], 'version': record['version'], 'wheel_sha256': record['wheel']['sha256'], 'automatic_status': 'PASS', 'manual_usability_status': 'NOT_EVALUATED', 'checks': checks, 'commands': commands, 'installed': provenance, 'scientific_scope': 'Named ideal small-spin INEPT/States cases only, with frozen signed analytical tolerances; no experimental/general vendor-parity claim', 'historical_S19': 'FAIL: six of eighteen original acquired target checks; unchanged and separate'}
    support.write_json_new(output / 'report.json', report)
    print(json.dumps({'automatic_status': 'PASS', 'manual_usability_status': 'NOT_EVALUATED', 'report': str(output / 'report.json')}))
    return 0
if __name__ == '__main__':
    raise SystemExit(main())

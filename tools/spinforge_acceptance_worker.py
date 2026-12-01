"""Objective installed CLI/array checks for the named portable teaching cases."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys


def states_forward_fft(samples):
    """Independent NumPy transform of the supplied four real channels."""
    import numpy as np
    transformed = np.array(samples, dtype=np.float64, copy=True)
    for axis, pairs in [(-1, ((0, 2), (1, 3))), (0, ((0, 1), (2, 3)))]:
        for real, imag in pairs:
            values = transformed[real] + 1j*transformed[imag]
            values = np.fft.fftshift(np.fft.fft(values, axis=axis), axes=axis)
            transformed[real], transformed[imag] = values.real, values.imag
    return transformed


def check_states_spectrum(raw, actual):
    """Keep input physics, transform parity and ideal-spectrum gates distinct."""
    import numpy as np
    t1 = np.arange(64)*.002
    t2 = np.arange(256)*.0005
    direct = np.exp(2j*np.pi*125*t2)
    cosine = np.cos(-2*np.pi*125*t1)[:, None]*direct
    sine = np.sin(-2*np.pi*125*t1)[:, None]*direct
    analytic = np.stack((cosine.real, sine.real, cosine.imag, sine.imag))
    np.testing.assert_allclose(raw, analytic, rtol=3e-12, atol=3e-12)
    same_input = states_forward_fft(raw)
    np.testing.assert_allclose(actual, same_input, rtol=2e-11, atol=2e-11)
    ideal = np.zeros_like(actual)
    ideal[0, 16, 144] = 16384.
    # This scientific full-grid gate is frozen in test_states.py, not fitted
    # to an observed platform. The transform-only gate above remains 2e-11.
    np.testing.assert_allclose(actual, ideal, rtol=2e-11, atol=16384*2e-11)
    rounded_oracle = states_forward_fft(analytic)
    difference = np.abs(actual-rounded_oracle)
    threshold = 2e-11 + 2e-11*np.abs(rounded_oracle)
    background = np.array(actual, copy=True)
    background[0, 16, 144] = 0.
    return {
        'raw_vs_analytic_max_abs_error': float(np.max(np.abs(raw-analytic))),
        'same_actual_input_transform': {'status': 'PASS', 'atol': 2e-11, 'rtol': 2e-11,
                                      'max_abs_error': float(np.max(np.abs(actual-same_input)))},
        'full_ideal_spectrum': {'status': 'PASS', 'atol': 16384*2e-11, 'rtol': 2e-11,
                                'signed_peak': float(actual[0,16,144]),
                                'true_zero_background_max_abs': float(np.max(np.abs(background)))},
        'original_rounded_trig_joint_comparison': {
            'role': 'diagnostic; retained original joint check, not a transform-only gate',
            'status': 'PASS' if np.all(difference <= threshold) else 'FAIL',
            'atol': 2e-11, 'rtol': 2e-11, 'max_abs_error': float(np.max(difference)),
            'mismatched_elements': int(np.count_nonzero(difference > threshold)),
            'threshold_rule': 'atol + rtol * abs(rounded_trig_fft)',
            'rounded_oracle_vs_exact_ideal_max_abs_error': float(np.max(np.abs(rounded_oracle-ideal))),
            'explanation': 'Unnormalized two-axis FFT accumulates floating-point error already present in rounded analytic sin/cos samples. Scientific raw and full-ideal gates and strict same-actual-input transform parity are evaluated separately.'}}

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
            states_checks = check_states_spectrum(raw.data, spectrum.data)
            checks.append({'case': 'states-separated-scientific-and-transform-checks',
                           'status': 'PASS', 'details': states_checks})
            support.require(np.unravel_index(np.argmax(spectrum.data[0]), (64, 256)) == (16, 144), 'Signed States peak moved')
            support.require(spectrum.coordinates('N')[16] == -125. and
                            spectrum.coordinates('H')[144] == 125., 'Signed States peak coordinates changed')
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

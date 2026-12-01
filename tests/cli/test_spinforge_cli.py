"""Saved JSON through real headless CLI processes, native I/O and processing."""
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from nmrnext.io import read_dataset

ROOT = Path(__file__).resolve().parents[2]


def command(*args):
    env = {**os.environ, 'PYTHONPATH': str(ROOT/'src')}
    return subprocess.run([sys.executable, '-m', 'nmrnext', 'forge', *map(str, args)],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)


def test_saved_inept_cli_native_and_existing_processing(tmp_path):
    project = tmp_path/'inept.json'
    made = command('example', project)
    assert made.returncode == 0, made.stderr
    original = project.read_bytes()
    valid = command('validate', project)
    assert valid.returncode == 0, valid.stderr
    assert json.loads(valid.stdout)['valid'] is True
    fid_path, fft_path = tmp_path/'fid.nmrh5', tmp_path/'fft.nmrh5'
    for target, extra in [(fid_path, []), (fft_path, ['--spectrum', '--backend', 'numpy'])]:
        ran = command('simulate', project, target, *extra)
        assert ran.returncode == 0, ran.stderr
    fid, spectrum = read_dataset(fid_path), read_dataset(fft_path)
    assert fid.axes[0].nucleus == '15N'
    assert fid.axes[0].domain == 'time' and spectrum.axes[0].domain == 'frequency'
    z = fid.data[0] + 1j*fid.data[1]
    np.testing.assert_allclose(z[0], 1, atol=3e-12, rtol=3e-12)
    np.testing.assert_allclose(spectrum.data[0]+1j*spectrum.data[1], np.fft.fftshift(np.fft.fft(z)), atol=3e-12, rtol=3e-12)
    assert spectrum.coordinates('t')[np.argmax(abs(spectrum.data[0]+1j*spectrum.data[1]))] == -125
    inspected = command('inspect', project)
    assert inspected.returncode == 0, inspected.stderr
    assert 'product_operators' in json.loads(inspected.stdout)
    assert project.read_bytes() == original
    for operation in [('example', project), ('simulate', project, fid_path)]:
        refused = command(*operation)
        assert refused.returncode == 2
        assert json.loads(refused.stderr)['error']['code'] == 'OUTPUT_EXISTS'


def test_headless_forge_import_does_not_load_qt_or_matplotlib():
    script = "import sys; import nmrnext.spinforge as f; assert f.simulate(f.example_project()).fid.shape == (1024,); assert not any(k.startswith(('PySide6', 'matplotlib', 'pyqtgraph')) for k in sys.modules)"
    env = {**os.environ, 'PYTHONPATH': str(ROOT/'src')}
    ran = subprocess.run([sys.executable, '-c', script], env=env, cwd=ROOT,
                         capture_output=True, text=True, timeout=30)
    assert ran.returncode == 0, ran.stderr


def test_invalid_duplicate_json_and_existing_output_are_refused(tmp_path):
    path = tmp_path/'bad.json'
    path.write_text('{"schema_version":"1","schema_version":"1"}')
    refused = command('validate', path)
    assert refused.returncode == 2
    assert json.loads(refused.stderr)['error']['code'] == 'INVALID_SPINFORGE_PROJECT'
    project = tmp_path/'project.json'
    assert command('example', project).returncode == 0
    # Occupied output is refused before simulation, including a directory.
    refused = command('simulate', project, tmp_path)
    assert refused.returncode == 2
    assert json.loads(refused.stderr)['error']['code'] == 'OUTPUT_EXISTS'


def test_states_cli_four_channel_native_and_specific_inspection(tmp_path):
    project = tmp_path/'states.json'
    made = command('example', project, '--name', 'hsqc-states')
    assert made.returncode == 0, made.stderr
    values = json.loads(project.read_text())
    values['indirect']['points'] = 8
    values['acquisition']['points'] = 16
    project.write_text(json.dumps(values))
    valid = command('validate', project)
    assert valid.returncode == 0, valid.stderr
    assert json.loads(valid.stdout)['project']['indirect'] == values['indirect']
    plan = json.loads(valid.stdout)['resource_plan']
    assert plan['row_simulations'] == 16 and plan['physical_scans'] == 32
    assert plan['estimated_work'] > 0 and plan['estimated_memory_bytes'] > 0
    target = tmp_path/'states.nmrh5'
    ran = command('simulate', project, target, '--spectrum', '--backend', 'native')
    assert ran.returncode == 0, ran.stderr
    dataset = read_dataset(target)
    assert dataset.data.shape == (4,8,16)
    assert dataset.complex_axes == ('N','H')
    assert all(a.domain == 'frequency' for a in dataset.axes)
    inspected = command('inspect', project, '--increment', 2, '--quadrature', 'S', '--scan', 1, '--event', 0)
    assert inspected.returncode == 0, inspected.stderr
    assert json.loads(inspected.stdout)['event_index'] == 0


def test_bounded_sweep_uses_json_files_without_evaluating_expressions(tmp_path):
    project = tmp_path/'project.json'
    assert command('example', project, '--name', 'single-spin').returncode == 0
    paths, values, output = tmp_path/'paths.json', tmp_path/'values.json', tmp_path/'sweep.json'
    paths.write_text('[["events",0,"rotations",0,"angle_deg"]]')
    values.write_text('[0,90,180]')
    ran = command('sweep', project, '--paths', paths, '--values', values, '--output', output)
    assert ran.returncode == 0, ran.stderr
    report = json.loads(output.read_text())
    assert len(report['rows']) == 3
    assert command('sweep', project, '--paths', paths, '--values', values, '--output', output).returncode == 2


def test_states_cli_validate_refuses_late_generated_delay_bound(tmp_path):
    project = tmp_path/'long-states.json'
    assert command('example', project, '--name', 'hsqc-states').returncode == 0
    value = json.loads(project.read_text())
    value['indirect'].update(points=64, dwell_s=.5)
    value['acquisition']['points'] = 2
    project.write_text(json.dumps(value))
    refused = command('validate', project)
    assert refused.returncode == 2 and refused.stdout == ''
    assert json.loads(refused.stderr)['error']['code'] == 'INVALID_SPINFORGE_PROJECT'

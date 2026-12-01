"""Install and check an exact offline SpinForge tester kit, then open its GUI."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module
checks = _load('spinforge_test_support', Path(__file__).with_name('spinforge_test_support.py'))
TestKitError = checks.TestKitError
MARKER = '.spinforge-user-test.json'
OWNER = 'spinforge-user-test-v1'

def check_prefix(prefix, profile):
    prefix = Path(prefix)
    checks.require(not prefix.is_symlink(), 'Installation prefix cannot be a symlink')
    if not prefix.exists():
        return None
    checks.require(prefix.is_dir(), 'Installation prefix must be a directory')
    marker = prefix / MARKER
    if not marker.exists():
        checks.require(not any(prefix.iterdir()), 'Refusing unrelated files in an unowned prefix; choose --prefix NEW_DIRECTORY')
        return None
    checks.require(not marker.is_symlink(), 'Installation marker cannot be a symlink')
    try:
        record = json.loads(marker.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise TestKitError('Cannot read prefix ownership marker') from exc
    checks.require(type(record) is dict and record.get('owner') == OWNER and all((record.get(k) == v for k, v in profile.items())), 'Prefix belongs to another candidate; choose --prefix NEW_DIRECTORY')
    return record

def new_report(output, kit_root):
    output = Path(output).expanduser().absolute()
    checks.require(not output.is_symlink() and (not output.exists()), 'Report directory must be new; existing files are preserved')
    checks.require(not output.resolve().is_relative_to(Path(kit_root).resolve()), 'Reports/examples must be outside the extracted kit')
    output.mkdir(parents=True)
    return output

def install_kit(record, prefix=None):
    kit = Path(record['_kit_root'])
    support = _load('spinforge_install_support', checks.checked_path(kit, 'install_support.py'))
    try:
        tag = support.runtime_tag()
    except support.InstallError as exc:
        raise TestKitError(str(exc)) from exc
    checks.require(tag == record['python_tag'], 'This kit targets another Python ABI; download the matching cp312/cp313 kit')
    profile = {'source_commit': record['source_commit'], 'version': record['version'], 'python_tag': tag, 'wheel_sha256': record['wheel']['sha256']}
    default = Path.home() / '.local/share/spinflow-user-tests' / f"{record['source_commit'][:12]}-{tag}-{record['wheel']['sha256'][:12]}"
    prefix = Path(prefix or default).expanduser().absolute()
    checks.require(not prefix.resolve().is_relative_to(kit), 'Installation must be outside the extracted kit')
    check_prefix(prefix, profile)
    try:
        with support.locked_prefix(prefix):
            previous = check_prefix(prefix, profile)
            python = prefix / 'bin/python'
            if previous and previous.get('complete') is True and python.is_file():
                audit_prefix(record, prefix)
                support.verify_environment(prefix, record['version'], ['gui'])
                return prefix
            prefix.mkdir(parents=True, exist_ok=True)
            state = {'owner': OWNER, **profile, 'complete': False}
            (prefix / MARKER).write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
            subprocess.run([sys.executable, '-I', '-m', 'venv', str(prefix)], check=True)
            subprocess.run([str(python), '-I', '-m', 'pip', '--isolated', 'install', '--disable-pip-version-check', '--no-index', '--only-binary=:all:', '--require-hashes', '--find-links', str(kit / 'wheelhouse'), '-r', str(checks.checked_path(kit, record['requirements_file']))], check=True)
            audit_prefix(record, prefix)
            support.verify_environment(prefix, record['version'], ['gui'])
            state['complete'] = True
            (prefix / MARKER).write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
    except support.InstallError as exc:
        raise TestKitError(str(exc)) from exc
    return prefix


def audit_prefix(record, prefix):
    """Run only the stdlib byte/origin audit before any product invocation."""
    kit = Path(record['_kit_root'])
    subprocess.run([str(prefix/'bin/python'), '-I', '-B',
                    str(checks.checked_path(kit, 'spinforge_test_support.py')),
                    '--audit-installed', str(kit/'manifest.json')], check=True)
MANUAL = '''# SpinForge manual usability feedback — NOT YET EVALUATED

Automatic checks and package provenance are in objective-report.json. They do
not fill these human answers or supply physical Ubuntu researcher acceptance.
Use the [offline GUI exercise](GUI_EXERCISE.md) beside this feedback form.

- [ ] Window text, controls and signed plots are readable on my display.
- [ ] I can open/edit a project, predict/reveal an event state and understand the result.
- [ ] I can simulate, cancel, save/reopen and hand off the intended 1D/2D dataset.
- [ ] The comparison controls and residual display are understandable in the advertised scope.
- [ ] I can locate my new files and repeat a run without overwriting prior work.

Desktop/session and display notes:

Steps that were confusing or failed (expected / observed):

Usability decision and intended workflow:

Do not attach private acquisition data without permission. The named synthetic
and public-data checks do not validate arbitrary experiments. Historical S19
still failed six of eighteen acquired targets; this kit does not repair it.
'''

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kit', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--prefix', type=Path, help='New or same-candidate owned installation; default printed below')
    parser.add_argument('--output', type=Path, help='New writable report/example directory outside the kit')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--verify-only', action='store_true', help='Install and run automatic CLI/array/origin checks without windows')
    modes.add_argument('--gui-check', action='store_true', help='Also run the genuine installed GUI checks and close normally')
    modes.add_argument('--open-gui', action='store_true', help='Run checks, then keep actual windows open for manual use (default)')
    args = parser.parse_args(argv)
    output = None
    try:
        record = checks.load_manifest(args.kit / 'manifest.json')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        output = new_report(args.output or Path.home() / f"spinforge-test-{record['source_commit'][:12]}-{stamp}", record['_kit_root'])
        print(f"SpinForge candidate {record['source_commit']} · {record['version']} · {record['python_tag']}", flush=True)
        print('Offline hash-locked wheelhouse; no source build or system-package changes.', flush=True)
        prefix = install_kit(record, args.prefix)
        print(f'Installation: {prefix}\nReports and new examples: {output}', flush=True)
        guide = checks.checked_path(Path(record['_kit_root']), record['manual_guide'])
        (output/'GUI_EXERCISE.md').write_text(
            f"Original extracted kit: {record['_kit_root']}\n\n" + guide.read_text(encoding='utf-8'),
            encoding='utf-8')
        manifest = Path(record['_kit_root']) / 'manifest.json'
        worker = Path(record['_kit_root']) / 'spinforge_acceptance_worker.py'
        subprocess.run([str(prefix / 'bin/python'), '-I', '-B', str(worker), '--manifest', str(manifest), '--output', str(output / 'automatic')], check=True, timeout=180)
        (output / 'MANUAL_FEEDBACK.md').write_text(MANUAL, encoding='utf-8')
        if not args.verify_only:
            checks.require(bool(os.environ.get('DISPLAY')), 'No desktop session with X11/Xwayland was detected. Use --verify-only here, or run on your Ubuntu desktop.')
            driver = Path(record['_kit_root']) / 'spinforge_gui_acceptance.py'
            command = [str(prefix / 'bin/python'), '-I', '-B', str(driver), '--manifest', str(manifest), '--output', str(output / 'gui')]
            if not args.gui_check:
                command.append('--interactive')
            subprocess.run(command, check=True, timeout=180 if args.gui_check else None,
                           env={**os.environ, 'QT_QPA_PLATFORM': 'xcb'})
        checks.write_json_new(output / 'objective-report.json', {'schema_version': '1', 'source_commit': record['source_commit'], 'source_tree': record['source_tree'], 'version': record['version'], 'wheel_sha256': record['wheel']['sha256'], 'automatic_status': 'PASS', 'gui_automatic_status': 'NOT_REQUESTED' if args.verify_only else 'PASS', 'manual_usability_status': 'NOT_EVALUATED', 'prefix': str(prefix), 'automatic_report': 'automatic/report.json', 'gui_report': None if args.verify_only else 'gui/gui-report.json'})
        print(f"Automatic checks PASS. Manual usability NOT EVALUATED.\nRead {output / 'MANUAL_FEEDBACK.md'}", flush=True)
        return 0
    except (TestKitError, OSError, ValueError, subprocess.SubprocessError) as exc:
        if output is not None:
            checks.write_json_new(output / 'failure.json', {'automatic_status': 'FAIL', 'manual_usability_status': 'NOT_EVALUATED', 'error': str(exc), 'existing_files_retained': True})
        print(f'SpinForge test stopped: {exc}', file=sys.stderr)
        print('No system packages or shell settings were changed. Keep the report; choose a new --output for another run.', file=sys.stderr)
        return 2
if __name__ == '__main__':
    raise SystemExit(main())

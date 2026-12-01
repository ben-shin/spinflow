"""Assemble a hash-locked offline user kit from an actual same-commit CI wheel."""
from __future__ import annotations
import argparse
from email.parser import BytesParser
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

def wheel_metadata(path):
    with zipfile.ZipFile(path) as archive:
        names = [i for i in archive.infolist() if i.filename.endswith('.dist-info/METADATA')]
        if len(names) != 1 or names[0].file_size > 2 << 20:
            raise ValueError('Invalid wheel metadata')
        metadata = BytesParser().parsebytes(archive.read(names[0]))
    name, version = (metadata['Name'], metadata['Version'])
    if not name or not version or (not re.fullmatch('[A-Za-z0-9_.+-]+', name + version)):
        raise ValueError('Invalid wheel distribution name/version')
    return (name, version)

def locked_requirements(wheelhouse):
    rows = {}
    for wheel in sorted(Path(wheelhouse).glob('*.whl')):
        name, version = wheel_metadata(wheel)
        key = re.sub('[-_.]+', '-', name).lower()
        if key in rows:
            raise ValueError('Duplicate distribution in offline wheelhouse')
        sha = hashlib.sha256(wheel.read_bytes()).hexdigest()
        requirement = name + ('[gui]' if key == 'spinflow' else '')
        rows[key] = (f'{requirement}=={version} --hash=sha256:{sha}', name, version)
    if 'spinflow' not in rows:
        raise ValueError('Main wheel is missing')
    return ('\n'.join((rows[k][0] for k in sorted(rows))) + '\n', {v[1]: v[2] for v in rows.values()})


def copy_manual_exercise(source_root, kit_root):
    """Bundle the offline instructions as a real, hash-listed kit asset."""
    name = 'GUI_EXERCISE.md'
    shutil.copyfile(Path(source_root)/'docs/spinforge-kit-exercise.md', Path(kit_root)/name)
    return name
PREPARE = r'''
import json,sys
from pathlib import Path
from nmrnext.io import write_dataset
from nmrnext.spinforge import load_project,simulate,result_to_dataset,spectrum_dataset
root=Path(sys.argv[1])
for project_name,stem in [('inept-hn.json','inept'),('hsqc-states.json','hsqc')]:
    result=simulate(load_project(root/project_name))
    write_dataset(result_to_dataset(result),root/(stem+'-fid.nmrh5'),format='native')
    write_dataset(spectrum_dataset(result,backend='native'),root/(stem+'-spectrum.nmrh5'),format='native')
'''
README = '''# Exact SpinForge Linux user-test kit

This is an experimental development candidate, not a release or general NMR
validation. Check the source commit and successful CI link in manifest.json.
Hashes establish byte identity/provenance, not a signed authentication claim.

Target: Ubuntu 24.04 x86-64, ordinary CPython 3.12 or 3.13 matching this kit.
Python's venv/ensurepip support and normal Qt/X11 system libraries are required.
The offline wheelhouse includes the pinned Python/Qt Essentials dependencies;
after downloading/extracting this kit, installation does not need PyPI or a C++
compiler. This kit is substantially larger than a core-only installation.

From this extracted folder, run one command on your Ubuntu desktop:

    python3 -I start-spinforge.py

It verifies bytes, installs into a candidate-owned directory under
~/.local/share/spinflow-user-tests/, runs actual installed CLI/array checks,
then runs/opens the genuine installed GUI. No activation or shell edits needed.
All new examples/reports are outside this kit, at the printed writable path.

Read [the offline GUI exercise](GUI_EXERCISE.md) for actual edit, predict/reveal,
signed spectrum comparison, optional Explore and 2D display steps using only
the supplied files. The report copies this exercise beside its blank feedback.

Explicit modes:

    python3 -I start-spinforge.py --verify-only
    python3 -I start-spinforge.py --gui-check
    python3 -I start-spinforge.py --open-gui

Use --prefix NEW_DIRECTORY and --output NEW_DIRECTORY for other locations.
Reruns reuse only the same exact owned candidate prefix and create new reports;
occupied outputs and unrelated directories are never overwritten. If Ubuntu
lacks venv or Qt system libraries, the runner reports the failure automatically.
The source guide lists standard system prerequisites; this tool never invokes
sudo or installs system packages.

objective-report.json and automatic/report.json contain machine assertions.
MANUAL_FEEDBACK.md is deliberately unfilled: remaining human work is readability,
discoverability, physical Linux interaction and workflow usability within the
named advertised scope, not redoing automated numerical assertions. S19's six
failed acquired-data targets remain separate; arbitrary experiments, vendor
parity and concentration accuracy are not certified.

To reclaim storage: close both windows; in your file manager move only the
printed candidate installation directory to Trash. Remove the kit/ZIP and
report folders separately if unwanted. Other SpinFlow installations and system
packages are unaffected. Keep useful reports before deleting them. For the
lighter headless/source route, use the existing source bootstrap without --gui;
this GUI tester kit does not change production runtime dependencies.
'''

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel', type=Path)
    parser.add_argument('--python', type=Path, help='Verified installed same-wheel interpreter for example generation')
    parser.add_argument('--unpack', type=Path, help='Check and extract an exact downloaded kit ZIP instead of building')
    parser.add_argument('--expected-sha256', help='Required SHA-256 of the downloaded ZIP')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--run-id', type=int, default=int(os.environ.get('GITHUB_RUN_ID', '0')))
    args = parser.parse_args(argv)
    if args.unpack:
        if args.wheel or args.python or (not args.expected_sha256):
            parser.error('--unpack requires --expected-sha256 and cannot build a wheel')
        spec = importlib.util.spec_from_file_location('spinforge_kit_support', Path(__file__).with_name('spinforge_test_support.py'))
        support = importlib.util.module_from_spec(spec)
        previous = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            spec.loader.exec_module(support)
        finally:
            sys.dont_write_bytecode = previous
        record = support.unpack_kit(args.unpack, args.output, args.expected_sha256)
        print(json.dumps({'source_commit': record['source_commit'], 'unpacked': str(args.output)}))
        return 0
    if not args.wheel or not args.python:
        parser.error('Building requires --wheel and --python')
    root = args.source_root.resolve()
    wheel = args.wheel.resolve(strict=True)
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        parser.error('Kit output must be new')
    if args.run_id <= 0:
        parser.error('Exact source CI run ID is required')
    if os.environ.get('GITHUB_REPOSITORY', 'ben-shin/spinflow') != 'ben-shin/spinflow':
        parser.error('Wrong source repository')

    def git(*parts):
        return subprocess.check_output(['git', '-C', str(root), *parts], text=True).strip()
    commit = git('rev-parse', 'HEAD')
    tree = git('rev-parse', 'HEAD^{tree}')
    if os.environ.get('GITHUB_SHA', commit) != commit:
        parser.error('Source commit differs from CI commit')
    if git('status', '--porcelain'):
        parser.error('Source checkout must be clean before kit assembly')
    name, version = wheel_metadata(wheel)
    match = re.fullmatch('spinflow-' + re.escape(version) + '-(cp312|cp313)-\\1-linux_x86_64\\.whl', wheel.name)
    if name.lower() != 'spinflow' or match is None:
        parser.error('Wrong native CI wheel name/ABI')
    tag = match.group(1)
    production = {}
    with zipfile.ZipFile(wheel) as archive:
        members = {n for n in archive.namelist() if n.startswith('nmrnext/') and (not n.endswith('/'))}
        expected = {p.removeprefix('src/') for p in git('ls-tree', '-r', '--name-only', commit, 'src/nmrnext').splitlines() if p.endswith('.py')}
        if {n for n in members if n.endswith('.py')} != expected:
            raise ValueError('Wheel nested Python inventory differs from source')
        for member in members:
            data = archive.read(member)
            production[member] = hashlib.sha256(data).hexdigest()
            source_path = 'src/' + member if member.endswith('.py') else 'compatibility/support.json' if member == 'nmrnext/support.json' else None
            if source_path:
                original = subprocess.check_output(['git', '-C', str(root), 'show', f'{commit}:{source_path}'])
                if data != original:
                    raise ValueError('Wheel member differs from committed source: ' + member)
    output.mkdir(parents=True)
    house = output / 'wheelhouse'
    house.mkdir()
    shutil.copyfile(wheel, house / wheel.name)
    subprocess.run([str(args.python), '-I', '-m', 'pip', '--isolated', 'download', '--index-url', 'https://pypi.org/simple', '--only-binary=:all:', '--dest', str(house), str(wheel) + '[gui]', 'pip==26.2.2'], check=True)
    requirements, dependencies = locked_requirements(house)
    (output / 'requirements.txt').write_text(requirements, encoding='utf-8', newline='\n')
    scripts = {'spinforge_user_test.py': 'start-spinforge.py', 'spinforge_test_support.py': 'spinforge_test_support.py', 'spinforge_acceptance_worker.py': 'spinforge_acceptance_worker.py', 'spinforge_gui_acceptance.py': 'spinforge_gui_acceptance.py', 'install.py': 'install_support.py'}
    for source, destination in scripts.items():
        shutil.copyfile(root / 'tools' / source, output / destination)
    for source in ('LICENSE', 'THIRD_PARTY_NOTICES'):
        shutil.copyfile(root / source, output / source)
    manual_guide = copy_manual_exercise(root, output)
    examples = output / 'examples'
    examples.mkdir()
    for file in ('inept-hn.json', 'hsqc-states.json'):
        shutil.copyfile(root / 'examples/spinforge' / file, examples / file)
    subprocess.run([str(args.python), '-I', '-c', PREPARE, str(examples)], cwd=output, check=True)
    (output / 'README.md').write_text(README, encoding='utf-8', newline='\n')
    files = {p.relative_to(output).as_posix(): {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(output.rglob('*')) if p.is_file()}
    record = {'schema_version': '1', 'kind': 'spinforge_user_test_kit', 'repository': 'ben-shin/spinflow', 'source_commit': commit, 'source_tree': tree, 'version': version, 'python_tag': tag, 'ci': {'run_id': args.run_id, 'url': f'https://github.com/ben-shin/spinflow/actions/runs/{args.run_id}'}, 'wheel': {'file': 'wheelhouse/' + wheel.name, **files['wheelhouse/' + wheel.name]}, 'requirements_file': 'requirements.txt', 'production_members': production, 'dependencies': dependencies, 'examples': {'inept_project': 'examples/inept-hn.json', 'states_project': 'examples/hsqc-states.json', 'inept_fid': 'examples/inept-fid.nmrh5', 'inept_spectrum': 'examples/inept-spectrum.nmrh5', 'states_fid': 'examples/hsqc-fid.nmrh5', 'states_spectrum': 'examples/hsqc-spectrum.nmrh5'}, 'files': files, 'installation': 'Offline hash-locked Python wheelhouse; OS Python/venv and Qt system prerequisites separate', 'wheelhouse_bytes': sum((p.stat().st_size for p in house.glob('*.whl'))), 'scope': 'Named small-spin/ideal States teaching cases; manual usability pending; historical S19 scientific failure unchanged'}
    record['manual_guide'] = manual_guide
    (output / 'manifest.json').write_text(json.dumps(record, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    spec = importlib.util.spec_from_file_location('spinforge_kit_support', output / 'spinforge_test_support.py')
    support = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        spec.loader.exec_module(support)
    finally:
        sys.dont_write_bytecode = previous
    support.load_manifest(output / 'manifest.json')
    archive_path = output.with_suffix('.zip')
    if archive_path.exists() or archive_path.is_symlink():
        raise ValueError('Kit ZIP output must be new')
    with zipfile.ZipFile(archive_path, 'x', compression=zipfile.ZIP_STORED) as archive:
        for path in sorted(output.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(output).as_posix())
    receipt = {'kit': str(output), 'source_commit': commit, 'python_tag': tag, 'files': len(files), 'wheelhouse_bytes': record['wheelhouse_bytes'], 'archive': archive_path.name, 'archive_bytes': archive_path.stat().st_size, 'archive_sha256': support.digest(archive_path)}
    with output.with_suffix('.build.json').open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(json.dumps(receipt))
    return 0
if __name__ == '__main__':
    raise SystemExit(main())

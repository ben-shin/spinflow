"""Standard-library integrity/origin checks shared by the consumer test kit."""
from __future__ import annotations
import hashlib
import importlib
import importlib.metadata
from importlib.machinery import PathFinder
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import sysconfig
import zipfile

class TestKitError(RuntimeError):
    """A candidate, installation or output could not be verified safely."""

def require(condition, message):
    if not condition:
        raise TestKitError(message)

def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def checked_path(root, name):
    require(type(name) is str and len(name) <= 300 and ('\\' not in name) and (':' not in name) and ('\x00' not in name), 'Invalid kit-relative path')
    relative = PurePosixPath(name)
    require(name == relative.as_posix() and (not relative.is_absolute()) and bool(relative.parts) and all((part not in ('.', '..') for part in relative.parts)), 'Kit paths must stay relative and cannot traverse directories')
    root = Path(root).resolve()
    path = root.joinpath(*relative.parts)
    require(not any((p.is_symlink() for p in (path, *path.parents) if p != root and p.is_relative_to(root))), 'Kit assets cannot be symlinks')
    require(path.resolve().is_relative_to(root), 'Kit path escapes its directory')
    return path

def _json(path):

    def unique(items):
        result = {}
        for key, value in items:
            require(key not in result, 'Duplicate manifest field')
            result[key] = value
        return result
    try:
        with Path(path).open('rb') as stream:
            raw = stream.read((1 << 20) + 1)
        require(len(raw) <= 1 << 20, 'Manifest exceeds 1 MiB')
        return json.loads(raw, object_pairs_hook=unique, parse_constant=lambda _: (_ for _ in ()).throw(TestKitError('Nonfinite manifest number')))
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, TestKitError):
            raise
        raise TestKitError('Cannot read finite kit manifest') from exc

def _sha(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{64}', value) is not None

def load_manifest(path):
    path = Path(path).absolute()
    require(not path.is_symlink(), 'Manifest cannot be a symlink')
    record = _json(path)
    require(type(record) is dict and record.get('schema_version') == '1' and (record.get('kind') == 'spinforge_user_test_kit') and (record.get('repository') == 'ben-shin/spinflow'), 'Unknown tester-kit manifest')
    for field in ('source_commit', 'source_tree'):
        require(type(record.get(field)) is str and re.fullmatch('[a-f0-9]{40}', record[field]), 'An exact source commit and tree are required')
    require(type(record.get('version')) is str and re.fullmatch('\\d+\\.\\d+\\.\\d+(?:(?:a|b|rc)\\d+)?', record['version']), 'Invalid package version')
    require(record.get('python_tag') in ('cp312', 'cp313'), 'Unsupported tester-kit Python ABI')
    ci = record.get('ci')
    require(type(ci) is dict and type(ci.get('run_id')) is int and (ci['run_id'] > 0) and (ci.get('url') == f"https://github.com/ben-shin/spinflow/actions/runs/{ci['run_id']}"), 'Invalid source CI provenance')
    root = path.parent.resolve()
    files = record.get('files')
    require(type(files) is dict and 1 <= len(files) <= 256, 'Incomplete or excessive kit file list')
    total = 0
    for name, pin in files.items():
        target = checked_path(root, name)
        require(type(pin) is dict and set(pin) == {'bytes', 'sha256'} and (type(pin['bytes']) is int) and (0 < pin['bytes'] <= 512 << 20) and _sha(pin['sha256']), 'Invalid asset witness')
        total += pin['bytes']
        require(total <= 1 << 30, 'Kit exceeds 1 GiB')
        require(target.is_file() and target.stat().st_size == pin['bytes'] and (digest(target) == pin['sha256']), f'Kit asset differs or is missing: {name}')
    wheel = record.get('wheel')
    require(type(wheel) is dict and set(wheel) == {'file', 'bytes', 'sha256'}, 'Missing wheel witness')
    require(type(wheel['file']) is str and wheel['file'] in files and (files[wheel['file']] == {k: wheel[k] for k in ('bytes', 'sha256')}), 'Wheel witness differs from kit file witness')
    expected_name = f"spinflow-{record['version']}-{record['python_tag']}-{record['python_tag']}-linux_x86_64.whl"
    require(wheel['file'] == 'wheelhouse/' + expected_name, 'Wheel filename does not match the candidate ABI/version')
    production = record.get('production_members')
    require(type(production) is dict and 1 <= len(production) <= 128 and ({'nmrnext/__init__.py', 'nmrnext/spinforge/__init__.py'} <= set(production)), 'Incomplete package witness')
    try:
        with zipfile.ZipFile(checked_path(root, wheel['file'])) as archive:
            names = archive.namelist()
            require(len(names) == len(set(names)), 'Duplicate wheel member')
            members = {n for n in names if n.startswith('nmrnext/') and (not n.endswith('/'))}
            require(members == set(production), 'Wheel package inventory differs from its source witness')
            require(sum((i.file_size for i in archive.infolist())) <= 64 << 20, 'Excessive main-wheel payload')
            for name, sha in production.items():
                checked_path(root, name)
                require(_sha(sha) and hashlib.sha256(archive.read(name)).hexdigest() == sha, 'Wheel production member differs from source witness')
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        raise TestKitError('Cannot verify main wheel') from exc
    requirements = record.get('requirements_file')
    require(type(requirements) is str and requirements in files, 'Missing hash-locked offline requirements')
    lines = checked_path(root, requirements).read_text(encoding='utf-8').splitlines()
    locked = []
    for line in lines:
        if not line.strip():
            continue
        match = re.fullmatch('([A-Za-z0-9_.-]+)(?:\\[gui\\])?==([A-Za-z0-9_.+!-]+) --hash=sha256:([a-f0-9]{64})', line)
        require(match is not None, 'Requirements must be static pinned wheel hashes, without network URLs/options')
        locked.append(match.group(3))
    wheel_hashes = [pin['sha256'] for name, pin in files.items() if name.startswith('wheelhouse/') and name.endswith('.whl')]
    require(len(locked) == len(set(locked)) and set(locked) == set(wheel_hashes), 'Offline lock must cover exactly the supplied wheels')
    examples = record.get('examples')
    require(type(examples) is dict and {'inept_project', 'states_project'} <= set(examples) and all((type(name) is str and name in files for name in examples.values())), 'Missing portable examples')
    dependencies = record.get('dependencies', {})
    require(type(dependencies) is dict and len(dependencies) <= 128 and all((type(name) is str and type(version) is str and re.fullmatch('[A-Za-z0-9_.-]+', name) and re.fullmatch('[A-Za-z0-9_.+!-]+', version) for name, version in dependencies.items())), 'Invalid dependency inventory')
    for script in ('start-spinforge.py', 'install_support.py', 'spinforge_test_support.py', 'spinforge_acceptance_worker.py', 'spinforge_gui_acceptance.py'):
        require(script in files, 'Incomplete kit launcher/worker files')
    require(record.get('manual_guide') == 'GUI_EXERCISE.md' and 'GUI_EXERCISE.md' in files,
            'Missing kit-local offline GUI exercise')
    result = dict(record)
    result['_kit_root'] = str(root)
    return result

def unpack_kit(archive_path, destination, expected_sha256):
    """Check the downloaded artifact before extracting a bounded, new kit.

    SHA-256 records byte identity. It does not authenticate a download unless
    the expected digest came from an independently trusted source.
    """
    archive_path = Path(archive_path)
    destination = Path(destination).absolute()
    require(_sha(expected_sha256) and digest(archive_path) == expected_sha256, 'Downloaded kit ZIP differs from its recorded SHA-256')
    require(not destination.exists() and (not destination.is_symlink()), 'Extraction directory must be new')
    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = archive.infolist()
            names = [item.filename for item in members]
            require(1 <= len(members) <= 257 and len(set(names)) == len(names), 'Duplicate or excessive kit ZIP members')
            require('manifest.json' in names, 'Kit ZIP has no manifest')
            total = 0
            for item in members:
                checked_path(destination, item.filename)
                mode = item.external_attr >> 16
                require(not item.is_dir() and (not stat.S_ISLNK(mode)) and (stat.S_IFMT(mode) in (0, stat.S_IFREG)), 'Kit ZIP may contain regular files only')
                require(0 < item.file_size <= 512 << 20, 'Invalid kit ZIP payload size')
                total += item.file_size
                require(total <= (1 << 30) + (1 << 20), 'Kit ZIP exceeds its payload budget')
            destination.mkdir(parents=True)
            for item in members:
                target = checked_path(destination, item.filename)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output, length=1 << 20)
        result = load_manifest(destination / 'manifest.json')
        require(set(names) == set(result['files']) | {'manifest.json'}, 'Kit ZIP contains unlisted assets')
        return result
    except (OSError, zipfile.BadZipFile) as exc:
        raise TestKitError('Cannot extract kit; any partial new directory was retained') from exc

def audit_installed(manifest_path):
    """Audit candidate bytes, import resolution and ABI without product imports.

    This uses only the standard library and reads installed files/metadata.
    It assumes a trustworthy interpreter/OS; it does not execute nmrnext,
    its native extension, doctor, GUI, or distribution entry points.
    """
    record = load_manifest(manifest_path)
    tag = f'cp{sys.version_info.major}{sys.version_info.minor}'
    require(sys.implementation.name == 'cpython' and tag == record['python_tag'] and
            not sysconfig.get_config_var('Py_GIL_DISABLED') and not getattr(sys, 'abiflags', ''),
            'Installed interpreter has the wrong ABI')
    prefix = Path(sys.prefix).resolve()
    spec = PathFinder.find_spec('nmrnext', sys.path)
    require(spec is not None and type(spec.origin) is str and
            spec.submodule_search_locations is not None, 'Cannot locate installed package without importing it')
    init = Path(spec.origin)
    package_path = init.parent.resolve()
    require(not init.is_symlink() and init.name == '__init__.py' and
            package_path.is_relative_to(prefix) and
            list(spec.submodule_search_locations) == [str(init.parent)],
            'Package import resolution is outside the installed prefix or ambiguous')
    try:
        distribution = importlib.metadata.distribution('spinflow')
    except importlib.metadata.PackageNotFoundError as exc:
        raise TestKitError('Missing installed spinflow distribution metadata') from exc
    require(distribution.version == record['version'] and
            Path(distribution.locate_file('nmrnext/__init__.py')).resolve() == init.resolve(),
            'Distribution metadata does not identify the selected installed package/version')
    for member, sha in record['production_members'].items():
        relative = PurePosixPath(member).relative_to('nmrnext')
        target = checked_path(package_path, relative.as_posix())
        require(target.is_file() and digest(target) == sha,
                f'Installed production member differs: {member}')
    installed = {p.relative_to(package_path).as_posix() for p in package_path.rglob('*')
                 if p.is_file() and '__pycache__' not in p.relative_to(package_path).parts}
    expected = {str(PurePosixPath(name).relative_to('nmrnext')) for name in record['production_members']}
    require(installed == expected, 'Installed package inventory differs from the exact wheel')
    native_spec = PathFinder.find_spec('nmrnext._native', [str(package_path)])
    suffix = sysconfig.get_config_var('EXT_SUFFIX')
    require(native_spec is not None and type(native_spec.origin) is str and type(suffix) is str,
            'Cannot locate the native extension for this interpreter ABI')
    native_path = Path(native_spec.origin)
    require(native_path.name == '_native'+suffix and native_path.parent.resolve() == package_path and
            'nmrnext/'+native_path.name in record['production_members'],
            'Native extension origin or ABI differs from the selected wheel')
    dependencies = {}
    for name, version in record.get('dependencies', {}).items():
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError as exc:
            raise TestKitError(f'Missing installed dependency: {name}') from exc
        require(actual == version, f'Installed dependency version differs: {name}')
        dependencies[name] = actual
    record['_installed'] = {'prefix': str(prefix), 'version': record['version'], 'python_tag': tag,
                            'package_path': str(package_path), 'member_count': len(record['production_members']),
                            'native_path': str(native_path), 'modules': {}, 'dependencies': dependencies,
                            'preimport_byte_origin_abi_audit': 'PASS'}
    return record


def verify_installed(manifest_path):
    """Audit every production byte first, then check live native/version origins."""
    record = audit_installed(manifest_path)
    package = importlib.import_module('nmrnext')
    native = importlib.import_module('nmrnext._native')
    require(package.__version__ == native.__version__ == record['version'],
            'Installed package/native/distribution versions differ')
    expected_package = Path(record['_installed']['package_path'])
    require(Path(package.__file__).resolve() == expected_package/'__init__.py' and
            Path(native.__file__).resolve() == Path(record['_installed']['native_path']).resolve(),
            'Live product/native origins differ from the audited files')
    modules = {}
    for name, module in sorted(sys.modules.items()):
        if name == 'nmrnext' or name.startswith('nmrnext.'):
            file = getattr(module, '__file__', None)
            if file:
                actual = Path(file).resolve()
                require(actual.is_relative_to(expected_package), 'Imported source-checkout module leaked into test')
                modules[name] = str(actual)
    record['_installed']['modules'] = modules
    return record

def write_json_new(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Audit installed candidate files without product imports')
    parser.add_argument('--audit-installed', type=Path, required=True)
    args = parser.parse_args()
    try:
        audited = audit_installed(args.audit_installed)
        print(json.dumps(audited['_installed'], sort_keys=True))
    except (TestKitError, OSError, ValueError) as exc:
        print(f'Pre-import candidate audit failed: {exc}', file=sys.stderr)
        raise SystemExit(2)

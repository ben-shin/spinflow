"""Consumer kit integrity and ownership guards before installation or launch."""
import hashlib
import importlib.util
import json
import sys
import sysconfig
from pathlib import Path
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def module(name):
    path = ROOT/'tools'/f'{name}.py'
    assert path.is_file(), f'{name} consumer tool is not implemented'
    spec = importlib.util.spec_from_file_location(name,path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def kit(tmp_path):
    folder=tmp_path/'kit';folder.mkdir()
    tag = f'cp{sys.version_info.major}{sys.version_info.minor}'
    if tag not in ('cp312','cp313'):
        tag = 'cp313'  # Benign fixture only; the real kit refuses other interpreters.
    wheel=folder/f'wheelhouse/spinflow-0.4.0b2-{tag}-{tag}-linux_x86_64.whl'
    wheel.parent.mkdir()
    members={'nmrnext/__init__.py':b'__version__="0.4.0b2"\n',
             'nmrnext/spinforge/__init__.py':b'"test fixture"\n',
             'nmrnext/_native'+sysconfig.get_config_var('EXT_SUFFIX'):b'native fixture'}
    with zipfile.ZipFile(wheel,'w')as z:
        for name,data in members.items():z.writestr(name,data)
        z.writestr('spinflow-0.4.0b2.dist-info/METADATA','Metadata-Version: 2.1\nName: spinflow\nVersion: 0.4.0b2\n')
    digest=hashlib.sha256(wheel.read_bytes()).hexdigest()
    (folder/'requirements.txt').write_text(f'spinflow[gui]==0.4.0b2 --hash=sha256:{digest}\n')
    for name in ['start-spinforge.py','install_support.py','spinforge_acceptance_worker.py','spinforge_gui_acceptance.py','spinforge_test_support.py']:
        (folder/name).write_text('# consumer fixture\n')
    (folder/'examples').mkdir();(folder/'examples/inept-hn.json').write_text('{}')
    (folder/'examples/hsqc-states.json').write_text('{}')
    (folder/'GUI_EXERCISE.md').write_text('# Offline manual exercise\n')
    record={'schema_version':'1','kind':'spinforge_user_test_kit','repository':'ben-shin/spinflow',
            'source_commit':'a'*40,'source_tree':'b'*40,'version':'0.4.0b2','python_tag':tag,
            'wheel':{'file':wheel.relative_to(folder).as_posix(),'bytes':wheel.stat().st_size,'sha256':digest},
            'requirements_file':'requirements.txt','manual_guide':'GUI_EXERCISE.md',
            'production_members':{n:hashlib.sha256(d).hexdigest()for n,d in members.items()},
            'examples':{'inept_project':'examples/inept-hn.json','states_project':'examples/hsqc-states.json'},
            'files':{},'ci':{'run_id':123,'url':'https://github.com/ben-shin/spinflow/actions/runs/123'},
            'installation':'offline wheelhouse; OS prerequisites separate'}
    for p in folder.rglob('*'):
        if p.is_file():record['files'][p.relative_to(folder).as_posix()]={'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    (folder/'manifest.json').write_text(json.dumps(record))
    return folder,record


def test_valid_kit_is_hash_checked_before_use(tmp_path):
    support=module('spinforge_test_support');folder,record=kit(tmp_path)
    loaded=support.load_manifest(folder/'manifest.json')
    assert loaded['source_commit']==record['source_commit']
    assert Path(loaded['_kit_root'])==folder.resolve()


@pytest.mark.parametrize('change',['corrupt','escape','duplicate','missing_member','network_lock'])
def test_corruption_traversal_incomplete_witness_and_network_lock_refused(tmp_path,change):
    support=module('spinforge_test_support');folder,record=kit(tmp_path)
    if change=='corrupt':(folder/record['wheel']['file']).write_bytes(b'changed')
    elif change=='escape':record['files']['../outside']={'bytes':0,'sha256':'0'*64}
    elif change=='duplicate':
        (folder/'manifest.json').write_text('{"schema_version":"1","schema_version":"1"}')
    elif change=='missing_member':record['production_members'].pop('nmrnext/spinforge/__init__.py')
    else:
        p=folder/'requirements.txt';p.write_text('spinflow @ https://example.invalid/package.whl\n')
        record['files']['requirements.txt']={'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    if change!='duplicate':(folder/'manifest.json').write_text(json.dumps(record))
    with pytest.raises(support.TestKitError):support.load_manifest(folder/'manifest.json')


def test_unrelated_prefix_and_same_version_other_commit_are_preserved(tmp_path):
    launcher=module('spinforge_user_test');prefix=tmp_path/'user-prefix';prefix.mkdir()
    user_file=prefix/'notes.txt';user_file.write_text('preserve')
    profile={'source_commit':'a'*40,'version':'0.4.0b2','python_tag':'cp313','wheel_sha256':'b'*64}
    with pytest.raises(launcher.TestKitError):launcher.check_prefix(prefix,profile)
    assert user_file.read_text()=='preserve'
    user_file.unlink()
    (prefix/launcher.MARKER).write_text(json.dumps({'owner':launcher.OWNER,**profile,'source_commit':'c'*40,'complete':True}))
    with pytest.raises(launcher.TestKitError):launcher.check_prefix(prefix,profile)


def test_reports_cannot_overwrite_or_write_inside_extracted_kit(tmp_path):
    launcher=module('spinforge_user_test');folder,record=kit(tmp_path)
    with pytest.raises(launcher.TestKitError):launcher.new_report(folder/'results',folder)
    output=tmp_path/'report';output.mkdir();(output/'notes').write_text('keep')
    with pytest.raises(launcher.TestKitError):launcher.new_report(output,folder)
    assert (output/'notes').read_text()=='keep'


def test_downloaded_zip_is_checked_before_extraction(tmp_path):
    support=module('spinforge_test_support');folder,record=kit(tmp_path)
    archive=tmp_path/'kit.zip'
    with zipfile.ZipFile(archive,'w')as z:
        for p in folder.rglob('*'):
            if p.is_file():z.write(p,p.relative_to(folder).as_posix())
    assert hasattr(support,'unpack_kit'),'Exact artifact roundtrip unpacker is not implemented'
    output=tmp_path/'unpacked'
    with pytest.raises(support.TestKitError):support.unpack_kit(archive,output,'0'*64)
    assert not output.exists()
    loaded=support.unpack_kit(archive,output,hashlib.sha256(archive.read_bytes()).hexdigest())
    assert loaded['source_commit']==record['source_commit']
    with pytest.raises(support.TestKitError):support.unpack_kit(archive,output,hashlib.sha256(archive.read_bytes()).hexdigest())


def test_wrong_abi_or_unsupported_platform_never_writes_prefix(tmp_path,monkeypatch):
    from types import SimpleNamespace
    launcher=module('spinforge_user_test');folder,record=kit(tmp_path)
    record['_kit_root']=str(folder)
    class InstallError(RuntimeError):pass
    support=SimpleNamespace(InstallError=InstallError,runtime_tag=lambda:'cp312' if record['python_tag']=='cp313' else 'cp313')
    monkeypatch.setattr(launcher,'_load',lambda *args:support)
    prefix=tmp_path/'new-prefix'
    with pytest.raises(launcher.TestKitError):launcher.install_kit(record,prefix)
    assert not prefix.exists()
    def unsupported():raise InstallError('Ubuntu24 CP312/313 required')
    support.runtime_tag=unsupported
    with pytest.raises(launcher.TestKitError):launcher.install_kit(record,prefix)
    assert not prefix.exists()


def test_tampered_kit_stops_launcher_before_pip(tmp_path,monkeypatch):
    launcher=module('spinforge_user_test');folder,record=kit(tmp_path)
    (folder/record['wheel']['file']).write_bytes(b'incomplete download')
    calls=[]
    monkeypatch.setattr(launcher.subprocess,'run',lambda *args,**kwargs:calls.append(args))
    assert launcher.main(['--kit',str(folder),'--prefix',str(tmp_path/'prefix'),'--verify-only'])==2
    assert calls==[] and not(tmp_path/'prefix').exists()


@pytest.mark.parametrize('member,mode', [('../escape',0), ('link',0o120777 << 16)])
def test_zip_traversal_and_symbolic_links_refused_without_extraction(tmp_path, member, mode):
    support = module('spinforge_test_support')
    archive = tmp_path/'bad.zip'
    with zipfile.ZipFile(archive,'w') as output:
        output.writestr('manifest.json','{}')
        entry = zipfile.ZipInfo(member)
        entry.external_attr = mode
        output.writestr(entry,'target')
    target = tmp_path/'new'
    with pytest.raises(support.TestKitError):
        support.unpack_kit(archive,target,support.digest(archive))
    assert not target.exists() and not (tmp_path/'escape').exists()


@pytest.mark.parametrize('field,value',[('requirements_file',[]),('examples',{'inept_project':[],'states_project':'x'}),
                                      ('dependencies',[]),('wheel',{'file':[],'bytes':1,'sha256':'a'*64})])
def test_malformed_inventory_fields_are_reported_as_kit_errors(tmp_path,field,value):
    support = module('spinforge_test_support')
    folder, record = kit(tmp_path)
    record[field] = value
    (folder/'manifest.json').write_text(json.dumps(record))
    with pytest.raises(support.TestKitError):
        support.load_manifest(folder/'manifest.json')


def test_owned_partial_install_can_retry_without_deleting_unrelated_content(tmp_path,monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    import subprocess
    launcher = module('spinforge_user_test')
    folder, record = kit(tmp_path)
    record['_kit_root'] = str(folder)
    prefix = tmp_path/'prefix'
    class InstallError(RuntimeError):
        pass
    verified = []
    installer = SimpleNamespace(InstallError=InstallError,runtime_tag=lambda:record['python_tag'],
                                locked_prefix=lambda p:nullcontext(),
                                verify_environment=lambda *a:verified.append(a))
    monkeypatch.setattr(launcher,'_load',lambda *args:installer)
    def fail_venv(command,**kwargs):
        (prefix/'partial-note').write_text('retain me')
        raise subprocess.CalledProcessError(1,command)
    monkeypatch.setattr(launcher.subprocess,'run',fail_venv)
    with pytest.raises(subprocess.CalledProcessError):
        launcher.install_kit(record,prefix)
    assert json.loads((prefix/launcher.MARKER).read_text())['complete'] is False
    calls = []
    monkeypatch.setattr(launcher.subprocess,'run',lambda command,**kwargs:calls.append(command))
    assert launcher.install_kit(record,prefix) == prefix
    assert len(calls) == 3 and '--audit-installed' in calls[-1] and verified
    assert (prefix/'partial-note').read_text() == 'retain me'
    # Even a formerly complete marker cannot bypass recreation of missing bin/python.
    calls.clear()
    launcher.install_kit(record,prefix)
    assert len(calls) == 3


def test_no_x11_reports_failure_and_never_claims_gui_or_manual_pass(tmp_path,monkeypatch):
    launcher = module('spinforge_user_test')
    folder, record = kit(tmp_path)
    monkeypatch.delenv('DISPLAY',raising=False)
    monkeypatch.delenv('WAYLAND_DISPLAY',raising=False)
    monkeypatch.setattr(launcher,'install_kit',lambda *a:tmp_path/'prefix')
    calls = []
    monkeypatch.setattr(launcher.subprocess,'run',lambda command,**kwargs:calls.append(command))
    output = tmp_path/'result'
    assert launcher.main(['--kit',str(folder),'--gui-check','--output',str(output)]) == 2
    assert len(calls) == 1
    failure = json.loads((output/'failure.json').read_text())
    assert 'No desktop session' in failure['error']
    assert failure['manual_usability_status'] == 'NOT_EVALUATED'
    assert not (output/'objective-report.json').exists()


@pytest.mark.parametrize('change',[None,'init','native','outside','abi','extra_module'])
def test_preimport_audit_checks_complete_installed_bytes_origins_and_native_abi(tmp_path,monkeypatch,change):
    from types import SimpleNamespace
    support = module('spinforge_test_support')
    folder, record = kit(tmp_path)
    prefix = tmp_path/'prefix'
    site = prefix/'lib/python3.13/site-packages'
    package = site/'nmrnext'
    with zipfile.ZipFile(folder/record['wheel']['file']) as archive:
        for member in record['production_members']:
            path = site/member
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(archive.read(member))
    native = next(package.glob('_native*'))
    if change == 'init':
        (package/'__init__.py').write_text('# benign changed init, never imported\n')
    elif change == 'native':
        native.write_bytes(b'benign changed binary fixture, never loaded')
    elif change == 'extra_module':
        (package/'unexpected.py').write_text('# must not be importable\n')
    location = tmp_path/'outside' if change == 'outside' else package
    original_find = support.PathFinder.find_spec
    def find(name,path=None,target=None):
        if name == 'nmrnext':
            return SimpleNamespace(origin=str(location/'__init__.py'),submodule_search_locations=[str(location)])
        if name == 'nmrnext._native':
            return SimpleNamespace(origin=str(native))
        return original_find(name,path,target)
    monkeypatch.setattr(support.PathFinder,'find_spec',find)
    monkeypatch.setattr(support.sys,'prefix',str(prefix))
    monkeypatch.setattr(support.importlib.metadata,'distribution',
                        lambda name:SimpleNamespace(version=record['version'],locate_file=lambda path:site/path))
    original_config = support.sysconfig.get_config_var
    monkeypatch.setattr(support.sysconfig,'get_config_var',
                        lambda name:('.wrong-abi.so' if change=='abi' else native.name.removeprefix('_native'))
                        if name=='EXT_SUFFIX' else original_config(name))
    original_import = support.importlib.import_module
    imports = []
    def no_product(name,*args,**kwargs):
        if name == 'nmrnext' or name.startswith('nmrnext.'):
            imports.append(name)
            pytest.fail('Product/native must not execute before complete byte/origin/ABI refusal')
        return original_import(name,*args,**kwargs)
    monkeypatch.setattr(support.importlib,'import_module',no_product)
    if change is None:
        audited = support.audit_installed(folder/'manifest.json')
        assert audited['_installed']['preimport_byte_origin_abi_audit'] == 'PASS'
    else:
        with pytest.raises(support.TestKitError):
            support.verify_installed(folder/'manifest.json')
    assert imports == []


@pytest.mark.parametrize('reused',[False,True])
def test_fresh_and_reused_prefix_audit_precedes_doctor_and_product_calls(tmp_path,monkeypatch,reused):
    from contextlib import nullcontext
    from types import SimpleNamespace
    import subprocess
    launcher = module('spinforge_user_test')
    folder, record = kit(tmp_path)
    record['_kit_root'] = str(folder)
    prefix = tmp_path/'prefix'
    class InstallError(RuntimeError):
        pass
    invoked = []
    installer = SimpleNamespace(InstallError=InstallError,runtime_tag=lambda:record['python_tag'],
                               locked_prefix=lambda p:nullcontext(),
                               verify_environment=lambda *a:invoked.append('doctor'))
    monkeypatch.setattr(launcher,'_load',lambda *a:installer)
    if reused:
        (prefix/'bin').mkdir(parents=True)
        (prefix/'bin/python').write_text('benign interpreter fixture')
        profile = {'owner':launcher.OWNER,'source_commit':record['source_commit'],'version':record['version'],
                   'python_tag':record['python_tag'],'wheel_sha256':record['wheel']['sha256'],'complete':True}
        (prefix/launcher.MARKER).write_text(json.dumps(profile))
    def run(command,**kwargs):
        if '--audit-installed' in command:
            invoked.append('audit-refusal')
            raise subprocess.CalledProcessError(2,command)
        invoked.append('venv' if 'venv' in command else 'offline-pip')
    monkeypatch.setattr(launcher.subprocess,'run',run)
    with pytest.raises(subprocess.CalledProcessError):
        launcher.install_kit(record,prefix)
    assert invoked == (['audit-refusal'] if reused else ['venv','offline-pip','audit-refusal'])
    if not reused:
        assert json.loads((prefix/launcher.MARKER).read_text())['complete'] is False


def test_kit_manual_exercise_is_bundled_linked_and_guarded(tmp_path):
    import re
    builder = module('build_spinforge_test_kit')
    folder, record = kit(tmp_path)
    name = builder.copy_manual_exercise(ROOT,folder)
    assert name == record['manual_guide']
    assert (folder/name).read_bytes() == (ROOT/'docs/spinforge-kit-exercise.md').read_bytes()
    links = re.findall(r'\]\(([^)]+)\)',builder.README)
    assert links and all((folder/path).is_file() for path in links)
    assert 'GUI_EXERCISE.md' in module('spinforge_user_test').MANUAL
    text = (folder/name).read_text(encoding='utf-8')
    for control in ('Apply system changes','Predict before reveal','Run declared exploration',
                    'Check grid and compare','Send shown data to Workbench'):
        assert control in text
    support = module('spinforge_test_support')
    (folder/name).unlink()
    with pytest.raises(support.TestKitError):
        support.load_manifest(folder/'manifest.json')


def test_documented_noise_command_parses_with_positional_output():
    import re,shlex
    from nmrnext.cli import _parser
    guide = (ROOT/'docs/spinforge-explore.md').read_text(encoding='utf-8')
    command = re.search(r'spinflow forge simulate[^`]+',guide).group(0).replace('\\\n',' ')
    parsed = _parser().parse_args(shlex.split(command)[1:])
    assert parsed.output == 'new-noisy-fid.nmrh5'
    assert parsed.noise_std == .01 and parsed.noise_seed == 42

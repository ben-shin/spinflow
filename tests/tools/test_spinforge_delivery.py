"""Delivery-harness regressions; source probes do not claim installed origins."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT/'tools'/f'{name}.py')
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def test_exact_rest_metadata_and_raw_body_are_checked_without_logging_credentials(tmp_path,monkeypatch):
    fetcher = module('fetch_spinforge_ci_artifact')
    payload = b'benign exact raw ZIP fixture'
    receipt = {'archive':'spinforge-user-test-cp312.zip','archive_bytes':len(payload),
               'archive_sha256':hashlib.sha256(payload).hexdigest(),'source_commit':'a'*40}
    metadata = {'id':5,'name':receipt['archive'],'size_in_bytes':len(payload),'expired':False,
                'digest':'sha256:'+receipt['archive_sha256'],'workflow_run':{'id':7,'head_sha':'a'*40}}
    path = tmp_path/'build.json'
    path.write_text(json.dumps(receipt))
    calls = []
    def curl(command,**kwargs):
        calls.append(command)
        assert '--location-trusted' not in command
        if command[-1].endswith('/zip'):
            assert '--location' in command
            kwargs['stdout'].write(payload)
            return SimpleNamespace(returncode=0)
        return SimpleNamespace(returncode=0,stdout=json.dumps(metadata).encode())
    monkeypatch.setenv('GH_TOKEN','benign-test-token')
    monkeypatch.setattr(fetcher.subprocess,'run',curl)
    proof = fetcher.fetch(5,7,'a'*40,path,tmp_path/'download')
    assert proof['sha256'] == receipt['archive_sha256'] and len(calls)==2
    assert 'benign-test-token' not in json.dumps(proof)
    for field,value in [('id',6),('name','../escape.zip'),('digest','sha256:'+'b'*64),
                        ('size_in_bytes',1),('expired',True),('workflow_run',{'id':8,'head_sha':'b'*40})]:
        with pytest.raises(ValueError):
            fetcher.validate_metadata({**metadata,field:value},receipt,5,7,'a'*40)


def test_actual_states_science_and_same_samples_fft_keep_their_original_gates():
    from nmrnext.spinforge import example_project,simulate,result_to_dataset,spectrum_dataset
    worker = module('spinforge_acceptance_worker')
    result = simulate(example_project('hsqc-states'))
    raw = result_to_dataset(result).data
    spectrum = spectrum_dataset(result,backend='native').data
    checks = worker.check_states_spectrum(raw,spectrum)
    assert checks['same_actual_input_transform']['atol'] == 2e-11
    assert checks['full_ideal_spectrum']['atol'] == 16384*2e-11
    diagnostic = checks['original_rounded_trig_joint_comparison']
    assert diagnostic['status'] in ('PASS','FAIL') and diagnostic['atol']==2e-11
    assert diagnostic['status'] == ('FAIL' if diagnostic['mismatched_elements'] else 'PASS')
    assert checks['full_ideal_spectrum']['signed_peak'] > 0
    changed = np.array(spectrum,copy=True)
    changed[2,0,0] += 1e-5
    with pytest.raises(AssertionError):
        worker.check_states_spectrum(raw,changed)


def test_complete_worker_source_probe_reaches_comparison_roundtrip_and_final_guard(tmp_path,monkeypatch):
    """Real product/CLI/native processing; isolated installation gates bypassed."""
    kit = tmp_path/'kit'
    (kit/'examples').mkdir(parents=True)
    for name in ('inept-hn.json','hsqc-states.json'):
        shutil.copyfile(ROOT/'examples/spinforge'/name,kit/'examples'/name)
    shutil.copyfile(ROOT/'tools/spinforge_test_support.py',kit/'spinforge_test_support.py')
    (kit/'manifest.json').write_text('{}')
    record = {'_kit_root':str(kit),'source_commit':'SOURCE_PROBE_NOT_INSTALLED',
              'source_tree':'SOURCE_PROBE_NOT_INSTALLED','version':'source-probe',
              'wheel':{'sha256':'NOT_AN_INSTALLED_WHEEL'},
              'examples':{'inept_project':'examples/inept-hn.json','states_project':'examples/hsqc-states.json'},
              '_installed':{'mode':'source probe; installation gates bypassed explicitly'}}
    guard_calls = []
    def probe_verify(path):
        guard_calls.append(str(path))
        return record
    worker = module('spinforge_acceptance_worker')
    original_loader = worker.importlib.util.spec_from_file_location
    def spec(name,path,*args,**kwargs):
        result = original_loader(name,path,*args,**kwargs)
        if Path(path) == kit/'spinforge_test_support.py':
            execute = result.loader.exec_module
            def load(target):
                execute(target)
                target.verify_installed = probe_verify
            result.loader.exec_module = load
        return result
    monkeypatch.setattr(worker.importlib.util,'spec_from_file_location',spec)
    real_run = worker.subprocess.run
    commands = []
    def source_cli(command,**kwargs):
        # -I would select another installed package. Only this explicit source
        # probe removes it; the distributed worker keeps -I unchanged.
        assert '-I' in command and 'nmrnext' in command
        commands.append(command)
        command = [part for part in command if part!='-I']
        kwargs['env'] = {**os.environ,'PYTHONPATH':str(ROOT/'src')}
        return real_run(command,**kwargs)
    monkeypatch.setattr(worker.subprocess,'run',source_cli)
    output = tmp_path/'objective'
    assert worker.main(['--manifest',str(kit/'manifest.json'),'--output',str(output)])==0
    report = json.loads((output/'report.json').read_text())
    assert report['installed']['mode'].startswith('source probe')
    assert len(guard_calls)==2 and len(commands)==10
    for stem in ('inept','states'):
        assert (output/(stem+'-comparison.json')).is_file()
        assert (output/(stem+'-residual.nmrh5')).is_file()
    assert report['manual_usability_status']=='NOT_EVALUATED'
    import sys
    origins = {name:module.__file__ for name,module in sys.modules.items()
               if (name=='nmrnext' or name.startswith('nmrnext.')) and getattr(module,'__file__',None)}
    assert origins and all(Path(path).resolve().is_relative_to(ROOT/'src/nmrnext') for path in origins.values())

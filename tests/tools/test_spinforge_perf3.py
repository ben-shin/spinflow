"""Controlled-comparison agreement must inspect every field and channel."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]


def driver():
    spec = importlib.util.spec_from_file_location('spinforge_perf3', ROOT/'benchmarks/spinforge_perf3.py')
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def witnesses(tmp_path):
    arrays = {'raw_data': np.zeros((4,2,4)), 'spectrum_data': np.zeros((4,2,4)),
              'event_states': np.zeros((2,2,2), dtype=np.complex128),
              'times_s': np.arange(4,dtype=np.float64)}
    for name in ('before','after'):
        folder = tmp_path/name
        folder.mkdir()
        np.savez(folder/'arrays.npz', **arrays)
        (folder/'metadata.json').write_text(json.dumps({'project':{'name':'fixed'},'provenance':[1,2]}))
        (folder/'callbacks.json').write_text('[["cancel"],["progress",{"done":1}]]')
        (folder/'spectrum.nmrh5').write_bytes(b'independently-checked-writer-fixture')
    return tmp_path/'before',tmp_path/'after',arrays


def test_complete_identical_witnesses_match(tmp_path):
    before,after,_ = witnesses(tmp_path)
    result = driver().compare_witnesses(before,after)
    assert all(row['byte_identical'] for row in result['arrays'].values())
    assert result['complete_metadata_provenance']=='exact' and result['callbacks']=='exact'


@pytest.mark.parametrize('change',['hidden_quad','density','times','metadata','callbacks','inventory','nan'])
def test_single_hidden_channel_history_or_metadata_change_is_not_ignored(tmp_path,change):
    before,after,arrays = witnesses(tmp_path)
    if change == 'hidden_quad':
        arrays['raw_data'][3,1,3] = .01
    elif change == 'density':
        arrays['event_states'][1,0,1] = .01j
    elif change == 'times':
        arrays['times_s'][3] += 1e-15
    elif change == 'metadata':
        (after/'metadata.json').write_text('{"project":{"name":"changed"},"provenance":[1,2]}')
    elif change == 'callbacks':
        (after/'callbacks.json').write_text('[["progress",{"done":1}],["cancel"]]')
    elif change == 'inventory':
        arrays.pop('event_states')
    else:
        arrays['raw_data'][0,0,0] = np.nan
    np.savez(after/'arrays.npz', **arrays)
    with pytest.raises((AssertionError,ValueError)):
        driver().compare_witnesses(before,after)

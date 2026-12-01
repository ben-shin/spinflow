"""Complete generated-row and cheap-selector admission before physics."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from nmrnext.errors import NMRNextError
from nmrnext.spinforge import example_project
from nmrnext.spinforge.project import save_project
from nmrnext.spinforge.states import example_states_project, save_states_project


def test_all_generated_delay_bounds_refused_before_work_or_result_allocation(monkeypatch):
    from nmrnext.spinforge import states
    project = example_states_project(points1=2, points2=2)
    project['indirect'].update(points=64, dwell_s=.5)
    def forbidden(*args, **kwargs):
        pytest.fail('Physics or final result allocation started before complete admission')
    monkeypatch.setattr(states, 'simulate', forbidden)
    monkeypatch.setattr(states.np, 'empty', forbidden)
    with pytest.raises(NMRNextError):
        states.validate_states_project(project)
    with pytest.raises(NMRNextError):
        states.simulate_states(project)


def test_legal_delay_endpoint_and_complete_shared_resource_plan():
    from nmrnext.spinforge import resource_plan, validate_project
    project = example_states_project(points1=41, dwell1_s=.5, points2=2)
    assert validate_project(project)['indirect']['points'] == 41
    plan = resource_plan(project)
    assert plan['indirect_points'] == 41
    assert plan['quadrature_readouts'] == plan['physical_scans_per_quadrature'] == 2
    assert plan['row_simulations'] == 82 and plan['physical_scans'] == 164
    assert plan['estimated_work'] > 0 and plan['estimated_memory_bytes'] > 0


@pytest.mark.parametrize('states_mode,command,options', [
    (False,'simulate',{'threads':0}), (True,'simulate',{'threads':0}),
    (False,'inspect',{'event':-1}), (False,'inspect',{'event':999}),
    (False,'inspect',{'cycle':1}), (False,'inspect',{'cycle':2,'position':0}),
    (False,'inspect',{'cycle':0,'position':2}), (False,'inspect',{'increment':1}),
    (True,'inspect',{'event':-1}), (True,'inspect',{'increment':-1}),
    (True,'inspect',{'increment':4}), (True,'inspect',{'quadrature':'invalid'}),
    (True,'inspect',{'scan':3}), (True,'inspect',{'position':0}),
])
def test_bad_cli_selectors_make_zero_simulation_calls(tmp_path, monkeypatch, states_mode, command, options):
    from nmrnext.spinforge import cli
    path = tmp_path/'project.json'
    if states_mode:
        save_states_project(example_states_project(points1=4, points2=8), path)
    else:
        save_project(example_project(), path)
    args = SimpleNamespace(forge_command=command, project=path, output=tmp_path/'new.nmrh5',
                           forge_memory_bytes=None, spectrum=False, backend='numpy', threads=1,
                           event=None,cycle=None,position=None,increment=None,quadrature=None,scan=None)
    for key,value in options.items():setattr(args,key,value)
    calls=[]
    def forbidden(*args, **kwargs):
        calls.append(True)
        pytest.fail('Known-invalid CLI arguments reached simulation')
    monkeypatch.setattr(cli, 'simulate', forbidden)
    with pytest.raises(NMRNextError):
        cli.run(args)
    assert calls == []

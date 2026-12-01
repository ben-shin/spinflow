"""Fresh-process CLI validation and public facade import-order contracts."""
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def _child(*args):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run([sys.executable, *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=30)


def test_validate_loads_only_the_project_contract():
    program = """\
import json, sys
import nmrnext
assert 'Axis' in dir(nmrnext) and 'Dataset' in dir(nmrnext)
assert 'numpy' not in sys.modules
import nmrnext.cli
import nmrnext.spinforge.cli
assert 'numpy' not in sys.modules
from nmrnext import Axis, Dataset
from nmrnext.spinforge import example_project, validate_project, resource_plan
project = validate_project(example_project('single-spin'))
assert resource_plan(project)['estimated_work'] > 0
assert Axis.__name__ == 'Axis' and Dataset.__name__ == 'Dataset'
blocked = ('nmrnext.spinforge.engine', 'nmrnext.spinforge.states',
           'nmrnext.spinforge.compare', 'nmrnext.analysis', 'h5py', 'scipy')
assert all(name not in sys.modules for name in blocked), blocked
"""
    child = _child("-c", program)
    assert child.returncode == 0, child.stderr


def test_public_exports_survive_submodule_first_and_star_import():
    program = """\
import importlib
import nmrnext.spinforge.optimize
import nmrnext.spinforge.engine
import nmrnext.model
from nmrnext import Axis, Dataset
assert Axis is nmrnext.model.Axis and Dataset is nmrnext.model.Dataset
assert nmrnext.__all__ == ['Axis', 'Dataset', 'NMRNextError']
from nmrnext import *
assert Axis is nmrnext.model.Axis and Dataset is nmrnext.model.Dataset
from nmrnext.spinforge import *
assert callable(optimize) and callable(simulate) and callable(inspect)
assert callable(validate_project) and callable(resource_plan)
assert callable(result_to_dataset) and callable(states_dataset)
assert callable(compare_datasets) and callable(analyze_pathways)
assert SimulationResult.__name__ == 'SimulationResult'
assert StatesResult.__name__ == 'StatesResult'
assert EXAMPLE_NAMES[-1] == 'hsqc-states'
"""
    child = _child("-c", program)
    assert child.returncode == 0, child.stderr


def test_fresh_cli_help_and_both_project_validations():
    help_result = _child("-m", "nmrnext", "forge", "--help")
    assert help_result.returncode == 0 and "validate" in help_result.stdout
    for name, expected_indirect in (("inept-hn", False), ("hsqc-states", True)):
        path = ROOT / "examples" / "spinforge" / f"{name}.json"
        child = _child("-m", "nmrnext", "forge", "validate", str(path))
        assert child.returncode == 0, child.stderr
        report = json.loads(child.stdout)
        assert report["valid"] is True
        assert ("indirect" in report["project"]) is expected_indirect
        assert report["resource_plan"]["estimated_work"] > 0

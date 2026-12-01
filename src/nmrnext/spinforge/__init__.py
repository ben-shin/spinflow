"""Bounded spin-1/2 teaching simulations; optional Qt UI is imported separately."""
from .adapter import result_to_dataset, spectrum_dataset
from . import engine, library, project as projects
from .engine import SimulationResult, inspect
from .project import read_project_json
from .explore import sweep, simulate_mixture, SweepResult, MixtureResult
from .compare import ComparisonResult, plan_comparison, compare_datasets, compare_files
from .receiver import add_receiver_noise
from .pathways import analyze_pathways
from .optimize import optimize
from .states import (StatesResult, simulate_states, validate_states_project,
                     states_dataset, states_spectrum, example_states_project,
                     inspect_states, states_resource_plan)

EXAMPLE_NAMES = (*library.EXAMPLE_NAMES, 'hsqc-states')


def example_project(name='inept-hn'):
    return example_states_project() if name == 'hsqc-states' else library.example_project(name)


def validate_project(project, **limits):
    if type(project) is dict and 'indirect' in project:
        return validate_states_project(project, **limits)
    return projects.validate_project(project, **limits)


def resource_plan(project, **limits):
    if type(project) is dict and 'indirect' in project:
        return states_resource_plan(project, **limits)
    return projects.resource_plan(project, **limits)


def simulate(project, **options):
    """Dispatch the explicit indirect descriptor; never discard it for 1D."""
    if type(project) is dict and 'indirect' in project:
        return simulate_states(project, **options)
    return engine.simulate(project, **options)


def load_project(path, **limits):
    return validate_project(read_project_json(path), **limits)


def save_project(project, path):
    if type(project) is dict and 'indirect' in project:
        from .states import save_states_project
        return save_states_project(project, path)
    return projects.save_project(project, path)

__all__ = ['SimulationResult', 'simulate', 'inspect', 'validate_project',
           'resource_plan', 'load_project', 'save_project', 'EXAMPLE_NAMES',
           'example_project', 'result_to_dataset', 'spectrum_dataset',
           'StatesResult', 'simulate_states', 'validate_states_project',
           'states_dataset', 'states_spectrum', 'example_states_project',
           'inspect_states', 'states_resource_plan', 'sweep', 'simulate_mixture', 'SweepResult', 'MixtureResult',
           'ComparisonResult', 'plan_comparison', 'compare_datasets', 'compare_files',
           'add_receiver_noise', 'analyze_pathways', 'optimize']

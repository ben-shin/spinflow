"""Bounded spin-1/2 teaching simulations; heavy actions load on demand."""
from importlib import import_module

from . import library, project as projects
from .optimize import optimize
from .project import read_project_json

EXAMPLE_NAMES = (*library.EXAMPLE_NAMES, 'hsqc-states')


def example_project(name='inept-hn'):
    if name == 'hsqc-states':
        from .states import example_states_project
        return example_states_project()
    return library.example_project(name)


def validate_project(project, **limits):
    if type(project) is dict and 'indirect' in project:
        from .states import validate_states_project
        return validate_states_project(project, **limits)
    return projects.validate_project(project, **limits)


def resource_plan(project, **limits):
    if type(project) is dict and 'indirect' in project:
        from .states import states_resource_plan
        return states_resource_plan(project, **limits)
    return projects.resource_plan(project, **limits)


def simulate(project, **options):
    """Dispatch the explicit indirect descriptor; never discard it for 1D."""
    if type(project) is dict and 'indirect' in project:
        from .states import simulate_states
        return simulate_states(project, **options)
    from .engine import simulate as simulate_1d
    return simulate_1d(project, **options)


def load_project(path, **limits):
    return validate_project(read_project_json(path), **limits)


def save_project(project, path):
    if type(project) is dict and 'indirect' in project:
        from .states import save_states_project
        return save_states_project(project, path)
    return projects.save_project(project, path)


_LAZY_EXPORTS = {
    'SimulationResult': ('engine', 'SimulationResult'),
    'inspect': ('engine', 'inspect'),
    'result_to_dataset': ('adapter', 'result_to_dataset'),
    'spectrum_dataset': ('adapter', 'spectrum_dataset'),
    'SweepResult': ('explore', 'SweepResult'),
    'MixtureResult': ('explore', 'MixtureResult'),
    'sweep': ('explore', 'sweep'),
    'simulate_mixture': ('explore', 'simulate_mixture'),
    'ComparisonResult': ('compare', 'ComparisonResult'),
    'plan_comparison': ('compare', 'plan_comparison'),
    'compare_datasets': ('compare', 'compare_datasets'),
    'compare_files': ('compare', 'compare_files'),
    'add_receiver_noise': ('receiver', 'add_receiver_noise'),
    'analyze_pathways': ('pathways', 'analyze_pathways'),
    'StatesResult': ('states', 'StatesResult'),
    'simulate_states': ('states', 'simulate_states'),
    'validate_states_project': ('states', 'validate_states_project'),
    'states_dataset': ('states', 'states_dataset'),
    'states_spectrum': ('states', 'states_spectrum'),
    'example_states_project': ('states', 'example_states_project'),
    'inspect_states': ('states', 'inspect_states'),
    'states_resource_plan': ('states', 'states_resource_plan'),
}


def __getattr__(name):
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f'.{target[0]}', __name__), target[1])
    globals()[name] = value
    return value

__all__ = ['SimulationResult', 'simulate', 'inspect', 'validate_project',
           'resource_plan', 'load_project', 'save_project', 'EXAMPLE_NAMES',
           'example_project', 'result_to_dataset', 'spectrum_dataset',
           'StatesResult', 'simulate_states', 'validate_states_project',
           'states_dataset', 'states_spectrum', 'example_states_project',
           'inspect_states', 'states_resource_plan', 'sweep', 'simulate_mixture', 'SweepResult', 'MixtureResult',
           'ComparisonResult', 'plan_comparison', 'compare_datasets', 'compare_files',
           'add_receiver_noise', 'analyze_pathways', 'optimize']

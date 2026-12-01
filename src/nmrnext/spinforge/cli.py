"""Headless actions for the shared SpinForge project and native bridge."""
from pathlib import Path

from ..errors import NMRNextError
from ..io import write_dataset
from ..model import positive_int
from .adapter import result_to_dataset, spectrum_dataset
from . import example_project, load_project, save_project, simulate, resource_plan
from .engine import inspect
from .project import MAX_MEMORY_BYTES, read_project_json


def _index(value, length, label):
    if type(value) is not int or not 0 <= value < length:
        raise NMRNextError('INVALID_SPINFORGE_INSPECTION', f'Select an existing {label}')


def _preflight_options(args, project):
    if args.forge_command == 'simulate':
        positive_int(args.threads, 'threads')
    if args.forge_command != 'inspect':
        return
    event = len(project['events']) if args.event is None else args.event
    _index(event, len(project['events'])+1, 'event')
    if 'indirect' in project:
        if args.cycle is not None or args.position is not None:
            raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'States inspection uses increment, quadrature and scan')
        _index(0 if args.increment is None else args.increment, project['indirect']['points'], 'indirect increment')
        _index(0 if args.scan is None else args.scan, 2, 'physical scan')
        if args.quadrature is not None and args.quadrature not in ('C','S'):
            raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'Select C or S quadrature')
    else:
        if any(v is not None for v in (args.increment,args.quadrature,args.scan)):
            raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'Indirect selectors require a States project')
        if args.cycle is not None or args.position is not None:
            _index(args.cycle, len(project['phase_cycle']), 'cycle')
            _index(args.position, len(project['ensemble']['positions_m']), 'spatial position')


def run(args):
    if args.forge_command == 'example':
        project = save_project(example_project(args.name), args.output)
        return {'path': str(Path(args.output).absolute()), 'project': project}
    if args.forge_command in ('simulate', 'sweep'):
        target = Path(args.output)
        if target.exists() or target.is_symlink():
            raise NMRNextError('OUTPUT_EXISTS', f'Output already exists: {target}')
    memory = getattr(args, 'forge_memory_bytes', None) or MAX_MEMORY_BYTES
    project = load_project(args.project, max_memory_bytes=memory)
    is_states = 'indirect' in project
    _preflight_options(args, project)
    plan = resource_plan(project, max_memory_bytes=memory)
    if args.forge_command == 'validate':
        return {'valid': True, 'project': project, 'resource_plan': plan}
    if args.forge_command == 'sweep':
        from .explore import sweep
        from ..cli import _json_bytes, _save_new_files
        paths, values = read_project_json(args.paths), read_project_json(args.values)
        report = sweep(project, paths, values, max_memory_bytes=memory).to_dict()
        _save_new_files([(Path(args.output), lambda target: target.write_bytes(_json_bytes(report)))])
        return {'output': str(Path(args.output).absolute()), 'rows': len(report['rows'])}
    result = simulate(project, max_memory_bytes=memory)
    if args.forge_command == 'inspect':
        if is_states:
            from .states import inspect_states
            if args.cycle is not None or args.position is not None:
                raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'States inspection uses increment, quadrature and scan')
            event = len(project['events']) if args.event is None else args.event
            return inspect_states(result, args.increment or 0, args.quadrature or 'C',
                                  args.scan or 0, event)
        if any(v is not None for v in (args.increment, args.quadrature, args.scan)):
            raise NMRNextError('INVALID_SPINFORGE_INSPECTION', 'Indirect selectors require a States project')
        event = len(result.event_ids)-1 if args.event is None else args.event
        return inspect(result, event, cycle=args.cycle, position=args.position)
    if args.forge_command == 'simulate':
        positive_int(args.threads, 'threads')
        dataset = (spectrum_dataset(result, backend=args.backend, threads=args.threads, memory_bytes=memory)
                   if args.spectrum else result_to_dataset(result))
        report = write_dataset(dataset, args.output, format='native')
        return {'output': report, 'domain': dataset.axes[0].domain,
                'project_sha256': (result.provenance['source_project_sha256'] if is_states
                                  else dataset.metadata['spinforge']['project_sha256']),
                'resource_plan': plan, 'synthetic': True}
    raise NMRNextError('INVALID_SPINFORGE_COMMAND', 'Unknown SpinForge action')

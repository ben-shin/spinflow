"""Headless actions for the shared SpinForge project and native bridge."""
from pathlib import Path
import math

from ..errors import NMRNextError
from . import example_project, load_project, save_project, simulate, resource_plan
from .project import MAX_MEMORY_BYTES, read_project_json


def _index(value, length, label):
    if type(value) is not int or not 0 <= value < length:
        raise NMRNextError('INVALID_SPINFORGE_INSPECTION', f'Select an existing {label}')


def _preflight_options(args, project):
    if args.forge_command == 'simulate':
        from ..model import positive_int
        positive_int(args.threads, 'threads')
        sigma, seed = args.noise_std, args.noise_seed
        if (sigma is None) != (seed is None) or (sigma is not None and
                (not math.isfinite(sigma) or not 0 <= sigma <= 1e6 or not 0 <= seed < 2**64)):
            raise NMRNextError('INVALID_SPINFORGE_NOISE',
                               'Supply both --noise-std (finite 0..1e6) and --noise-seed (uint64)')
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
    if args.forge_command == 'compare':
        from .compare import compare_files
        from ..io import write_dataset
        from ..cli import _json_bytes, _save_new_files
        targets = [Path(args.output)] + ([Path(args.residual)] if args.residual else [])
        for target in targets:
            if target.exists() or target.is_symlink():
                raise NMRNextError('OUTPUT_EXISTS', f'Output already exists: {target}')
        if len({p.resolve() for p in targets}) != len(targets):
            raise NMRNextError('INVALID_OUTPUT', 'Comparison report and residual paths must differ')
        mapping = {}
        for pair in args.axis_map:
            parts = pair.split('=')
            if len(parts) != 2 or not all(parts) or parts[0] in mapping:
                raise NMRNextError('INVALID_AXIS_MAP', 'Use each SIMULATED=REFERENCE axis mapping once')
            mapping[parts[0]] = parts[1]
        result = compare_files(args.simulated,args.reference,simulated_format=args.simulated_format,
                               reference_format=args.reference_format,axis_map=mapping or None,
                               units=args.units,reverse_axes=args.reverse_axis,channels=args.channels,
                               allow_relative_hz=args.allow_relative_hz,coordinate_policy=args.coordinate_policy,
                               memory_bytes=args.forge_memory_bytes or 256 << 20)
        report = result.report
        outputs = [(Path(args.output),lambda stage:stage.write_bytes(_json_bytes(report)))]
        if args.residual:
            outputs.append((Path(args.residual),lambda stage:write_dataset(result.residual,stage,format='native')))
        _save_new_files(outputs)
        return {'output':str(Path(args.output).absolute()),
                'residual':str(Path(args.residual).absolute()) if args.residual else None,
                'comparison':report}
    if args.forge_command == 'example':
        project = save_project(example_project(args.name), args.output)
        return {'path': str(Path(args.output).absolute()), 'project': project}
    if args.forge_command in ('simulate', 'sweep', 'pathway', 'optimize'):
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
    if args.forge_command in ('pathway', 'optimize'):
        from ..cli import _json_bytes, _save_new_files
        if args.forge_command == 'pathway':
            from .pathways import analyze_pathways
            report = analyze_pathways(project, read_project_json(args.checkpoints),
                                      max_memory_bytes=memory).to_dict()
        else:
            from .optimize import optimize
            report = optimize(project, read_project_json(args.paths), read_project_json(args.values),
                              metric=args.metric, sense=args.sense, max_memory_bytes=memory).to_dict()
        _save_new_files([(Path(args.output), lambda target: target.write_bytes(_json_bytes(report)))])
        return {'output': str(Path(args.output).absolute()), 'analysis': args.forge_command}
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
        from .engine import inspect
        event = len(result.event_ids)-1 if args.event is None else args.event
        return inspect(result, event, cycle=args.cycle, position=args.position)
    if args.forge_command == 'simulate':
        from .adapter import result_to_dataset, spectrum_dataset
        from ..io import write_dataset
        from ..model import positive_int
        positive_int(args.threads, 'threads')
        if args.noise_std is None:
            dataset = (spectrum_dataset(result, backend=args.backend, threads=args.threads, memory_bytes=memory)
                       if args.spectrum else result_to_dataset(result))
        else:
            from .receiver import add_receiver_noise
            from ..operations import run_operations
            dataset = add_receiver_noise(result_to_dataset(result), sigma=args.noise_std,
                                         seed=args.noise_seed, memory_bytes=memory)
            if args.spectrum:
                dataset = run_operations(dataset, [{'op': 'fft', 'axis': axis.id}
                                                   for axis in reversed(dataset.axes)],
                                         backend=args.backend, threads=args.threads, memory_bytes=memory)
        report = write_dataset(dataset, args.output, format='native')
        return {'output': report, 'domain': dataset.axes[0].domain,
                'project_sha256': (result.provenance['source_project_sha256'] if is_states
                                  else dataset.metadata['spinforge']['project_sha256']),
                'resource_plan': plan, 'synthetic': True}
    raise NMRNextError('INVALID_SPINFORGE_COMMAND', 'Unknown SpinForge action')

"""Ideal two-spin States HSQC using the ordinary SpinForge event IR.

This module expands a bounded indirect acquisition into physical 1D scan
trajectories. No intermediate density matrix or FID is set analytically.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np

from ..errors import NMRNextError
from ..model import Axis, Dataset
from ..operations import run_operations
from .engine import (inspect, simulate, _CoherentContext, _simulate_coherent,
                     _evolve_coherent_sequence, _acquire_coherent_batch, _cancel as _core_cancel)
from .project import (MAX_MEMORY_BYTES, MAX_PROJECT_BYTES, MAX_WORK,
                      _json_structure, read_project_json, resource_plan,
                      validate_project)


_INDIRECT_KEYS = {"encoding", "spin", "points", "dwell_s", "half_delay_event_ids",
                  "readback_event_id", "selection_event_ids"}


def _invalid(message, code="INVALID_SPINFORGE_STATES"):
    raise NMRNextError(code, message)


def _same(actual, expected):
    return type(actual) in (int, float) and math.isfinite(actual) and math.isclose(
        actual, expected, rel_tol=0, abs_tol=1e-12)


def _pulse(event, rotations):
    if event["kind"] != "pulse" or len(event["rotations"]) != len(rotations):
        return False
    return all(a["spin"] == spin and _same(a["angle_deg"], angle)
               and _same(a["phase_deg"], phase)
               for a, (spin, angle, phase) in zip(event["rotations"], rotations))


def _delay(event, seconds):
    return event["kind"] == "delay" and _same(event["duration_s"], seconds)


def _ideal_profile(base, indirect):
    """Classify, never repair, the frozen ideal HSQC pulse train."""
    if (base["initial"] != [{"coefficient": 1.0, "operators": {"H": "z"}}] or
            not _same(base["acquisition"]["receiver_phase_deg"], -90)):
        return False
    e = base["events"]
    if len(e) != 15:
        return False
    j = base["couplings"][0]["j_hz"]
    tau = 1 / (4 * abs(j))
    return (all((
        _pulse(e[0], [("H", 90, 0)]), _delay(e[1], tau),
        _pulse(e[2], [("H", 180, 90), ("N", 180, 0)]), _delay(e[3], tau),
        _pulse(e[4], [("H", 90, 90), ("N", 90, 0)]), _delay(e[5], 0),
        _pulse(e[6], [("H", 180, 0)]), _delay(e[7], 0),
        _pulse(e[8], [("N", 90, 0)]), _pulse(e[9], [("N", 180, 0)]),
        _pulse(e[10], [("N", 180, 0)]), _pulse(e[11], [("H", 90, 90)]),
        _delay(e[12], tau), _pulse(e[13], [("H", 180, 90), ("N", 180, 0)]),
        _delay(e[14], tau),
    )) and indirect["half_delay_event_ids"] == [e[5]["id"], e[7]["id"]]
            and indirect["readback_event_id"] == e[8]["id"]
            and indirect["selection_event_ids"] == [e[9]["id"], e[10]["id"]])


def _validate_and_plan(project, *, max_memory_bytes=MAX_MEMORY_BYTES,
                       max_work=MAX_WORK):
    """Validate a bounded H/N States experiment and detach JSON.

    The schema is the ordinary project plus an `indirect` descriptor. Core
    schema-1 projects without that descriptor keep their existing behavior.
    """
    if type(project) is dict and 'dynamics' in project:
        _invalid('States dynamics are not qualified; use the separate 1D dynamics model')
    for value, ceiling in ((max_memory_bytes, MAX_MEMORY_BYTES), (max_work, MAX_WORK)):
        if type(value) is not int or not 0 < value <= ceiling:
            _invalid("Resource ceilings must be positive bounded integers")
    try:
        _json_structure(project)
        raw = json.dumps(project, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise NMRNextError("INVALID_SPINFORGE_STATES", "States project must be finite JSON") from exc
    if len(raw.encode("utf-8")) > MAX_PROJECT_BYTES or type(project) is not dict:
        _invalid("States project exceeds the finite JSON project limit")
    indirect = project.get("indirect")
    if type(indirect) is not dict or set(indirect) != _INDIRECT_KEYS:
        _invalid("States indirect descriptor has missing or unknown fields")
    if indirect["encoding"] != "states" or indirect["spin"] != "N":
        _invalid("Only the declared 15N States profile is qualified")
    n1, dwell = indirect["points"], indirect["dwell_s"]
    if type(n1) is not int or not 2 <= n1 <= 256:
        _invalid("Indirect points require 2..256 increments")
    if type(dwell) not in (int, float) or not math.isfinite(dwell) or not 0 < dwell <= 1:
        _invalid("Indirect dwell must be finite seconds in (0, 1]")
    ids = [indirect["half_delay_event_ids"], indirect["selection_event_ids"]]
    if any(type(v) is not list or len(v) != 2 or any(type(x) is not str for x in v) for v in ids):
        _invalid("Half-delay and selection IDs must each name two events")
    if type(indirect["readback_event_id"]) is not str:
        _invalid("Readback event ID must be a string")
    named = [*ids[0], indirect["readback_event_id"], *ids[1]]
    if len(set(named)) != 5:
        _invalid("Indirect event IDs must be distinct")
    base = validate_project({k: v for k, v in project.items() if k != "indirect"},
                            max_memory_bytes=max_memory_bytes, max_work=max_work)
    if (len(base["spins"]) != 2 or
            [(s["id"], s["isotope"]) for s in base["spins"]] != [("H", "1H"), ("N", "15N")]
            or len(base["couplings"]) != 1 or
            base["couplings"][0]["spins"] != ["H", "N"] or
            base["couplings"][0]["model"] != "weak"):
        _invalid("Ideal HSQC requires one weakly coupled 1H/15N spin pair in H,N order")
    j = base["couplings"][0]["j_hz"]
    if not 1 <= abs(j) <= 1000:
        _invalid("This ideal HSQC profile requires 1 <= |J| <= 1000 Hz")
    acq = base["acquisition"]
    if acq["spin"] != "H" or acq["decouple"] != ["N"]:
        _invalid("This States profile requires H acquisition with ideal N decoupling")
    if (base["ensemble"] != {"positions_m": [0.0], "weights": [1.0]} or
            base["phase_cycle"] != [{"weight": 1.0, "receiver_phase_deg": 0.0,
                                     "phase_offsets_deg": {}}]):
        _invalid("This profile generates its two physical selection scans; custom cycles/ensembles are unsupported")
    events = {event["id"]: event for event in base["events"]}
    if not all(event_id in events for event_id in named):
        _invalid("Indirect descriptor names missing ordinary events")
    positions = {event["id"]: index for index, event in enumerate(base["events"])}
    if not all(positions[a] < positions[b] for a, b in zip(named, named[1:])):
        _invalid("Half-delay, readback, and selection events must be ordered")
    if any(not _delay(events[event_id], 0) for event_id in ids[0]):
        _invalid("Variable t1 half-delay events must start at zero; no base duration is overwritten")
    if (not _pulse(events[indirect["readback_event_id"]], [("N", 90, 0)]) or
            any(not _pulse(events[event_id], [("N", 180, 0)]) for event_id in ids[1])):
        _invalid("States readback and two selection pulses must use declared N phases")
    base_duration = sum((event.get("duration_s", 0) if event["kind"] != "shaped"
                         else sum(s["duration_s"] for s in event["segments"]))
                        for event in base["events"])
    if (n1 - 1) * dwell + base_duration > 60:
        _invalid("Indirect evolution exceeds sequence duration limit", "SPINFORGE_RESOURCE_LIMIT")
    normalized = dict(base)
    normalized["indirect"] = json.loads(json.dumps(indirect))
    # Only the two nonnegative half-delays vary with increment, monotonically.
    # Endpoints therefore bound every scalar delay and total duration. C/S are
    # the only phase variants; each row includes both physical A/B scans.
    plans = [resource_plan(_row_project(normalized, increment, quadrature),
                           max_memory_bytes=max_memory_bytes, max_work=max_work)
             for increment in (0, n1 - 1) for quadrature in ("C", "S")]
    total_work = 2 * n1 * max(plan["estimated_work"] for plan in plans)
    raw_bytes = 4 * n1 * acq["points"] * 8
    estimated_memory = 3 * raw_bytes + 2 * max(plan["estimated_memory_bytes"] for plan in plans)
    if total_work > max_work or estimated_memory > max_memory_bytes:
        _invalid("Complete 2D simulation exceeds declared work/memory policy",
                 "SPINFORGE_RESOURCE_LIMIT")
    return normalized, {"estimated_work": total_work,
                        "estimated_memory_bytes": estimated_memory,
                        "max_work": max_work, "max_memory_bytes": max_memory_bytes,
                        "indirect_points": n1, "quadrature_readouts": 2,
                        "physical_scans_per_quadrature": 2,
                        "row_simulations": 2 * n1, "physical_scans": 4 * n1,
                        "component_shape": [4, n1, acq["points"]],
                        "scope": "Complete States dense work/history plus final quadratures; not process RSS"}


def validate_states_project(project, *, max_memory_bytes=MAX_MEMORY_BYTES,
                            max_work=MAX_WORK):
    """Admit every generated States row before propagation or result allocation."""
    return _validate_and_plan(project, max_memory_bytes=max_memory_bytes, max_work=max_work)[0]


def states_resource_plan(project, *, max_memory_bytes=MAX_MEMORY_BYTES,
                         max_work=MAX_WORK):
    """Return the same complete admission calculation used by validation."""
    return _validate_and_plan(project, max_memory_bytes=max_memory_bytes, max_work=max_work)[1]


def _row_project(project, increment, quadrature):
    """Use only ordinary event delays and ordinary phase-cycle offsets."""
    p = {k: v for k, v in project.items() if k != "indirect"}
    p = json.loads(json.dumps(p))
    indirect = project["indirect"]
    half = increment * indirect["dwell_s"] / 2
    for event in p["events"]:
        if event["id"] in indirect["half_delay_event_ids"]:
            event["duration_s"] = half
    readback = indirect["readback_event_id"]
    selection_b = indirect["selection_event_ids"][1]
    readback_offsets = {readback: {"N": 90.0}} if quadrature == "S" else {}
    second = dict(readback_offsets)
    second[selection_b] = {"N": 90.0}
    p["phase_cycle"] = [
        {"weight": 0.5, "receiver_phase_deg": 0.0,
         "phase_offsets_deg": readback_offsets},
        {"weight": 0.5, "receiver_phase_deg": 0.0,
         "phase_offsets_deg": second},
    ]
    return p


def _checked_callback(callback, *args):
    if callback is None:
        return None
    try:
        return callback(*args)
    except Exception as exc:
        raise NMRNextError("SPINFORGE_CALLBACK_FAILED", "States callback failed") from exc


def _cancel(cancel):
    value = _checked_callback(cancel)
    if value is not None and type(value) is not bool:
        _invalid("Cancellation callback must return a boolean", "SPINFORGE_CALLBACK_FAILED")
    if value:
        _invalid("Simulation was cancelled; no complete 2D result", "SIMULATION_CANCELLED")


@dataclass(frozen=True, slots=True)
class StatesResult:
    _project_json: str
    _provenance_json: str
    _data: bytes
    _shape: tuple

    @property
    def project(self):
        return json.loads(self._project_json)

    @property
    def provenance(self):
        return json.loads(self._provenance_json)

    @property
    def data(self):
        return np.frombuffer(self._data, dtype=np.float64).reshape(self._shape)


def _fill_batched_rows(project, context, data):
    """No-callback path: four admitted C/S rows, eight physical scans at a time.

    Ordinary pulse/delay evolution is shared with the public 1D engine. Only
    unexposed temporary row results/JSON are omitted; inspect_states still
    reconstructs each physical trajectory using the normal retained history.
    """
    total = 2*project['indirect']['points']
    checkpoints = np.empty((len(project['events'])+1, context.dimension, context.dimension), dtype=np.complex128)
    for first in range(0, total, 4):
        rows, densities, receivers = [], [], []
        for number in range(first, min(first+4, total)):
            increment, slot = divmod(number, 2)
            row = _row_project(project, increment, ('C', 'S')[slot])
            rows.append(row)
            for cycle in row['phase_cycle']:
                density, _ = _evolve_coherent_sequence(row, context, cycle, 0., checkpoints)
                densities.append(density)
                phase = np.exp(-1j*math.radians(row['acquisition']['receiver_phase_deg']+cycle['receiver_phase_deg']))
                receivers.append(row['ensemble']['weights'][0]*phase)
        fids = _acquire_coherent_batch(context, np.stack(densities), receivers)
        for local, row in enumerate(rows):
            weights = np.asarray([cycle['weight'] for cycle in row['phase_cycle']])
            fid = weights @ fids[2*local:2*local+2]
            increment, slot = divmod(first+local, 2)
            data[slot, increment] = fid.real
            data[slot+2, increment] = fid.imag


def simulate_states(project, *, progress=None, cancel=None,
                    max_memory_bytes=MAX_MEMORY_BYTES, max_work=MAX_WORK):
    """Run every C/S and A/B physical trajectory through the validated 1D engine."""
    p = validate_states_project(project, max_memory_bytes=max_memory_bytes,
                                max_work=max_work)
    _cancel(cancel)
    indirect = p["indirect"]
    n1, n2 = indirect["points"], p["acquisition"]["points"]
    data = np.empty((4, n1, n2), dtype=np.float64)
    total = 2 * n1
    # Endpoint admission proves all generated durations/phases valid. The
    # detached rows share every state-independent spin/acquisition setting.
    first_row = _row_project(p, 0, "C")
    row_plan = resource_plan(first_row, max_memory_bytes=max_memory_bytes, max_work=max_work)
    context = _CoherentContext(first_row)
    if progress is None and cancel is None:
        _fill_batched_rows(p, context, data)
    else:
        for i in range(n1):
            for quadrature, slot in (("C", 0), ("S", 1)):
                _cancel(cancel)
                row = _row_project(p, i, quadrature)
                # Core owns all pulse, delay, selection and receiver physics.
                # Match the core public entry cancellation boundary, without
                # revalidating the same finite schema twice for every admitted row.
                _core_cancel(cancel)
                result = _simulate_coherent(row, row_plan, cancel=cancel, context=context)
                fid = result.fid
                data[slot, i] = fid.real
                data[slot + 2, i] = fid.imag
                _checked_callback(progress, {"stage": "indirect", "completed": 2 * i + slot + 1,
                                             "total": total, "increment": i,
                                             "quadrature": quadrature})
    _cancel(cancel)
    if not np.isfinite(data).all():
        _invalid("2D simulation produced nonfinite samples", "SPINFORGE_NUMERICAL_FAILURE")
    project_json = json.dumps(p, sort_keys=True, separators=(",", ":"))
    ideal = _ideal_profile(p, indirect)
    provenance = {
        "implementation": "spinforge.states/1", "source_project_sha256":
        hashlib.sha256(project_json.encode()).hexdigest(),
        "scope": ("frozen ideal two-spin weak-coupling 1H-15N States HSQC"
                  if ideal else "user-defined H/N States teaching calculation"),
        "ideal_hsqc_profile": ideal,
        "limits": "closed spin-1/2 model; no relaxation/exchange or experimental sensitivity claim",
        "row_engine": "spinforge.dense/1", "physical_scans_per_quadrature": 2,
        "selection": "N180x then N180x (A); N180x then N180y (B); equal weights, fixed receiver",
        "readback": "N90x (C); N90y (S)", "sample_times_s": "t1=i*dwell1, t2=k*dwell2; zero origins",
        "axes_order": ["N", "H"], "complex_axes_bit_order": ["N", "H"],
        "component_order": ["RR=ReC", "IR=ReS", "RI=ImC", "II=ImS"],
        "memory_policy": "Only final four-channel array retained; selected trajectory inspection reruns one row",
    }
    return StatesResult(project_json, json.dumps(provenance, sort_keys=True),
                        data.tobytes(), data.shape)


def states_dataset(result):
    if type(result) is not StatesResult:
        _invalid("Expected a complete StatesResult")
    try:
        p = validate_states_project(result.project)
        provenance = result.provenance
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise NMRNextError("INVALID_SPINFORGE_STATES", "Malformed States result records") from exc
    indirect, acq = p["indirect"], p["acquisition"]
    shape = (4, indirect["points"], acq["points"])
    digest = hashlib.sha256(json.dumps(p, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    if (result._shape != shape or type(result._data) is not bytes or
            len(result._data) != 8 * math.prod(shape) or
            not isinstance(provenance, dict) or
            provenance.get("implementation") != "spinforge.states/1" or
            provenance.get("source_project_sha256") != digest or
            provenance.get("ideal_hsqc_profile") != _ideal_profile(p, indirect)):
        _invalid("States result shape or provenance contradicts its project")
    references = p.get("references", {})
    n_reference = references.get("15N")
    h_reference = references.get("1H")
    axes = (
        Axis("N", indirect["points"], role="spectral", domain="time", label="15N indirect",
             nucleus="15N", unit="s", start=0.0, step=indirect["dwell_s"],
             encoding="states", time_origin_seconds=0.0,
             dwell_seconds=indirect["dwell_s"],
             observation_mhz=n_reference["observation_mhz"] if n_reference else None,
             reference_ppm=n_reference["carrier_ppm"] if n_reference else None),
        Axis("H", acq["points"], role="spectral", domain="time", label="1H direct",
             nucleus="1H", unit="s", start=0.0, step=acq["dwell_s"],
             encoding="complex", time_origin_seconds=0.0,
             dwell_seconds=acq["dwell_s"],
             observation_mhz=h_reference["observation_mhz"] if h_reference else None,
             reference_ppm=h_reference["carrier_ppm"] if h_reference else None),
    )
    metadata = {"synthetic": True,
                "spinforge_states_project": p, "spinforge_states": provenance,
                "frequency_reference": ("explicit isotope carriers and observation MHz"
                                        if references else "signed offsets Hz; ppm uncalibrated")}
    history = [{"source": "spinforge_states", "source_project_sha256":
                result.provenance["source_project_sha256"], "encoding": "states",
                "component_order": ["RR", "IR", "RI", "II"]}]
    return Dataset(result.data, axes, complex_axes=("N", "H"), metadata=metadata,
                   provenance=history)


def states_spectrum(result, *, backend="numpy", threads=1, memory_bytes=None):
    """Use the existing processing engine on both independent quadrature axes."""
    source = states_dataset(result)
    return run_operations(source, [{"op": "fft", "axis": "H"},
                                   {"op": "fft", "axis": "N"}],
                          backend=backend, threads=threads, memory_bytes=memory_bytes)


def inspect_states(result, increment, quadrature, scan, event_index, *, cancel=None):
    """Rerun a selected physical row for inspection without saved trajectories."""
    dataset = states_dataset(result)
    if (type(increment) is not int or
            not 0 <= increment < dataset.axes[0].size or quadrature not in ("C", "S") or
            type(scan) is not int or scan not in (0, 1)):
        _invalid("Select a real increment, C/S quadrature and A/B scan")
    row = _row_project(result.project, increment, quadrature)
    row_result = simulate(row, cancel=cancel)
    return inspect(row_result, event_index, cycle=scan, position=0)


def load_states_project(path):
    """Load strict JSON data, rejecting duplicates before schema validation."""
    return validate_states_project(read_project_json(path))


def save_states_project(project, path):
    """Create a new project file without replacing an existing acquisition."""
    p = validate_states_project(project)
    raw = (json.dumps(p, indent=2, allow_nan=False) + "\n").encode()
    if len(raw) > MAX_PROJECT_BYTES:
        _invalid("Serialized States project exceeds 1 MiB")
    try:
        with Path(path).open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise NMRNextError("OUTPUT_EXISTS", "States project destination exists") from exc
    except OSError as exc:
        raise NMRNextError("SPINFORGE_WRITE_FAILED", "Cannot write States project") from exc
    return p


def example_states_project(*, h_offset_hz=125.0, n_offset_hz=-125.0,
                           j_hz=90.0, points1=64, dwell1_s=0.002,
                           points2=256, dwell2_s=0.0005):
    """Construct the explicit ideal fixture sequence as ordinary project events."""
    if type(j_hz) not in (int, float) or not math.isfinite(j_hz) or j_hz == 0:
        _invalid("J must be a finite nonzero Hz value")
    tau = 1 / (4 * abs(j_hz))
    def pulse(event_id, *rotations):
        return {"id": event_id, "kind": "pulse", "rotations": [
            {"spin": spin, "angle_deg": angle, "phase_deg": phase}
            for spin, angle, phase in rotations]}
    def delay(event_id, seconds):
        return {"id": event_id, "kind": "delay", "duration_s": seconds}
    project = {
        "schema_version": "1", "kind": "spinforge_project", "name": "ideal-hn-states-hsqc",
        "description": "Ideal two-spin weak-coupling H→N→H States sequence, no relaxation or gradients",
        "spins": [{"id": "H", "isotope": "1H", "offset_hz": h_offset_hz},
                  {"id": "N", "isotope": "15N", "offset_hz": n_offset_hz}],
        "couplings": [{"spins": ["H", "N"], "j_hz": j_hz, "model": "weak"}],
        "initial": [{"coefficient": 1.0, "operators": {"H": "z"}}],
        "events": [
            pulse("excite-h", ("H", 90, 0)), delay("transfer-a", tau),
            pulse("refocus-a", ("H", 180, 90), ("N", 180, 0)),
            delay("transfer-b", tau),
            pulse("to-n", ("H", 90, 90), ("N", 90, 0)),
            delay("evolve-a", 0), pulse("evolve-refocus-h", ("H", 180, 0)),
            delay("evolve-b", 0), pulse("readback-n", ("N", 90, 0)),
            pulse("select-first-n", ("N", 180, 0)),
            pulse("select-second-n", ("N", 180, 0)),
            pulse("read-h", ("H", 90, 90)), delay("reverse-a", tau),
            pulse("reverse-refocus", ("H", 180, 90), ("N", 180, 0)),
            delay("reverse-b", tau),
        ],
        "acquisition": {"spin": "H", "points": points2, "dwell_s": dwell2_s,
                        "receiver_phase_deg": -90, "decouple": ["N"]},
        "indirect": {"encoding": "states", "spin": "N", "points": points1,
                     "dwell_s": dwell1_s,
                     "half_delay_event_ids": ["evolve-a", "evolve-b"],
                     "readback_event_id": "readback-n",
                     "selection_event_ids": ["select-first-n", "select-second-n"]},
    }
    return validate_states_project(project)

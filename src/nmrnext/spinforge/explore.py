"""Bounded serial experiments; no optimizer, expression evaluation or Qt."""
import copy
from dataclasses import dataclass
import json
import math

import numpy as np

from ..errors import NMRNextError
from .engine import _callback, _cancel, simulate
from .project import MAX_MEMORY_BYTES, MAX_WORK, resource_plan, validate_project

MAX_SWEEP_POINTS = 64
MAX_MIXTURE_SYSTEMS = 8
MAX_RETAINED_JSON = 8 << 20


@dataclass(frozen=True, slots=True)
class SweepResult:
    _json: str

    def to_dict(self):
        return json.loads(self._json)


@dataclass(frozen=True, slots=True)
class MixtureResult:
    _fid: bytes
    _times: bytes
    _provenance: str

    @property
    def fid(self):
        return np.frombuffer(self._fid, dtype=np.complex128)

    @property
    def times_s(self):
        return np.frombuffer(self._times, dtype=np.float64)

    @property
    def provenance(self):
        return json.loads(self._provenance)


def _fail(message):
    raise NMRNextError("INVALID_SPINFORGE_EXPLORATION", message)


def _allowed_paths(project):
    paths = {}
    for index in range(len(project["spins"])):
        paths[("spins", index, "offset_hz")] = "Hz"
    for index in range(len(project["couplings"])):
        paths[("couplings", index, "j_hz")] = "Hz"
    for index, event in enumerate(project["events"]):
        prefix = ("events", index)
        if "duration_s" in event:
            paths[prefix + ("duration_s",)] = "s"
        if event["kind"] == "gradient":
            paths[prefix + ("strength_T_per_m",)] = "T/m"
        for channel_index in range(len(event.get("rotations", []))):
            for field in ("angle_deg", "phase_deg"):
                paths[prefix + ("rotations", channel_index, field)] = "degrees"
        containers = [(prefix, event)]
        containers += [(prefix + ("segments", segment_index), segment)
                       for segment_index, segment in enumerate(event.get("segments", []))]
        for channel_prefix, container in containers:
            if "segments" in channel_prefix:
                paths[channel_prefix + ("duration_s",)] = "s"
            for channel_index in range(len(container.get("channels", []))):
                for field, unit in (("nutation_hz", "Hz"), ("phase_deg", "degrees")):
                    paths[channel_prefix + ("channels", channel_index, field)] = unit
    return paths


def _admit(projects, max_work, max_memory_bytes):
    """Account for the complete serial workload before the first simulation."""
    plans = [resource_plan(project, max_work=max_work, max_memory_bytes=max_memory_bytes)
             for project in projects]
    serialized_bytes = sum(len(json.dumps(project).encode()) for project in projects)
    total_work = sum(plan["estimated_work"] for plan in plans)
    memory = max(plan["estimated_memory_bytes"] for plan in plans) + 4*serialized_bytes
    if serialized_bytes > MAX_RETAINED_JSON or total_work > max_work or memory > max_memory_bytes:
        raise NMRNextError("SPINFORGE_RESOURCE_LIMIT", "Complete exploration exceeds serial workload or retained-project budget")
    return {"estimated_work": total_work, "estimated_memory_bytes": memory,
            "project_bytes": serialized_bytes, "jobs": len(projects),
            "max_work": max_work, "max_memory_bytes": max_memory_bytes,
            "scope": "Serial dense-engine work plus retained project allowance; not process RSS"}


def sweep(project, paths, values, *, progress=None, cancel=None,
          max_work=MAX_WORK, max_memory_bytes=MAX_MEMORY_BYTES):
    """Set whitelisted same-unit numeric paths to each value, in input order.

    Objective is the signed complex first acquired sample, normalized exactly
    as the core Tr(rho I+)/Tr(Ix^2) receiver. Magnitude is also reported; it is
    not substituted for sign and no optimum is selected or fitted.
    """
    normalized = validate_project(project, max_work=max_work, max_memory_bytes=max_memory_bytes)
    if type(paths) is not list or not 1 <= len(paths) <= 128:
        _fail("Provide 1..128 explicit numeric field paths")
    allowed = _allowed_paths(normalized)
    selected = []
    for path in paths:
        if type(path) not in (list, tuple) or any(type(key) not in (str, int) for key in path):
            _fail("Field paths contain only string fields and integer indices")
        key = tuple(path)
        if key not in allowed or key in selected:
            _fail("Unknown, duplicate or unsupported numeric field path")
        selected.append(key)
    units = {allowed[path] for path in selected}
    if len(units) != 1:
        _fail("Grouped fields must use the same physical units")
    if type(values) is not list or not 1 <= len(values) <= MAX_SWEEP_POINTS:
        _fail("A sweep requires 1..64 explicit parameter values")
    projects = []
    retained_bytes = 0
    for value in values:
        _cancel(cancel)
        if type(value) not in (int, float) or abs(value) > 1e12 or not math.isfinite(value):
            _fail("Sweep values must be bounded finite numbers")
        candidate = copy.deepcopy(normalized)
        for path in selected:
            target = candidate
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
        candidate = validate_project(candidate, max_work=max_work, max_memory_bytes=max_memory_bytes)
        retained_bytes += len(json.dumps(candidate).encode())
        if retained_bytes > MAX_RETAINED_JSON or 4*retained_bytes > max_memory_bytes:
            raise NMRNextError("SPINFORGE_RESOURCE_LIMIT", "Retained sweep projects exceed admission budget")
        projects.append(candidate)
    plan = _admit(projects, max_work, max_memory_bytes)
    rows = []
    for index, candidate in enumerate(projects):
        _cancel(cancel)
        result = simulate(candidate, cancel=cancel, max_work=max_work, max_memory_bytes=max_memory_bytes)
        signal = complex(result.fid[0])
        rows.append({"parameter": float(values[index]), "real": signal.real,
                     "imag": signal.imag, "magnitude": abs(signal)})
        del result
        _callback(progress, {"stage": "sweep", "completed": index+1, "total": len(projects)})
    _cancel(cancel)
    report = {"schema_version": "1", "kind": "spinforge_sweep", "paths": selected,
              "units": next(iter(units)), "rows": rows, "resource_plan": plan,
              "base_project": normalized,
              "objective": "First complex FID sample; Tr(rho I+)/Tr(Ix^2), including declared receiver and cycle weights; no fitted optimum"}
    return SweepResult(json.dumps(report, allow_nan=False, sort_keys=True))


def simulate_mixture(projects, weights, *, progress=None, cancel=None,
                     max_work=MAX_WORK, max_memory_bytes=MAX_MEMORY_BYTES):
    """Average independent systems on a common acquisition grid and receiver.

    Nonnegative weights are normalized to sum one. Each system evolves
    independently; this is neither exchange nor a spatial-gradient ensemble.
    """
    if type(projects) is not list or not 1 <= len(projects) <= MAX_MIXTURE_SYSTEMS:
        _fail("A mixture requires 1..8 independent systems")
    if type(weights) is not list or len(weights) != len(projects):
        _fail("Provide one nonnegative weight per system")
    for weight in weights:
        if type(weight) not in (int, float) or not 0 <= weight <= 1e6 or not math.isfinite(weight):
            _fail("Mixture weights must be finite and nonnegative")
    total = math.fsum(weights)
    if total <= 0:
        _fail("Mixture weights require a positive total")
    normalized = [validate_project(project, max_work=max_work, max_memory_bytes=max_memory_bytes)
                  for project in projects]
    signatures = []
    for project in normalized:
        acquisition = project["acquisition"]
        isotope = next(spin["isotope"] for spin in project["spins"] if spin["id"] == acquisition["spin"])
        signatures.append((acquisition["spin"], isotope, acquisition["points"], acquisition["dwell_s"],
                           acquisition["receiver_phase_deg"], project.get("references", {}),
                           [cycle["receiver_phase_deg"] for cycle in project["phase_cycle"]]))
    if any(signature != signatures[0] for signature in signatures[1:]):
        _fail("Mixture detection, isotope, grid, references and receiver phases must match")
    plan = _admit(normalized, max_work, max_memory_bytes)
    normalized_weights = [weight/total for weight in weights]
    fid = np.zeros(normalized[0]["acquisition"]["points"], dtype=np.complex128)
    times = None
    for index, project in enumerate(normalized):
        _cancel(cancel)
        result = simulate(project, cancel=cancel, max_work=max_work, max_memory_bytes=max_memory_bytes)
        fid += normalized_weights[index]*result.fid
        if times is None:
            times = result.times_s.tobytes()
        del result
        _callback(progress, {"stage": "mixture", "completed": index+1, "total": len(normalized)})
    _cancel(cancel)
    provenance = {"kind": "spinforge_independent_mixture", "normalized_weights": normalized_weights,
                  "projects": normalized, "resource_plan": plan,
                  "scope": "Independent system FID average; not exchange or persistent spatial isochromats"}
    return MixtureResult(fid.tobytes(), times, json.dumps(provenance, allow_nan=False, sort_keys=True))

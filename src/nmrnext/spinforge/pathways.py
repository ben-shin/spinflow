"""Bounded mathematical coherence-order projection using the physical 1D engine.

Each requested order is a finite Fourier coefficient of runs with a virtual
instantaneous z rotation at an event boundary. No pulse-selection experiment,
gradient, or individually enumerated coherence tree is implied.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import itertools
import json
import math

import numpy as np

from ..errors import NMRNextError
from .engine import _callback, _cancel, simulate
from .project import MAX_EVENTS, MAX_MEMORY_BYTES, MAX_WORK, resource_plan, validate_project

MAX_CHECKPOINTS = 3
MAX_TAGGED_RUNS = 81


def _fail(message, code="INVALID_SPINFORGE_PATHWAY"):
    raise NMRNextError(code, message)


@dataclass(frozen=True, slots=True)
class PathwayResult:
    _total: bytes
    _selected: bytes
    _rejected: bytes
    _report_json: str

    @property
    def total_fid(self):
        return np.frombuffer(self._total, dtype=np.complex128)

    @property
    def selected_fid(self):
        return np.frombuffer(self._selected, dtype=np.complex128)

    @property
    def rejected_fid(self):
        return np.frombuffer(self._rejected, dtype=np.complex128)

    def to_dict(self):
        report = json.loads(self._report_json)
        for label, fid in (("total_fid", self.total_fid),
                           ("selected_fid", self.selected_fid),
                           ("rejected_fid", self.rejected_fid)):
            report[label] = [[float(z.real), float(z.imag)] for z in fid]
        return report


def _checkpoint_spec(project, checkpoints):
    if type(checkpoints) is not list or not 1 <= len(checkpoints) <= MAX_CHECKPOINTS:
        _fail("Provide 1..3 ordered event checkpoints")
    events = {"initial": -1, **{event["id"]: i for i, event in enumerate(project["events"])}}
    isotope_spins = {}
    for spin in project["spins"]:
        isotope_spins.setdefault(spin["isotope"], []).append(spin["id"])
    checked, tags = [], []
    previous = -2
    for index, checkpoint in enumerate(checkpoints):
        if type(checkpoint) is not dict or set(checkpoint) != {"after_event", "orders"}:
            _fail("Each checkpoint needs after_event and isotope orders")
        event_id = checkpoint["after_event"]
        if type(event_id) is not str or event_id not in events or events[event_id] <= previous:
            _fail("Checkpoint events must exist, be unique, and follow sequence order")
        previous = events[event_id]
        orders = checkpoint["orders"]
        if type(orders) is not dict or not orders or len(orders) > len(isotope_spins):
            _fail("Specify at least one present isotope at each checkpoint")
        if any(type(isotope) is not str for isotope in orders):
            _fail("Isotope order keys must be strings")
        clean = {}
        for isotope, order in sorted(orders.items()):
            if isotope not in isotope_spins or type(order) is not int:
                _fail("Coherence orders must be integers for present isotopes")
            k = len(isotope_spins[isotope])
            if abs(order) > k:
                _fail("Coherence order exceeds isotope spin count")
            clean[isotope] = order
            tags.append({"checkpoint": index, "event_id": event_id,
                         "isotope": isotope, "spins": isotope_spins[isotope],
                         "order": order, "phase_count": 2*k+1})
        checked.append({"after_event": event_id, "orders": clean})
    jobs = math.prod(tag["phase_count"] for tag in tags)
    if jobs > MAX_TAGGED_RUNS:
        _fail("Finite phase grid exceeds 81 tagged runs", "SPINFORGE_RESOURCE_LIMIT")
    return checked, tags, jobs


def _tagged_project(project, tags, phase_indices):
    additions = {}
    for tag_index, (tag, phase_index) in enumerate(zip(tags, phase_indices)):
        phase = 360.0*phase_index/tag["phase_count"]
        for step, (angle, axis_phase) in enumerate(((-90., 0.), (phase, 90.), (+90., 0.))):
            event = {"id": f"__spinforge_projection_{tag_index}_{step}",
                     "kind": "pulse", "rotations": [
                         {"spin": spin, "angle_deg": angle, "phase_deg": axis_phase}
                         for spin in tag["spins"]]}
            additions.setdefault(tag["event_id"], []).append(event)
    variant = copy.deepcopy(project)
    original_events = variant["events"]
    variant["events"] = additions.get("initial", []).copy()
    for event in original_events:
        variant["events"].append(event)
        variant["events"].extend(additions.get(event["id"], ()))
    return variant


def analyze_pathways(project, checkpoints, *, progress=None, cancel=None,
                     max_work=MAX_WORK, max_memory_bytes=MAX_MEMORY_BYTES):
    """Project per-isotope q=m_row-m_col at selected sequence boundaries.

    For K spins of one isotope the exact grid has 2K+1 phases. A +z virtual
    rotation maps rho_mn to exp(-i q phi) rho_mn, so the q coefficient uses
    exp(+i q phi). All simulations use the same closed physical engine and
    preserve the original total FID separately.
    """
    if type(project) is dict and ("indirect" in project or "dynamics" in project):
        _fail("Pathway projection currently supports closed 1D projects only")
    normalized = validate_project(project, max_work=max_work, max_memory_bytes=max_memory_bytes)
    checked, tags, jobs = _checkpoint_spec(normalized, checkpoints)
    if len(normalized["events"]) + 3*len(tags) > MAX_EVENTS:
        _fail("Virtual tag pulses exceed the sequence event bound", "SPINFORGE_RESOURCE_LIMIT")
    template = _tagged_project(normalized, tags, [0]*len(tags))
    # Validate generated event IDs and complete serial workload before running.
    tagged = validate_project(template, max_work=max_work, max_memory_bytes=max_memory_bytes)
    base_plan = resource_plan(normalized, max_work=max_work, max_memory_bytes=max_memory_bytes)
    tagged_plan = resource_plan(tagged, max_work=max_work, max_memory_bytes=max_memory_bytes)
    estimated_work = base_plan["estimated_work"] + jobs*tagged_plan["estimated_work"]
    fid_bytes = normalized["acquisition"]["points"]*16
    estimated_memory = max(base_plan["estimated_memory_bytes"], tagged_plan["estimated_memory_bytes"]) + 4*fid_bytes
    if estimated_work > max_work or estimated_memory > max_memory_bytes:
        _fail("Complete phase grid exceeds aggregate work or memory budget", "SPINFORGE_RESOURCE_LIMIT")
    plan = {"tagged_runs": jobs, "total_simulations": jobs+1,
            "estimated_work": estimated_work, "estimated_memory_bytes": estimated_memory,
            "max_work": max_work, "max_memory_bytes": max_memory_bytes,
            "scope": "Serial dense-engine jobs plus four retained complex FIDs; not process RSS"}
    _cancel(cancel)
    original = simulate(normalized, cancel=cancel, max_work=max_work, max_memory_bytes=max_memory_bytes)
    total = original.fid.copy()
    del original
    selected = np.zeros_like(total)
    grids = (range(tag["phase_count"]) for tag in tags)
    for run, indices in enumerate(itertools.product(*grids), 1):
        _cancel(cancel)
        variant = _tagged_project(normalized, tags, indices)
        result = simulate(variant, cancel=cancel, max_work=max_work, max_memory_bytes=max_memory_bytes)
        angle = math.fsum(tag["order"]*2*math.pi*index/tag["phase_count"]
                          for tag, index in zip(tags, indices))
        coefficient = complex(math.cos(angle), math.sin(angle))/jobs
        selected += coefficient*result.fid
        del result
        _callback(progress, {"stage": "pathway_projection", "completed": run, "total": jobs})
    _cancel(cancel)
    rejected = total-selected
    report = {"schema_version": "1", "kind": "spinforge_pathway_projection",
              "scope": "mathematical_coherence_projection", "checkpoints": checked,
              "phase_grids": [{"after_event": tag["event_id"], "isotope": tag["isotope"],
                               "order": tag["order"], "phase_count": tag["phase_count"]}
                              for tag in tags],
              "resource_plan": plan,
              "meaning": "Selected/rejected are exact finite-grid algebraic components of the original closed-system FID; virtual z tags are not physical gradients or selection scans",
              "normalization": "Tr(rho I+)/Tr(Ix^2), with original receiver, cycle, and ensemble weights"}
    return PathwayResult(total.tobytes(), selected.tobytes(), rejected.tobytes(),
                         json.dumps(report, sort_keys=True, allow_nan=False))

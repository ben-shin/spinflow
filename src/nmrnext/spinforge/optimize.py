"""Reproducible bounded discrete parameter search over the existing sweep."""
from dataclasses import dataclass
import json

from ..errors import NMRNextError
from .project import MAX_MEMORY_BYTES, MAX_WORK


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    _json: str

    def to_dict(self):
        return json.loads(self._json)


def optimize(project, paths, values, *, metric="real", sense="max", progress=None,
             cancel=None, max_work=MAX_WORK, max_memory_bytes=MAX_MEMORY_BYTES):
    """Pick the first tied best first-receiver response from the full grid.

    This is nominal teaching optimization of the simulated FID, not hardware
    calibration, robust offset optimization, or continuous fitting.
    """
    if metric not in ("real", "imag", "magnitude") or sense not in ("max", "min"):
        raise NMRNextError("INVALID_SPINFORGE_OPTIMIZATION", "Choose real/imag/magnitude and max/min")
    from .explore import sweep
    report = sweep(project, paths, values, progress=progress, cancel=cancel,
                   max_work=max_work, max_memory_bytes=max_memory_bytes).to_dict()
    rows = report["rows"]
    index = 0
    score = rows[0][metric]
    for candidate_index, row in enumerate(rows[1:], 1):
        candidate = row[metric]
        if (sense == "max" and candidate > score) or (sense == "min" and candidate < score):
            index, score = candidate_index, candidate
    result = {"schema_version": "1", "kind": "spinforge_discrete_optimization",
              "metric": metric, "sense": sense, "objective_scope": "nominal_first_receiver_fid",
              "tie_policy": "first input grid row", "winner": {"index": index,
              "parameter": rows[index]["parameter"], "score": score,
              "response": {key: rows[index][key] for key in ("real", "imag", "magnitude")}},
              "sweep": report}
    return OptimizationResult(json.dumps(result, sort_keys=True, allow_nan=False))

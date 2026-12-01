"""Public SpinForge open-model subject, separate from external QuTiP process."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    sys.path.insert(0, str(args.source / "src"))
    from nmrnext.spinforge.engine import simulate
    args.output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    spec = json.loads(args.protocol.read_text())
    for case in spec["cases"]:
        events = []
        def pulse(name, angle, phase):
            events.append({"id": name, "kind": "pulse", "rotations": [
                {"spin": "H", "angle_deg": angle, "phase_deg": phase}]})
        def delay(name, duration):
            events.append({"id": name, "kind": "delay", "duration_s": duration})
        if "wait" in case:
            delay("wait", case["wait"])
        if case.get("readout_y"):
            pulse("readout", 90., 90.)
        if "rf_hz" in case:
            events.append({"id": "finite", "kind": "irradiation", "duration_s": case["rf_duration"],
                           "channels": [{"spin": "H", "nutation_hz": case["rf_hz"], "phase_deg": 0.}]})
        if "echoes" in case:
            pulse("excite", 90., 0.)
            for echo in range(case["echoes"]):
                delay(f"echo{echo}-a", case["tau"])
                pulse(f"echo{echo}-pulse", 180., 90.)
                delay(f"echo{echo}-b", case["tau"])
        dynamics = {"model": "local_unital_lindblad_v1", "relaxation": [
            {"spin": "H", "t1_s": case["T1"], "t2_s": case["T2"]}]}
        if "kAB" in case:
            dynamics["exchange"] = {"k_ab_per_s": case["kAB"], "k_ba_per_s": case["kBA"],
                "offsets_b_hz": {"H": case["fB"]}, "initial_populations": [case["pA"], case["pB"]]}
        project = {"schema_version": "1", "kind": "spinforge_project", "name": case["id"],
                   "spins": [{"id": "H", "isotope": "1H", "offset_hz": case["fA"]}], "couplings": [],
                   "initial": [{"coefficient": 1., "operators": {"H": case["initial"]}}],
                   "events": events, "dynamics": dynamics,
                   "acquisition": {"spin": "H", "points": case["points"], "dwell_s": case["dwell"],
                                   "receiver_phase_deg": case["receiver"], "decouple": []}}
        result = simulate(project)
        physical = result.site_populations[:, :, None, None] * np.eye(2)[None, None, :, :] / 2
        physical = physical + .2 * result.site_event_states[0, 0]
        np.savez(args.output / (case["id"] + ".npz"), fid=result.fid, site_density=physical,
                 populations=result.site_populations, event_times=result.event_times_s)
    import scipy
    paths = list((args.source / "src/nmrnext/spinforge").glob("*.py"))
    manifest = {"engine": "SpinForge", "numpy": np.__version__, "scipy": scipy.__version__,
                "protocol_sha256": hashlib.sha256(args.protocol.read_bytes()).hexdigest(),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "source_sha256": {str(f.relative_to(args.source)): hashlib.sha256(f.read_bytes()).hexdigest() for f in paths},
                "elapsed_s": time.perf_counter() - start}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()

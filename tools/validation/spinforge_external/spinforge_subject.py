"""Separate subject process, using only public SpinForge simulation APIs."""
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
    p.add_argument("--native-package", type=Path)
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    sys.path.insert(0, str(args.source / "src"))
    import nmrnext
    if args.native_package:
        nmrnext.__path__.append(str(args.native_package))
    from nmrnext.model import Axis, Dataset
    from nmrnext.operations import run_operations
    from nmrnext.spinforge.engine import inspect, simulate
    from nmrnext.spinforge.states import example_states_project, inspect_states, simulate_states, states_spectrum

    def coefficient(inspection, operators):
        term = next(t for t in inspection["product_operators"] if t["operators"] == operators)
        return term["coefficient_real"] + 1j * term["coefficient_imag"]

    def pulse(event_id, *rotations):
        return {"id": event_id, "kind": "pulse", "rotations": [
            {"spin": s, "angle_deg": a, "phase_deg": ph} for s, a, ph in rotations]}

    def delay(event_id, seconds):
        return {"id": event_id, "kind": "delay", "duration_s": seconds}

    args.output.mkdir(parents=True, exist_ok=False)
    spec = json.loads(args.protocol.read_text())
    start = time.perf_counter()
    for case in spec["cases"]:
        if case["kind"] == "states":
            project = example_states_project(h_offset_hz=case["fH"], n_offset_hz=case["fN"],
                        j_hz=case["J"], points1=case["points1"], dwell1_s=case["dwell1"],
                        points2=case["points2"], dwell2_s=case["dwell2"])
            result = simulate_states(project)
            spectrum = states_spectrum(result, backend="native")
            selection = np.empty((2, case["points1"], 2), dtype=complex)
            for i in range(case["points1"]):
                for q, name in enumerate(("C", "S")):
                    for scan in (0, 1):
                        selection[q, i, scan] = coefficient(inspect_states(result, i, name, scan, 11),
                                                           {"H": "z", "N": "z"})
            values = {"raw": result.data, "selected": selection.mean(axis=2),
                      "trajectory_selection": selection, "spectrum": spectrum.data,
                      "frequency1": spectrum.coordinates("N"), "frequency2": spectrum.coordinates("H")}
        else:
            project = {"schema_version": "1", "kind": "spinforge_project", "name": case["id"],
                       "spins": [{"id": "H", "isotope": "1H", "offset_hz": case["fH"]}],
                       "couplings": [], "initial": [{"coefficient": 1., "operators": {"H": "z"}}],
                       "events": [pulse("H90y", ("H", 90, 90))],
                       "acquisition": {"spin": "H", "points": case["points2"], "dwell_s": case["dwell2"],
                                       "receiver_phase_deg": 0., "decouple": []}}
            if case["kind"] == "inept":
                project["spins"].append({"id": "N", "isotope": "15N", "offset_hz": case["fN"]})
                project["couplings"] = [{"spins": ["H", "N"], "j_hz": case["J"], "model": "weak"}]
                tau = 1 / (4 * abs(case["J"]))
                project["events"] = [pulse("excite", ("H", 90, 0)), delay("a", tau),
                    pulse("echo1", ("H", 180, 90), ("N", 180, 0)), delay("b", tau),
                    pulse("transfer", ("H", 90, 90), ("N", 90, 0)), delay("c", tau),
                    pulse("echo2", ("H", 180, 0), ("N", 180, 0)), delay("d", tau)]
                project["acquisition"].update(spin="N", receiver_phase_deg=180.)
            result = simulate(project)
            values = {"fid": result.fid}
            if case["kind"] == "inept":
                values["checkpoints"] = np.array([coefficient(inspect(result, i), axes) for i, axes in [
                    (1, {"H": "y"}), (4, {"H": "x", "N": "z"}),
                    (5, {"H": "z", "N": "y"}), (8, {"N": "x"})]])
            source = Dataset(np.stack((result.fid.real, result.fid.imag)),
                             [Axis("a0", case["points2"], step=case["dwell2"])], complex_axes=("a0",))
            spectrum = run_operations(source, [{"op": "fft", "axis": "a0"}], backend="native")
            values.update(spectrum=spectrum.data[0] + 1j * spectrum.data[1],
                          frequency2=spectrum.coordinates("a0"))
        np.savez(args.output / (case["id"] + ".npz"), **values)
    sources = list((args.source / "src/nmrnext/spinforge").glob("*.py"))
    sources += [args.source / "src/nmrnext/model.py", args.source / "src/nmrnext/operations.py"]
    import nmrnext._native as native
    manifest = {"engine": "SpinForge", "python": sys.version, "numpy": np.__version__,
                "protocol_sha256": hashlib.sha256(args.protocol.read_bytes()).hexdigest(),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "source_sha256": {str(f.relative_to(args.source)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sources},
                "native_extension_sha256": hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
                "elapsed_s": time.perf_counter() - start}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()

"""External process: genuine QuTiP operators and Liouvillian ODE propagation.

No SpinForge import, matrix builders, event IR, or generated project is used.
The fixed physical pulse train is authored here from protocol-v1.json.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import qutip as qt


OPTIONS = {"method": "vern9", "atol": 1e-14, "rtol": 1e-13,
           "nsteps": 100000, "normalize_output": False, "store_states": True}


def operators(pair):
    single = {axis: qt.jmat(.5, axis) for axis in "xyz"}
    if not pair:
        return {"H": single}
    return {"H": {a: qt.tensor(v, qt.qeye(2)) for a, v in single.items()},
            "N": {a: qt.tensor(qt.qeye(2), v) for a, v in single.items()}}


def pulse(rho, ops, *rotations):
    generator = 0 * rho
    for spin, angle, phase in rotations:
        phi = np.deg2rad(phase)
        generator += np.deg2rad(angle) * (np.cos(phi) * ops[spin]["x"] + np.sin(phi) * ops[spin]["y"])
    rotation = (-1j * generator).expm()
    return rotation * rho * rotation.dag()


def evolve(rho, h, seconds):
    if seconds == 0:
        return rho
    return qt.mesolve(h, rho, [0., seconds], c_ops=[], options=OPTIONS).states[-1]


def acquire(rho, h, ops, spin, points, dwell, receiver):
    detect = ops[spin]["x"] + 1j * ops[spin]["y"]
    norm = (ops[spin]["x"] * ops[spin]["x"]).tr().real
    # Density ODE, no normalization of the traceless deviation operator.
    states = qt.mesolve(h, rho, np.arange(points) * dwell, c_ops=[], options=OPTIONS).states
    return np.array([(r * detect).tr() / norm for r in states]) * np.exp(-1j * np.deg2rad(receiver))


def coefficient(rho, basis):
    return (basis.dag() * rho).tr() / (basis.dag() * basis).tr()


def run_case(case):
    o = operators(case["kind"] != "fid")
    h = 2 * np.pi * case["fH"] * o["H"]["z"]
    if case["kind"] == "fid":
        rho = pulse(o["H"]["z"], o, ("H", 90, 90))
        return {"fid": acquire(rho, h, o, "H", case["points2"], case["dwell2"], 0)}
    j = case["J"]
    tau = 1 / (4 * abs(j))
    h += 2 * np.pi * (case["fN"] * o["N"]["z"] + j * o["H"]["z"] * o["N"]["z"])

    def transfer():
        rho = pulse(o["H"]["z"], o, ("H", 90, 0))
        checkpoints = [coefficient(rho, o["H"]["y"])]
        rho = evolve(rho, h, tau)
        rho = pulse(rho, o, ("H", 180, 90), ("N", 180, 0))
        rho = evolve(rho, h, tau)
        checkpoints.append(coefficient(rho, 2 * o["H"]["x"] * o["N"]["z"]))
        rho = pulse(rho, o, ("H", 90, 90), ("N", 90, 0))
        checkpoints.append(coefficient(rho, 2 * o["H"]["z"] * o["N"]["y"]))
        return rho, checkpoints

    if case["kind"] == "inept":
        rho, checkpoints = transfer()
        rho = evolve(rho, h, tau)
        rho = pulse(rho, o, ("H", 180, 0), ("N", 180, 0))
        rho = evolve(rho, h, tau)
        checkpoints.append(coefficient(rho, o["N"]["x"]))
        return {"fid": acquire(rho, h, o, "N", case["points2"], case["dwell2"], 180),
                "checkpoints": np.array(checkpoints)}

    raw = np.empty((4, case["points1"], case["points2"]))
    selected = np.empty((2, case["points1"]), dtype=complex)
    trajectory_selection = np.empty((2, case["points1"], 2), dtype=complex)
    # Genuine increments, C/S readbacks and two phase-selected physical scans.
    for increment in range(case["points1"]):
        half = increment * case["dwell1"] / 2
        for readout, readback_phase in enumerate((0, 90)):
            signals, selection = [], []
            for second_phase in (0, 90):
                rho, _ = transfer()
                rho = evolve(rho, h, half)
                rho = pulse(rho, o, ("H", 180, 0))
                rho = evolve(rho, h, half)
                rho = pulse(rho, o, ("N", 90, readback_phase))
                rho = pulse(rho, o, ("N", 180, 0))
                rho = pulse(rho, o, ("N", 180, second_phase))
                selection.append(coefficient(rho, 2 * o["H"]["z"] * o["N"]["z"]))
                rho = pulse(rho, o, ("H", 90, 90))
                rho = evolve(rho, h, tau)
                rho = pulse(rho, o, ("H", 180, 90), ("N", 180, 0))
                rho = evolve(rho, h, tau)
                # Ideal N decoupling removes J during acquisition only.
                ha = 2 * np.pi * (case["fH"] * o["H"]["z"] + case["fN"] * o["N"]["z"])
                signals.append(acquire(rho, ha, o, "H", case["points2"], case["dwell2"], -90))
            fid = .5 * (signals[0] + signals[1])
            raw[readout, increment], raw[readout + 2, increment] = fid.real, fid.imag
            selected[readout, increment] = .5 * sum(selection)
            trajectory_selection[readout, increment] = selection
    return {"raw": raw, "selected": selected, "trajectory_selection": trajectory_selection}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if qt.__version__ != "5.2.2":
        raise RuntimeError("Pinned QuTiP 5.2.2 is required")
    args.output.mkdir(parents=True, exist_ok=False)
    protocol = json.loads(args.protocol.read_text())
    started = time.perf_counter()
    for case in protocol["cases"]:
        np.savez(args.output / (case["id"] + ".npz"), **run_case(case))
    manifest = {"engine": "QuTiP", "version": qt.__version__, "python": sys.version,
                "numpy": np.__version__, "solver_options": OPTIONS,
                "protocol_sha256": hashlib.sha256(args.protocol.read_bytes()).hexdigest(),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "elapsed_s": time.perf_counter() - started}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()

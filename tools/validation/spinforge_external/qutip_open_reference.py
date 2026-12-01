"""Independent positive-density QuTiP model, including classical site jumps."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import qutip as qt


OPTIONS = {"method": "vern9", "atol": 1e-14, "rtol": 1e-13,
           "nsteps": 100000, "normalize_output": False, "store_states": True}
EPSILON = .2


def run(case):
    x, y, z = [qt.jmat(.5, axis) for axis in "xyz"]
    identity = qt.qeye(2)
    local = [np.sqrt(.5 / case["T1"]) * (x + 1j * y),
             np.sqrt(.5 / case["T1"]) * (x - 1j * y),
             np.sqrt(2 * (1 / case["T2"] - 1 / (2 * case["T1"]))) * z]
    initial = {"x": x, "z": z}[case["initial"]]
    physical = identity / 2 + EPSILON * initial
    exchange = "kAB" in case
    if exchange:
        a, b = qt.basis(2, 0), qt.basis(2, 1)
        pa, pb = a.proj(), b.proj()
        rho = qt.tensor(case["pA"] * pa + case["pB"] * pb, physical)
        h = 2 * np.pi * (qt.tensor(pa, case["fA"] * z) + qt.tensor(pb, case["fB"] * z))
        collapse = [qt.tensor(identity, c) for c in local]
        collapse += [np.sqrt(case["kAB"]) * qt.tensor(b * a.dag(), identity),
                     np.sqrt(case["kBA"]) * qt.tensor(a * b.dag(), identity)]
        x, y, z = [qt.tensor(identity, op) for op in (x, y, z)]
    else:
        rho, h, collapse = physical, 2 * np.pi * case["fA"] * z, local
    history, times = [rho], [0.]

    def event(duration, rf=None, rotation=None):
        nonlocal rho
        if rotation is not None:
            angle, axis = rotation
            u = (-1j * np.deg2rad(angle) * axis).expm()
            rho = u * rho * u.dag()
        elif duration:
            rho = qt.mesolve(h if rf is None else h + 2 * np.pi * rf * x,
                             rho, [0., duration], collapse, options=OPTIONS).states[-1]
        history.append(rho)
        times.append(times[-1] + duration)

    if "wait" in case:
        event(case["wait"])
    if case.get("readout_y"):
        event(0., rotation=(90, y))
    if "rf_hz" in case:
        event(case["rf_duration"], rf=case["rf_hz"])
    if "echoes" in case:
        event(0., rotation=(90, x))
        for _ in range(case["echoes"]):
            event(case["tau"])
            event(0., rotation=(180, y))
            event(case["tau"])
    acquisition = qt.mesolve(h, rho, np.arange(case["points"]) * case["dwell"],
                            collapse, options=OPTIONS).states
    # Embedded spin norm is per site, not total site-Hilbert dimension.
    norm = .5
    fid = np.array([(state * (x + 1j * y)).tr() / (EPSILON * norm) for state in acquisition])
    fid *= np.exp(-1j * np.deg2rad(case["receiver"]))
    sites = 2 if exchange else 1
    blocks = np.empty((len(history), sites, 2, 2), dtype=complex)
    for i, state in enumerate(history):
        matrix = state.full()
        for site in range(sites):
            blocks[i, site] = matrix[2 * site:2 * site + 2, 2 * site:2 * site + 2] if exchange else matrix
    populations = np.trace(blocks, axis1=2, axis2=3).real
    return {"fid": fid, "site_density": blocks, "populations": populations, "event_times": np.array(times)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if qt.__version__ != "5.2.2":
        raise RuntimeError("Pinned QuTiP5.2.2 required")
    args.output.mkdir(parents=True, exist_ok=False)
    spec = json.loads(args.protocol.read_text())
    start = time.perf_counter()
    for case in spec["cases"]:
        np.savez(args.output / (case["id"] + ".npz"), **run(case))
    import scipy
    manifest = {"engine": "QuTiP", "version": qt.__version__, "numpy": np.__version__, "scipy": scipy.__version__,
                "method": "positive physical spin-density and site Hilbert-label collapse jumps, density ODE",
                "solver_options": OPTIONS, "protocol_sha256": hashlib.sha256(args.protocol.read_bytes()).hexdigest(),
                "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "elapsed_s": time.perf_counter() - start}
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()

"""Fixed-gate open-model parity plus independent scalar analytical controls."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def analytic(case, times):
    if "kAB" in case:
        ka, kb = case["kAB"], case["kBA"]
        a = 2j * np.pi * case["fA"] - 1 / case["T2"] - ka
        b = 2j * np.pi * case["fB"] - 1 / case["T2"] - kb
        mean, difference = (a + b) / 2, (a - b) / 2
        delta = np.sqrt(difference ** 2 + ka * kb)
        initial = np.array([case["pA"], case["pB"]])
        d_initial = np.array([difference * initial[0] + kb * initial[1],
                              ka * initial[0] - difference * initial[1]])
        return np.exp(mean * times)[None, :] * (
            initial[:, None] * np.cosh(delta * times)[None, :] +
            d_initial[:, None] * (np.sinh(delta * times) / delta)[None, :])
    signal = np.exp(-times / case["T2"]) * np.exp(2j * np.pi * case["fA"] * times)
    if case.get("readout_y"):
        signal *= np.exp(-case["wait"] / case["T1"])
    if "rf_hz" in case:
        r1, r2, w = 1 / case["T1"], 1 / case["T2"], 2 * np.pi * case["rf_hz"]
        mean, diff = (r1 + r2) / 2, (r1 - r2) / 2
        beta, duration = np.sqrt(w * w - diff * diff), case["rf_duration"]
        y = -np.exp(-mean * duration) * w / beta * np.sin(beta * duration)
        signal *= 1j * y
    if "echoes" in case:
        signal *= np.exp(-2 * case["echoes"] * case["tau"] / case["T2"])
    return signal


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--external", type=Path, required=True)
    p.add_argument("--subject", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    if args.report.exists():
        raise FileExistsError("Fresh report required")
    digest = hashlib.sha256(args.protocol.read_bytes()).hexdigest()
    spec = json.loads(args.protocol.read_text())
    for directory in (args.external, args.subject):
        if json.loads((directory / "manifest.json").read_text())["protocol_sha256"] != digest:
            raise ValueError("Protocol/runner mismatch")
    report = {"status": "PASS", "protocol_sha256": digest, "checks": [], "cases": []}

    def check(name, actual, expected, fid=False):
        tol = 3e-12 if fid else 2e-12
        actual, expected = np.asarray(actual), np.asarray(expected)
        finite = bool(np.isfinite(actual).all() and np.isfinite(expected).all())
        shape = actual.shape == expected.shape
        passed = shape and finite and bool(np.allclose(actual, expected, atol=tol, rtol=tol))
        report["checks"].append({"name": name, "status": "PASS" if passed else "FAIL",
            "shape": list(actual.shape), "max_absolute_error": float(abs(actual - expected).max()) if shape and finite else None,
            "atol": tol, "rtol": tol})
        if not passed:
            report["status"] = "FAIL"

    x = np.array([[0, 1], [1, 0]], dtype=complex) / 2
    y = np.array([[0, -1j], [1j, 0]], dtype=complex) / 2
    z = np.diag([.5, -.5]).astype(complex)
    for case in spec["cases"]:
        files = [directory / (case["id"] + ".npz") for directory in (args.external, args.subject)]
        with np.load(files[0], allow_pickle=False) as external, np.load(files[1], allow_pickle=False) as subject:
            prefix = case["id"] + "/"
            for field in ("fid", "site_density", "populations", "event_times"):
                check(prefix + "parity/" + field, subject[field], external[field], fid=field == "fid")
            times = np.arange(case["points"]) * case["dwell"]
            if "kAB" in case:
                expected = analytic(case, times + case["wait"]).sum(axis=0)
            else:
                expected = analytic(case, times)
            for name, values in (("QuTiP", external), ("SpinForge", subject)):
                check(prefix + name + "/analytic_fid", values["fid"], expected, fid=True)
                trace = np.trace(values["site_density"], axis1=2, axis2=3)
                check(prefix + name + "/site_trace", trace, values["populations"])
                check(prefix + name + "/total_trace", trace.sum(axis=1), np.ones(len(trace)))
                check(prefix + name + "/Hermitian", values["site_density"], values["site_density"].conj().swapaxes(-1, -2))
                minimum = float(np.linalg.eigvalsh(values["site_density"]).min())
                valid = np.isfinite(minimum) and minimum >= -2e-12
                report["checks"].append({"name": prefix + name + "/positivity", "status": "PASS" if valid else "FAIL",
                                         "minimum_eigenvalue": minimum, "allowed_minimum": -2e-12})
                if not valid:
                    report["status"] = "FAIL"
                if "kAB" in case:
                    t = values["event_times"]
                    equilibrium = case["kBA"] / (case["kAB"] + case["kBA"])
                    pa = equilibrium + (case["pA"] - equilibrium) * np.exp(-(case["kAB"] + case["kBA"]) * t)
                    populations = np.column_stack((pa, 1 - pa))
                    check(prefix + name + "/analytic_populations", values["populations"], populations)
                    v = analytic(case, t).T
                    density = populations[:, :, None, None] * np.eye(2) / 2 + .2 * (
                        v.real[:, :, None, None] * x + v.imag[:, :, None, None] * y)
                    check(prefix + name + "/analytic_site_density", values["site_density"], density)
                if case.get("readout_y"):
                    amplitude = np.exp(-case["wait"] / case["T1"])
                    check(prefix + name + "/T1_before_readout", values["site_density"][1, 0], np.eye(2) / 2 + .2 * amplitude * z)
                    check(prefix + name + "/T1_after_readout", values["site_density"][2, 0], np.eye(2) / 2 + .2 * amplitude * x)
                if "rf_hz" in case:
                    r1, r2, w = 1 / case["T1"], 1 / case["T2"], 2 * np.pi * case["rf_hz"]
                    mean, diff = (r1 + r2) / 2, (r1 - r2) / 2
                    beta, duration = np.sqrt(w * w - diff * diff), case["rf_duration"]
                    yy = -np.exp(-mean * duration) * w / beta * np.sin(beta * duration)
                    zz = np.exp(-mean * duration) * (np.cos(beta * duration) - diff / beta * np.sin(beta * duration))
                    check(prefix + name + "/simultaneous_RF_density", values["site_density"][-1, 0], np.eye(2) / 2 + .2 * (yy * y + zz * z))
                if "echoes" in case:
                    indices = [1 + 3 * n for n in range(1, case["echoes"] + 1)]
                    expected_echoes = np.array([np.eye(2) / 2 - .2 * np.exp(-2 * n * case["tau"] / case["T2"]) * y
                                               for n in range(1, case["echoes"] + 1)])
                    check(prefix + name + "/all_echo_density", values["site_density"][indices, 0], expected_echoes)
            report["cases"].append({"id": case["id"], "external_sha256": hashlib.sha256(files[0].read_bytes()).hexdigest(),
                                     "subject_sha256": hashlib.sha256(files[1].read_bytes()).hexdigest()})
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "checks": len(report["checks"]),
                      "failures": [r for r in report["checks"] if r["status"] != "PASS"]}, indent=2))
    raise SystemExit(0 if report["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()

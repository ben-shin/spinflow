"""Read-only numerical comparison with the prospective fixed acceptance gates."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def transform(raw):
    direct_c = np.fft.fftshift(np.fft.fft(raw[0] + 1j * raw[2], axis=1), axes=1)
    direct_s = np.fft.fftshift(np.fft.fft(raw[1] + 1j * raw[3], axis=1), axes=1)
    indirect_real = np.fft.fftshift(np.fft.fft(direct_c.real + 1j * direct_s.real, axis=0), axes=0)
    indirect_imag = np.fft.fftshift(np.fft.fft(direct_c.imag + 1j * direct_s.imag, axis=0), axes=0)
    return np.stack((indirect_real.real, indirect_real.imag, indirect_imag.real, indirect_imag.imag))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--protocol", type=Path, required=True)
    p.add_argument("--external", type=Path, required=True)
    p.add_argument("--subject", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    if args.report.exists():
        raise FileExistsError("Comparison report must be a fresh file")
    spec = json.loads(args.protocol.read_text())
    digest = hashlib.sha256(args.protocol.read_bytes()).hexdigest()
    for folder in (args.external, args.subject):
        if json.loads((folder / "manifest.json").read_text())["protocol_sha256"] != digest:
            raise ValueError("Runner/protocol mismatch")
    report = {"protocol_sha256": digest, "checks": [], "cases": [], "status": "PASS"}

    def check(name, actual, expected, atol=3e-12, rtol=3e-12):
        actual, expected = np.asarray(actual), np.asarray(expected)
        shape_ok = actual.shape == expected.shape
        finite = bool(np.isfinite(actual).all() and np.isfinite(expected).all())
        passed = shape_ok and finite and bool(np.allclose(actual, expected, atol=atol, rtol=rtol))
        record = {"name": name, "status": "PASS" if passed else "FAIL", "shape": list(actual.shape),
                  "max_absolute_error": float(np.max(abs(actual - expected))) if shape_ok and finite else None,
                  "atol": atol, "rtol": rtol}
        report["checks"].append(record)
        if not passed:
            report["status"] = "FAIL"

    for case in spec["cases"]:
        external_path, subject_path = [folder / (case["id"] + ".npz") for folder in (args.external, args.subject)]
        with np.load(external_path, allow_pickle=False) as external, np.load(subject_path, allow_pickle=False) as subject:
            prefix = case["id"] + "/"
            t2 = np.arange(case["points2"]) * case["dwell2"]
            if case["kind"] == "states":
                t1 = np.arange(case["points1"]) * case["dwell1"]
                c = np.cos(2 * np.pi * case["fN"] * t1)[:, None] * np.exp(2j * np.pi * case["fH"] * t2)
                s = np.sin(2 * np.pi * case["fN"] * t1)[:, None] * np.exp(2j * np.pi * case["fH"] * t2)
                analytic = np.stack((c.real, s.real, c.imag, s.imag))
                for label, values in (("QuTiP", external), ("SpinForge", subject)):
                    check(prefix + label + "/analytic_raw", values["raw"], analytic)
                    selection = -np.sign(case["J"]) * np.stack((
                        np.cos(2 * np.pi * case["fN"] * t1), np.sin(2 * np.pi * case["fN"] * t1)))
                    check(prefix + label + "/selected", values["selected"], selection, 2e-12, 2e-12)
                for channel, label in enumerate(("RR", "IR", "RI", "II")):
                    check(prefix + "parity/" + label, subject["raw"][channel], external["raw"][channel])
                check(prefix + "physical_scan_coefficients", subject["trajectory_selection"], external["trajectory_selection"], 2e-12, 2e-12)
                ext_fft = transform(external["raw"])
                check(prefix + "native_fft_external", subject["spectrum"], ext_fft,
                      case["points1"] * case["points2"] * 2e-11, 2e-11)
                check(prefix + "native_fft_analytic", subject["spectrum"], transform(analytic),
                      case["points1"] * case["points2"] * 2e-11, 2e-11)
                check(prefix + "frequency1_Hz", subject["frequency1"],
                      np.fft.fftshift(np.fft.fftfreq(case["points1"], case["dwell1"])), 1e-12, 0)
            else:
                frequency = case["fH"] if case["kind"] == "fid" else case["fN"]
                analytic = np.exp(2j * np.pi * frequency * t2)
                if case["kind"] == "inept":
                    analytic *= np.cos(np.pi * case["J"] * t2)
                    expected_checkpoints = [-1, np.sign(case["J"]), np.sign(case["J"]), -1]
                    for label, values in (("QuTiP", external), ("SpinForge", subject)):
                        check(prefix + label + "/checkpoints", values["checkpoints"], expected_checkpoints, 2e-12, 2e-12)
                    check(prefix + "checkpoint_parity", subject["checkpoints"], external["checkpoints"], 2e-12, 2e-12)
                check(prefix + "QuTiP/analytic_FID", external["fid"], analytic)
                check(prefix + "SpinForge/analytic_FID", subject["fid"], analytic)
                check(prefix + "FID_parity", subject["fid"], external["fid"])
                check(prefix + "native_fft_external", subject["spectrum"],
                      np.fft.fftshift(np.fft.fft(external["fid"])), case["points2"] * 2e-11, 2e-11)
            check(prefix + "frequency2_Hz", subject["frequency2"],
                  np.fft.fftshift(np.fft.fftfreq(case["points2"], case["dwell2"])), 1e-12, 0)
            if "expected_bin" in case:
                data = subject["spectrum"][0] if case["kind"] == "states" else subject["spectrum"]
                peak = list(np.unravel_index(np.argmax(abs(data)), data.shape))
                expected_peak = case["expected_bin"] if isinstance(case["expected_bin"], list) else [case["expected_bin"]]
                check(prefix + "exact_peak_bin", peak, expected_peak, 0, 0)
                check(prefix + "signed_peak_amplitude", data[tuple(peak)], case["expected_amplitude"],
                      case["expected_amplitude"] * 2e-11, 2e-11)
            report["cases"].append({"id": case["id"], "external_sha256": hashlib.sha256(external_path.read_bytes()).hexdigest(),
                                     "subject_sha256": hashlib.sha256(subject_path.read_bytes()).hexdigest()})
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "checks": len(report["checks"]),
                      "failures": [r for r in report["checks"] if r["status"] != "PASS"]}, indent=2))
    raise SystemExit(0 if report["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()

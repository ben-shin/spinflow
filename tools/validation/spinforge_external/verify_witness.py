"""Standard-library structural witness check; live compare.py rechecks arrays."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    protocol = Path(__file__).with_name("protocol-v1.json")
    spec = json.loads(protocol.read_text())
    report = json.loads(args.report.read_text())
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(report["protocol_sha256"] == hashlib.sha256(protocol.read_bytes()).hexdigest(), "Protocol mismatch")
    require([c["id"] for c in report["cases"]] == [c["id"] for c in spec["cases"]], "Incomplete cases")
    expected = set()
    for case in spec["cases"]:
        names = ["frequency2_Hz"]
        if case["kind"] == "states":
            names += [f"{engine}/{name}" for engine in ("QuTiP", "SpinForge") for name in ("analytic_raw", "selected")]
            names += ["parity/" + c for c in ("RR", "IR", "RI", "II")]
            names += ["physical_scan_coefficients", "native_fft_external", "native_fft_analytic", "frequency1_Hz"]
        else:
            names += ["QuTiP/analytic_FID", "SpinForge/analytic_FID", "FID_parity", "native_fft_external"]
            if case["kind"] == "inept":
                names += ["QuTiP/checkpoints", "SpinForge/checkpoints", "checkpoint_parity"]
        if "expected_bin" in case:
            names += ["exact_peak_bin", "signed_peak_amplitude"]
        expected.update(case["id"] + "/" + name for name in names)
    actual = [check["name"] for check in report["checks"]]
    require(len(actual) == len(expected) == 51 and set(actual) == expected, "Incomplete or duplicate checks")
    require(report["status"] == "PASS", "Nonpassing report")
    for check in report["checks"]:
        require(check["status"] == "PASS" and check["max_absolute_error"] is not None
                and math.isfinite(check["max_absolute_error"]) and check["max_absolute_error"] >= 0,
                "Nonpassing or invalid check")
        case_id, name = check["name"].split("/", 1)
        case = next(c for c in spec["cases"] if c["id"] == case_id)
        if name == "exact_peak_bin":
            atol, rtol = 0, 0
        elif name.startswith("frequency"):
            atol, rtol = 1e-12, 0
        elif name.startswith("native_fft") or name == "signed_peak_amplitude":
            atol = case.get("points1", 1) * case["points2"] * 2e-11
            rtol = 2e-11
        elif "checkpoint" in name or name.endswith("selected") or name == "physical_scan_coefficients":
            atol, rtol = 2e-12, 2e-12
        else:
            atol, rtol = 3e-12, 3e-12
        require(check["atol"] == atol and check["rtol"] == rtol, "Changed numerical gate")
    print("PASS: complete 51-check witness; live array reproduction remains a separate command")


if __name__ == "__main__":
    main()

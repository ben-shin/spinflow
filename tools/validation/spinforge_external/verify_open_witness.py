"""Standard-library completeness/gate check; live comparison recomputes arrays."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    protocol = Path(__file__).with_name("open_protocol-v1.json")
    spec = json.loads(protocol.read_text())
    report = json.loads(args.report.read_text())
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(report["protocol_sha256"] == hashlib.sha256(protocol.read_bytes()).hexdigest(), "Protocol mismatch")
    require([c["id"] for c in report["cases"]] == [c["id"] for c in spec["cases"]], "Missing case")
    expected = set()
    for case in spec["cases"]:
        names = ["parity/" + field for field in ("fid", "site_density", "populations", "event_times")]
        for engine in ("QuTiP", "SpinForge"):
            extra = ["analytic_fid", "site_trace", "total_trace", "Hermitian", "positivity"]
            if "kAB" in case:
                extra += ["analytic_populations", "analytic_site_density"]
            if case.get("readout_y"):
                extra += ["T1_before_readout", "T1_after_readout"]
            if "rf_hz" in case:
                extra += ["simultaneous_RF_density"]
            if "echoes" in case:
                extra += ["all_echo_density"]
            names += [engine + "/" + name for name in extra]
        expected.update(case["id"] + "/" + name for name in names)
    actual = [c["name"] for c in report["checks"]]
    require(len(actual) == len(expected) == 82 and set(actual) == expected, "Missing or duplicate check")
    require(report["status"] == "PASS", "Nonpassing report")
    for check in report["checks"]:
        require(check["status"] == "PASS", "Nonpassing check")
        if check["name"].endswith("/positivity"):
            value = check["minimum_eigenvalue"]
            require(math.isfinite(value) and value >= -2e-12 and check["allowed_minimum"] == -2e-12, "Positivity failure")
        else:
            tol = 3e-12 if check["name"].endswith("fid") else 2e-12
            require(check["atol"] == tol and check["rtol"] == tol, "Changed numerical gate")
            require(math.isfinite(check["max_absolute_error"]) and check["max_absolute_error"] >= 0, "Invalid error")
    print("PASS: complete 82-check open-model witness; live arrays remain a separate check")


if __name__ == "__main__":
    main()

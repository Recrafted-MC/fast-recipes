#!/usr/bin/env python3
"""Evaluate predeclared warmed crafting release gates; no automatic promotion."""
import argparse
import json
import math
from pathlib import Path

LIMITS = {"vanilla": 3.0, "same-slots": -5.0}
ORDERS = ("baseline_first", "candidate_first")


def load_phase(root, phase):
    folder = root / phase
    plan = json.loads((folder / "plan.json").read_text())
    summary = json.loads((folder / "summary.json").read_text())
    expected = ("off", 1) if phase == "aa" else ("adaptive-hashed", 16)
    if (plan.get("protocol") != "crossover-v2-isolation-order"
            or (plan["candidate_mode"], plan["capacity"]) != expected
            or plan["dataset"] not in LIMITS
            or (plan["warmup_pairs"], plan["scheduled_pairs"], plan["selected_pairs"], plan["crafts_per_arm"]) != (30, 32, 16, 72)
            or len(plan["runs"]) != 12 or sum(run["candidate_first"] for run in plan["runs"]) != 6
            or not summary["complete"] or summary["independent_jvms"] != 12
            or not summary.get("arm_isolation_verified") or len(summary["runs"]) != 12
            or [run["id"] for run in summary["runs"]] != [run["id"] for run in plan["runs"]]):
        raise ValueError(f"Invalid or incomplete {phase} protocol")
    for run in summary["runs"]:
        if len(set(run["accepted_batches"])) != 16 or len(run["metrics"]["cpu_ns"]["changes_percent"]) != 16:
            raise ValueError("Incomplete selected pairs")
        audit = run["arm_audit"]
        if audit["after_warmup"] != audit["after_measurement"]:
            raise ValueError("Unstable arm isolation")
    broad = summary["metrics"]["cpu_ns"]
    interval = broad["interval"]
    lo, hi = interval["ci_low_percent"], interval["ci_high_percent"]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (lo, hi)) or lo > hi or interval["confidence_achieved"] < 0.90:
        raise ValueError("Invalid broad interval")
    order = {}
    for name in ORDERS:
        values = [run["metrics"]["cpu_ns"]["order_medians_percent"][name] for run in summary["runs"]]
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise ValueError("Invalid order medians")
        from statistics import median
        order[name] = median(values)
    return plan, summary, interval, order


def evaluate(root, calibration_only=False):
    a, aa, interval, order = load_phase(root, "aa")
    calibration_pass = (aa["metrics"]["cpu_ns"]["precision"]["margin_decisions"]["3"] == "within_margin"
                        and interval["ci_low_percent"] >= -3 and interval["ci_high_percent"] <= 3
                        and all(abs(v) <= 3 for v in order.values()))
    result = {"dataset": a["dataset"], "primary_endpoint": "cpu_ns", "scope": "warmed crafting crossover",
              "calibration_interval": interval, "calibration_order_medians_percent": order,
              "calibration_pass": calibration_pass, "decision": "calibration_failed"}
    if not calibration_pass:
        return result
    result["decision"] = "calibration_passed"
    if calibration_only:
        return result
    b, ab, treatment, treatment_order = load_phase(root, "ab")
    ignore = {"candidate_mode", "capacity"}
    if {k: v for k, v in a.items() if k not in ignore} != {k: v for k, v in b.items() if k not in ignore}:
        raise ValueError("Calibration and treatment plan mismatch")
    if {r["datapack_sha256"] for r in aa["runs"]} != {r["datapack_sha256"] for r in ab["runs"]}:
        raise ValueError("Calibration and treatment datapack mismatch")
    limit = LIMITS[a["dataset"]]
    result.update(candidate_lookup="adaptive-hashed", capacity=16, treatment_interval=treatment,
                  treatment_order_medians_percent=treatment_order,
                  treatment_order_intervals=ab["metrics"]["cpu_ns"]["order_intervals"],
                  treatment_order_difference=ab["metrics"]["cpu_ns"]["order_difference_interval"],
                  upper_limit_percent=limit, supplementary_metrics=ab["metrics"],
                  decision=("passes" if treatment["ci_high_percent"] <= limit and all(v <= limit for v in treatment_order.values()) else "not_qualified"))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--calibration-only", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.root, args.calibration_only)
    name = "calibration-decision.json" if args.calibration_only else "linked-release-decision.json"
    (args.root / name).write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if result["decision"] != ("calibration_passed" if args.calibration_only else "passes"):
        raise SystemExit("Warmed performance gate not qualified")


if __name__ == "__main__":
    main()

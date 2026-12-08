#!/usr/bin/env python3
"""Descriptive A/A aggregation pilot; not a confirmatory release gate."""
import argparse
import json
from pathlib import Path
from statistics import median


PILOT_II_SIZES = {"ordinary": (8, 16), "mixed": (4,),
                  "remainders": (1, 4), "table9": (8, 16)}


def protocol_settings(workload, pilot):
    if pilot == 1:
        return (1, 4), 16
    if pilot == 2:
        return PILOT_II_SIZES[workload], 64
    raise ValueError("Unknown calibration pilot")


def describe_warmup_stability(rows, transactions):
    """Consecutive equal-exposure quarters; report rather than exclude drift."""
    warmup = [r for r in rows if r["batch"] < 0]
    measured = [r for r in rows if r["batch"] >= 0]
    groups = [warmup[i * len(warmup) // 4:(i + 1) * len(warmup) // 4]
              for i in range(4)]
    def describe(group):
        good = [r for r in group if r["quality_pass"]]
        return {"scheduled_pairs": len(group), "accepted_pairs": len(good),
                "scheduled_transactions_per_arm": len(group) * transactions,
                "accepted_transactions_per_arm": len(good) * transactions,
                "cpu_ns_per_transaction": {
                    arm: median(r[arm]["cpu_ns"] / transactions for r in good) if good else None
                    for arm in ("baseline", "candidate")},
                "menu_cpu_ns_per_transaction": {
                    arm: median(r[arm]["menu_cpu_ns"] / transactions for r in good) if good else None
                    for arm in ("baseline", "candidate")}}
    quarters = [describe(group) for group in groups]
    first_measurement = describe(measured[:len(measured) // 2])
    last_measurement = describe(measured[len(measured) // 2:])
    def change(a, b, metric):
        return {arm: (100 * (b[metric][arm] / a[metric][arm] - 1)
                      if a[metric][arm] is not None and a[metric][arm] > 0
                      and b[metric][arm] is not None else None)
                for arm in ("baseline", "candidate")}
    comparisons = {
        name: {metric: change(a, b, metric) for metric in
               ("cpu_ns_per_transaction", "menu_cpu_ns_per_transaction")}
        for name, a, b in (
            ("warmup_q3_to_q4", quarters[2], quarters[3]),
            ("warmup_q4_to_early_measurement", quarters[3], first_measurement),
            ("early_to_late_measurement", first_measurement, last_measurement))}
    return {"quarters": quarters, "early_measurement": first_measurement,
            "late_measurement": last_measurement, "changes_percent": comparisons}


def describe_cpu(rows, transactions):
    """Describe existing CPU counters without changing qualification or selection.

    Menu timing has a slightly wider instrumentation boundary than the broad
    transaction clock. The difference is an approximate residual, not an
    exclusive profile of non-menu work.
    """
    warmup = [r for r in rows if r["batch"] < 0]
    measured = [r for r in rows if r["batch"] >= 0]
    phases = {"early_warmup": warmup[:len(warmup) // 2],
              "late_warmup": warmup[len(warmup) // 2:],
              "measured": measured}
    phase_stats = {}
    for name, phase in phases.items():
        good = [r for r in phase if r["quality_pass"]]
        samples = [r[arm] for r in good for arm in ("baseline", "candidate")]
        phase_stats[name] = {
            "scheduled": len(phase), "accepted": len(good),
            "cpu_ns_per_transaction": median(s["cpu_ns"] / transactions for s in samples) if samples else None,
            "menu_cpu_ns_per_transaction": median(s["menu_cpu_ns"] / transactions for s in samples) if samples else None,
        }
    good = [r for r in measured if r["quality_pass"]]
    metrics = {}
    getters = {"broad_cpu": lambda s: s["cpu_ns"],
               "menu_cpu": lambda s: s["menu_cpu_ns"],
               "approximate_non_menu_cpu": lambda s: s["cpu_ns"] - s["menu_cpu_ns"],
               "wall": lambda s: s["wall_ns"],
               "menu_allocation": lambda s: s["menu_allocated_bytes"]}
    for name, get in getters.items():
        # Do not silently drop nonpositive residuals or denominators.
        valid = all(get(r[arm]) > 0 for r in good for arm in ("baseline", "candidate"))
        effects = {k: [100 * (get(r["candidate"]) / get(r["baseline"]) - 1)
                       for r in good if r["candidate_first"] == order] if valid else []
                   for k, order in (("baseline_first", False), ("candidate_first", True))}
        flat = effects["baseline_first"] + effects["candidate_first"]
        metrics[name] = {"defined": bool(flat), "effects_percent": effects,
                         "median_percent": median(flat) if flat else None,
                         "median_absolute_percent": median(map(abs, flat)) if flat else None,
                         "order_medians_percent": {k: median(v) if v else None for k, v in effects.items()}}
    shares = [100 * r[a]["menu_cpu_ns"] / r[a]["cpu_ns"] for r in good
              for a in ("baseline", "candidate")]
    return {"phases": phase_stats, "metrics": metrics,
            "median_menu_cpu_share_percent": median(shares) if shares else None,
            "warmup_stability": describe_warmup_stability(rows, transactions)}


def summarize(root, workload, path, pilot=1):
    window_sizes, warmup_transactions = protocol_settings(workload, pilot)
    units = {"ordinary": (16, 18), "mixed": (72, 15),
             "remainders": (8, 72), "table9": (64, 10)}
    runs = []
    for file in sorted(root.glob("*/windows.jsonl")):
        meta = json.loads(file.with_name("run.json").read_text())
        if (meta.get("paired_workload") != workload or
                meta.get("packet_only_batching") != (path == "packet-only") or
                meta.get("paired_batching") != "off" or meta.get("trace_workload") or
                meta.get("paired_inventory_tracking") is not True or
                meta.get("dataset") != "vanilla"):
            raise ValueError("Calibration manifest mismatch")
        n = meta["paired_window_transactions"]
        if n not in window_sizes or meta["warmup"] != warmup_transactions // n or meta["trials"] != 8:
            raise ValueError("Unexpected calibration exposure")
        rows = [json.loads(line) for line in file.read_text().splitlines()]
        if [r["batch"] for r in rows] != list(range(-(warmup_transactions // n), 8)):
            raise ValueError("Incomplete calibration windows")
        first = rows[warmup_transactions // n]["candidate_first"]
        audit = json.loads(file.with_name("arm-audit.json").read_text())
        if audit["after_warmup"] != audit["after_measurement"]:
            raise ValueError("Unstable arm audit")
        for row in rows:
            if row["candidate_first"] != ((row["batch"] % 2 == 0) == first):
                raise ValueError("Unexpected order")
            a, b = row["baseline"], row["candidate"]
            for sample in (a, b):
                if (sample["transactions"], sample["crafts"], sample["menu_clicks"]) != (
                        n, n * units[workload][0], n * units[workload][1]):
                    raise ValueError("Unequal work")
                if sample["batching"] or sample["mode"] != "adaptive-hashed" or sample["capacity"] != 16:
                    raise ValueError("Not hash16 A/A")
            if any(a[k] != b[k] for k in ("lookup_calls", "result_updates")):
                raise ValueError("A/A operation mismatch")
        good = [r for r in rows if r["batch"] >= 0 and r["quality_pass"]]
        effects = {name: [100 * (r["candidate"]["cpu_ns"] / r["baseline"]["cpu_ns"] - 1)
                         for r in good if r["candidate_first"] == order]
                   for name, order in (("baseline_first", False), ("candidate_first", True))}
        flat = effects["baseline_first"] + effects["candidate_first"]
        runs.append({"session": file.parent.name, "transactions": n, "candidate_first": first,
                     "accepted": len(good), "rejected": 8 - len(good),
                     "order_counts": {k: len(v) for k, v in effects.items()},
                     "effects_percent": effects,
                     "order_medians_percent": {k: median(v) if v else None for k, v in effects.items()},
                     "median_percent": median(flat) if flat else None,
                     "median_absolute_percent": median(map(abs, flat)) if flat else None,
                     "median_arm_cpu_ns": median([r[arm]["cpu_ns"] for r in good for arm in ("baseline", "candidate")]) if good else None,
                     "median_arm_wall_ns": median([r[arm]["wall_ns"] for r in good for arm in ("baseline", "candidate")]) if good else None,
                     "cpu_diagnostics": describe_cpu(rows, n)})
    expected_runs = {(n, order) for n in window_sizes for order in (False, True)}
    if len(runs) != len(expected_runs) or {(r["transactions"], r["candidate_first"]) for r in runs} != expected_runs:
        raise ValueError("Missing balanced independent JVMs")
    sizes = {}
    for n in window_sizes:
        subset = [r for r in runs if r["transactions"] == n]
        adequate = all(min(r["order_counts"].values()) >= 3 for r in subset)
        orders = {k: median(r["order_medians_percent"][k] for r in subset) if adequate else None
                  for k in ("baseline_first", "candidate_first")}
        sizes[str(n)] = {"adequate_host_pairs": adequate,
                         "accepted": sum(r["accepted"] for r in subset),
                         "median_of_jvm_medians_percent": median(r["median_percent"] for r in subset) if adequate else None,
                         "median_absolute_percent": median(r["median_absolute_percent"] for r in subset) if adequate else None,
                         "order_medians_percent": orders,
                         "screen_within_3_percent": adequate and all(abs(v) <= 3 for v in orders.values()) and
                             abs(median(r["median_percent"] for r in subset)) <= 3}
    return {"protocol": f"batching-aa-aggregation-pilot-v{pilot}", "diagnostic_only": True,
            "warmup_transactions_per_arm": warmup_transactions,
            "workload": workload, "registry": path, "sizes": sizes, "runs": runs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--workload", choices=("ordinary", "mixed", "remainders", "table9"), required=True)
    parser.add_argument("--path", choices=("stock", "packet-only"), required=True)
    parser.add_argument("--pilot", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    print(json.dumps(summarize(args.root, args.workload, args.path, args.pilot), indent=2))


if __name__ == "__main__":
    main()

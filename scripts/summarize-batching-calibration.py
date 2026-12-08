#!/usr/bin/env python3
"""Descriptive A/A aggregation pilot; not a confirmatory release gate."""
import argparse
import json
from pathlib import Path
from statistics import median


def summarize(root, workload, path):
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
        if n not in (1, 4) or meta["warmup"] != 16 // n or meta["trials"] != 8:
            raise ValueError("Unexpected calibration exposure")
        rows = [json.loads(line) for line in file.read_text().splitlines()]
        if [r["batch"] for r in rows] != list(range(-16 // n, 8)):
            raise ValueError("Incomplete calibration windows")
        first = rows[16 // n]["candidate_first"]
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
                     "median_arm_wall_ns": median([r[arm]["wall_ns"] for r in good for arm in ("baseline", "candidate")]) if good else None})
    if len(runs) != 4 or {(r["transactions"], r["candidate_first"]) for r in runs} != {(1, False), (1, True), (4, False), (4, True)}:
        raise ValueError("Missing balanced independent JVMs")
    sizes = {}
    for n in (1, 4):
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
    return {"protocol": "batching-aa-aggregation-pilot-v1", "diagnostic_only": True,
            "workload": workload, "registry": path, "sizes": sizes, "runs": runs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--workload", choices=("ordinary", "mixed", "remainders", "table9"), required=True)
    parser.add_argument("--path", choices=("stock", "packet-only"), required=True)
    args = parser.parse_args()
    print(json.dumps(summarize(args.root, args.workload, args.path), indent=2))


if __name__ == "__main__":
    main()

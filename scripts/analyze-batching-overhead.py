#!/usr/bin/env python3
"""Diagnostic decomposition of the frozen R-007 v2 measurement windows.

No new measurements, gate changes, or release promotion. The broad clock and
menu clock are different instruments; subtraction is only an approximate
non-menu residual, not a direct measurement of an individual hook.
"""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("recover-batching-confirmatory.py"))
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)
c = recovery.c

CASES = (
    ("vanilla-ordinary-packet-only", "aa"),
    ("same-slots-ordinary-packet-only", "aa"),
    ("same-slots-ordinary-packet-only", "ab"),
    ("same-slots-ordinary-stock", "aa"),
    ("same-slots-ordinary-stock", "ab"),
    ("vanilla-table9-packet-only", "aa"),
    ("vanilla-table9-packet-only", "ab"),
)


def pair_metrics(row):
    a, b = row["baseline"], row["candidate"]
    total = a["cpu_ns"]
    tx = a["transactions"]
    clicks = a["menu_clicks"]
    c.require(total > 0 and tx > 0 and clicks > 0, "Invalid denominator")
    c.require(b["transactions"] == tx and b["menu_clicks"] == clicks, "Work changed")
    c.require(all(x["cpu_ns"] >= x["menu_cpu_ns"] > 0 for x in (a, b)),
              "Incompatible clocks for residual diagnostic")
    dm = b["menu_cpu_ns"] - a["menu_cpu_ns"]
    dr = (b["cpu_ns"] - b["menu_cpu_ns"]) - (total - a["menu_cpu_ns"])
    return {
        "broad_percent": 100 * (b["cpu_ns"] - total) / total,
        "menu_percent": 100 * dm / a["menu_cpu_ns"],
        "menu_contribution_pp": 100 * dm / total,
        "residual_contribution_pp": 100 * dr / total,
        "baseline_menu_share_percent": 100 * a["menu_cpu_ns"] / total,
        "broad_delta_us_per_transaction": (b["cpu_ns"] - total) / tx / 1000,
        "menu_delta_us_per_click": dm / clicks / 1000,
        "menu_delta_us_per_transaction": dm / tx / 1000,
        "residual_delta_us_per_transaction": dr / tx / 1000,
        "wall_percent": 100 * (b["wall_ns"] / a["wall_ns"] - 1),
        "full_snapshot_delta_per_transaction": (b["full_content_updates"] - a["full_content_updates"]) / tx,
        "direct_result_packet_delta_per_transaction": (b["result_updates"] - a["result_updates"]) / tx,
        "lookup_delta_per_transaction": (b["lookup_calls"] - a["lookup_calls"]) / tx,
        "menu_allocation_delta_bytes_per_click": (b["menu_allocated_bytes"] - a["menu_allocated_bytes"]) / clicks,
    }


def by_order(rows):
    groups = [[pair_metrics(row) for row in rows if row["candidate_first"] is order]
              for order in (False, True)]
    c.require(all(groups), "Missing selected execution order")
    names = list(groups[0][0])
    return {k: {"overall": median([x[k] for g in groups for x in g]),
                "baseline_first": median([x[k] for x in groups[0]]),
                "candidate_first": median([x[k] for x in groups[1]]),
                "order_contrast": median([x[k] for x in groups[1]]) - median([x[k] for x in groups[0]])}
            for k in names}


def timing_halves(rows):
    # Descriptive drift diagnostic using all accepted measured rows, not a
    # replacement selection rule. Preserve counts and each order separately.
    result = {}
    for half, lo, hi in (("early", 0, 16), ("late", 16, 32)):
        result[half] = {}
        for order in (False, True):
            subset = [r for r in rows if lo <= r["batch"] < hi and r["quality_pass"]
                      and r["candidate_first"] is order]
            name = "candidate_first" if order else "baseline_first"
            result[half][name] = {"accepted": len(subset), "arms": {}}
            for arm in ("baseline", "candidate"):
                result[half][name]["arms"][arm] = {
                    m: median([r[arm][m] / r[arm]["transactions"] for r in subset]) if subset else None
                    for m in ("cpu_ns", "menu_cpu_ns", "wall_ns")}
    return result


def summarize_diagnostics(runs):
    c.require(len(runs) == c.BLOCKS, "Incomplete diagnostic JVM group")
    result = {}
    for metric in runs[0]["selected_metrics"]:
        result[metric] = {}
        for label in ("overall", "baseline_first", "candidate_first", "order_contrast"):
            values = [r["selected_metrics"][metric][label] for r in runs]
            interval = c.interval(values)
            result[metric][label] = {"median": interval["median_percent"],
                                     "low": interval["ci_low_percent"],
                                     "high": interval["ci_high_percent"],
                                     "confidence_achieved": interval["confidence_achieved"],
                                     "independent_jvms": len(values)}
    return result


def run(repo, root, output):
    c.require(repo == "Recrafted-MC/fast-recipes", "Unexpected repository")
    source, jobs, inventory = recovery.source_snapshot(repo)
    c.require(source["status"] == "completed", "Source run not complete")
    names = {"batching-confirmatory-calibration"}
    for cell, phase in CASES:
        names.update(f"batching-confirmatory-{phase}-{cell}-{i}" for i in range(c.BLOCKS))
    c.require(names <= inventory.keys(), "Missing source artifact in fixed diagnostic matrix")
    recovery.download_evidence(root, repo, {name: inventory[name] for name in names})
    original = json.loads((root / "batching-confirmatory-calibration/calibration.json").read_text())
    c.require(original["protocol"] == c.PROTOCOL, "Wrong calibration protocol")
    aa = original["calibration"]
    report = {"source_run": recovery.SOURCE_RUN, "source_head": recovery.SOURCE_HEAD,
              "protocol": c.PROTOCOL, "diagnostic_only": True, "release_promoted": False,
              "limitations": "Menu CPU uses a different instrument from broad CPU; residual is approximate. "
                             "Order contrasts and diagnostic intervals are descriptive and cellwise.",
              "cases": {}}
    for cell, phase in CASES:
        gate = c.digest(aa[cell]) if phase == "ab" else ""
        c.require(phase == "aa" or aa[cell]["pass"], "Treatment not authorized")
        runs, validated = [], []
        for i in range(c.BLOCKS):
            folder = root / f"batching-confirmatory-{phase}-{cell}-{i}"
            item = c.collect(folder, cell, phase, i, gate)
            previous = aa[cell]["runs"][i]
            if phase == "aa":
                c.require(item == previous, "Original calibration run changed")
            else:
                c.require(item["manifest"]["input_sha256"] == previous["manifest"]["input_sha256"]
                          and item["manifest"]["fixture"] == previous["manifest"]["fixture"],
                          "Treatment differs from authorized inputs")
            validated.append(item)
            raw = next(folder.rglob("windows.jsonl"))
            rows = [json.loads(line) for line in raw.read_text().splitlines()]
            selected = c.selected_rows(rows)
            c.require([r["batch"] for r in selected] == item["selected_batches"], "Selection changed")
            runs.append({"block": i, "manifest": item["manifest"],
                         "accepted_pairs": item["accepted_pairs"],
                         "selected_batches": item["selected_batches"],
                         "selected_metrics": by_order(selected),
                         "timing_halves_all_accepted": timing_halves(rows)})
        result = c.summarize_runs(validated, phase)
        diagnostics = summarize_diagnostics(runs)
        report["cases"][f"{phase}:{cell}"] = {
            "original_gate_pass": result["pass"], "accepted_pairs": result["accepted_pairs"],
            "selected_pairs": result["selected_pairs"], "diagnostics": diagnostics, "runs": runs}
        print(json.dumps({"case": f"{phase}:{cell}", "original_gate_pass": result["pass"],
                          "accepted": result["accepted_pairs"], "diagnostics": diagnostics}), flush=True)
    c.save(output, report)
    print(f"Analyzed {len(CASES)} groups, {len(CASES) * c.BLOCKS} independent JVM archives; diagnostic only.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.repo, args.root, args.output)

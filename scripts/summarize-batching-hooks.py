#!/usr/bin/env python3
"""Validate deterministic hook counters; timed samples are diagnostic only."""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median

spec = importlib.util.spec_from_file_location("confirm", Path(__file__).with_name("batching-confirmatory.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
CASES = ("same-slots-ordinary-packet-only", "vanilla-table9-packet-only",
         "vanilla-table9-stock", "vanilla-mixed-packet-only")
HOOKS = ("take", "vanilla_take", "supports", "defer", "preview", "direct_send",
         "flush", "flush_preview", "flush_send")


def check_hooks(sample, mode, spec):
    b = sample["batch_hooks"]
    c.require(b["mode"] == mode and set(b["hooks"]) == set(HOOKS), "Wrong diagnostic mode/hooks")
    for hook in b["hooks"].values():
        n, inc, exc = (hook[k] for k in ("calls", "inclusive_cpu_ns", "exclusive_cpu_ns"))
        c.require(all(type(v) is int and v >= 0 for v in (n, inc, exc)) and exc <= inc,
                  "Invalid hook counts or clocks")
        c.require((n > 0 or inc == exc == 0) and (mode == "timed" or inc == exc == 0),
                  "Invalid timing mode")
    n = {k: v["calls"] for k, v in b["hooks"].items()}
    scopes, deferred = b["scopes"], b["deferred"]
    buffered = n["preview"] - n["direct_send"]
    c.require(n["take"] == n["vanilla_take"] and n["take"] >= n["supports"] >= scopes >= 0,
              "Unbalanced result taking")
    c.require(n["defer"] > 0 and n["preview"] > 0 and n["defer"] >= deferred >= 0,
              "Missing grid/preview hooks")
    c.require(n["flush"] >= scopes and n["flush_preview"] >= n["flush"] and
              buffered >= n["flush_send"] >= 0 and b["max_depth"] > 0, "Unbalanced scope/preview")
    active = sample["batching"] and spec["workload"] != "ordinary"
    if not active:
        c.require(scopes == deferred == buffered == n["flush_send"] == 0, "Inactive arm created batching work")
    elif spec["registry"] == "packet-only":
        c.require(scopes > 0 and deferred == 0 and buffered > 0 and n["flush_send"] > 0,
                  "Packet-only path not exercised")
    else:
        c.require(scopes > 0 and deferred > 0 and buffered == n["flush_send"] == 0,
                  "Stock path not exercised")
    return {"scopes": scopes, "deferred": deferred, "buffered": buffered,
            "hook_sends": n["direct_send"] + n["flush_send"], **{k: n[k] for k in HOOKS}}


def summarize(root, cell, order):
    spec = c.settings(cell)
    spec = {**spec, "transactions": 2, "crafts": 2 * c.SPECS[spec["workload"]][2],
            "clicks": 2 * c.SPECS[spec["workload"]][3]}
    result = {}
    for file in sorted(root.rglob("windows.jsonl")):
        meta = json.loads(file.with_name("run.json").read_text())
        mode = meta.get("batch_hook_diagnostic")
        c.require(mode in ("counts", "timed") and mode not in result, "Missing/duplicate diagnostic mode")
        expected = {"dataset": spec["dataset"], "paired_workload": spec["workload"],
                    "packet_only_batching": spec["registry"] == "packet-only",
                    "paired_batching": "on", "paired_transactions": "adaptive-hashed",
                    "cache_entries": 16, "lookup": "off", "paired_window_transactions": 2,
                    "warmup": 4, "trials": 4, "isolated_benchmark_world": True,
                    "paired_inventory_tracking": True}
        c.require(all(meta.get(k) == v for k, v in expected.items()), "Wrong diagnostic manifest")
        audit = json.loads(file.with_name("arm-audit.json").read_text())
        c.audit_valid(audit)
        world = {"world": c.WORLD, "player": c.SURVIVAL}
        c.require(json.loads(file.with_name("world-isolation.json").read_text()) ==
                  {"before": world, "after": world}, "Wrong diagnostic world")
        rows = [json.loads(l) for l in file.read_text().splitlines()]
        c.require([r["batch"] for r in rows] == list(range(-4, 4)), "Incomplete diagnostic schedule")
        measured = []
        block = 0 if order == "ab" else 1
        for row in rows:
            # Reuse all original functional/quality validation, excluding only
            # the explicit instrumented-sample rejection for qualification.
            clean = {**row, **{arm: {k:v for k,v in row[arm].items() if k != "batch_hooks"}
                               for arm in ("baseline", "candidate")}}
            c.check_row(clean, spec, "ab", block)
            counts = {arm: check_hooks(row[arm], mode, spec) for arm in ("baseline", "candidate")}
            if row["batch"] >= 0:
                measured.append({"batch": row["batch"], "candidate_first": row["candidate_first"],
                                 "quality_pass": row["quality_pass"], "counts": counts,
                                 "arms": {arm: {k: row[arm][k] for k in ("cpu_ns", "menu_cpu_ns", "menu_clicks",
                                             "lookup_calls", "result_updates", "batch_hooks")}
                                          for arm in ("baseline", "candidate")}})
        result[mode] = {"session": file.parent.name, "accepted_pairs": sum(r["quality_pass"] for r in measured),
                        "measured": measured,
                        "median_counts_per_transaction": {arm: {k: median([r["counts"][arm][k]/2 for r in measured])
                             for k in measured[0]["counts"][arm]} for arm in ("baseline", "candidate")},
                        "median_exclusive_cpu_ns_per_call": {arm: {hook: median([
                            r["arms"][arm]["batch_hooks"]["hooks"][hook]["exclusive_cpu_ns"] /
                            r["arms"][arm]["batch_hooks"]["hooks"][hook]["calls"]
                            for r in measured if r["arms"][arm]["batch_hooks"]["hooks"][hook]["calls"] > 0])
                            if any(r["arms"][arm]["batch_hooks"]["hooks"][hook]["calls"] > 0 for r in measured)
                            else None for hook in HOOKS} for arm in ("baseline", "candidate")}}
    c.require(set(result) == {"counts", "timed"}, "Missing diagnostic JVM")
    c.require(result["counts"]["session"] != result["timed"]["session"], "Reused diagnostic JVM")
    # Counts should be unaffected by enabling per-hook clocks. Compare all
    # measured arm medians, not clock magnitudes or host CPU quality.
    c.require(result["counts"]["median_counts_per_transaction"] ==
              result["timed"]["median_counts_per_transaction"], "Clock instrumentation changed hook counts")
    return {"cell": cell, "initial_order": order, "diagnostic_only": True, "runs": result}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("cell", choices=CASES)
    p.add_argument("order", choices=("ab", "ba"))
    p.add_argument("output", type=Path)
    args = p.parse_args()
    summary = summarize(args.root, args.cell, args.order)
    c.save(args.output, summary)
    print(json.dumps({k:v for k,v in summary.items() if k != "runs"}))
    for mode, run in summary["runs"].items():
        print(json.dumps({"mode": mode, "accepted_pairs": run["accepted_pairs"],
                          "counts_per_transaction": run["median_counts_per_transaction"],
                          "exclusive_ns_per_call": run["median_exclusive_cpu_ns_per_call"]}))

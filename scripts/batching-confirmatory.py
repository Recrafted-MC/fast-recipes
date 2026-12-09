#!/usr/bin/env python3
"""Fixed R-007 confirmatory protocol. No automatic release promotion."""
import argparse
from hashlib import sha256
import json
from math import comb, isfinite
from pathlib import Path
from statistics import median

PROTOCOL = "batching-confirmatory-v2-isolated-world"
WORLD = {"spawn_mobs": False, "spawn_phantoms": False, "advance_time": False,
         "advance_weather": False, "difficulty": "peaceful", "day_ticks": 6000}
SURVIVAL = {"health": 20.0, "respawns": 0}
VALIDATION = (("vanilla-ordinary-stock", 0), ("vanilla-ordinary-packet-only", 1),
              ("same-slots-ordinary-stock", 1), ("same-slots-ordinary-packet-only", 0),
              ("vanilla-remainders-packet-only", 0), ("vanilla-table9-stock", 1),
              ("same-slots-mixed-packet-only", 0))
SPECS = {"ordinary": (16, 128, 16, 18), "mixed": (4, 128, 72, 15),
         "remainders": (1, 64, 8, 72), "table9": (8, 128, 64, 10)}
CELLS = {f"{dataset}-{workload}-{registry}": (dataset, workload, registry)
         for dataset in ("vanilla", "same-slots")
         for workload in SPECS if dataset == "vanilla" or workload in ("ordinary", "mixed")
         for registry in ("stock", "packet-only")}
BLOCKS = 12
TRIALS = 32
SELECTED_PER_ORDER = 8
ORDERS = ("baseline_first", "candidate_first")
METRICS = ("cpu_ns", "menu_cpu_ns", "menu_allocated_bytes", "wall_ns",
           "lookup_calls", "result_updates", "full_content_updates")
# Fixed, balanced, nonalternating initial order; same schedule for A/A and A/B.
INITIAL = (False, True, True, False, True, False, False, True, False, True, True, False)


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def matrix(cells=None, gates=None):
    if cells is None:
        cells = CELLS
    return {"include": [{"cell": cell, "block": block, "gate": gates[cell] if gates else ""}
                        for cell in cells for block in range(BLOCKS)]}


def validation_matrix():
    return {"include": [{"cell": cell, "block": block} for cell, block in VALIDATION]}


def settings(cell):
    dataset, workload, registry = CELLS[cell]
    n, warm, crafts, clicks = SPECS[workload]
    return {"dataset": dataset, "workload": workload, "registry": registry,
            "transactions": n, "warmup_transactions": warm, "warmup_pairs": warm // n,
            "crafts": n * crafts, "clicks": n * clicks}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def interval(values, confidence=0.90):
    """Exact two-sided sign-test/order-statistic interval for a population median.

    One independent runner/JVM median is one observation, not one window.
    Pick the narrowest symmetric order-statistic interval with >= target coverage.
    Ties can make coverage conservative.
    """
    v = sorted(values)
    require(len(v) == BLOCKS and all(isfinite(x) for x in v), "Incomplete independent blocks")
    n = len(v)
    feasible = [(k, 1 - 2 * sum(comb(n, j) for j in range(k)) / 2**n)
                for k in range(1, n // 2 + 1)]
    k, coverage = max((k, c) for k, c in feasible if c >= confidence)
    return {"median_percent": median(v), "ci_low_percent": v[k-1],
            "ci_high_percent": v[n-k], "confidence_achieved": coverage,
            "independent_jvms": n, "lower_rank": k, "upper_rank": n-k+1}


def audit_valid(audit):
    require(set(audit) == {"after_warmup", "after_measurement"} and
            audit["after_warmup"] == audit["after_measurement"], "Unstable arm isolation")
    state = audit["after_warmup"]
    arms = state["arms"]
    require(state["production_lookup_absent"] is True and len(arms) == 2,
            "Production lookup not absent or missing arms")
    for i, arm in enumerate(arms):
        require(all(arm.get(k) == v for k, v in {"arm": i, "mode": "adaptive-hashed",
                "capacity": 16, "lookup_present": True, "hashed_storage": True}.items()),
                "Wrong audit arm")
    require(all(isinstance(a.get("lookup_identity"), int) for a in arms) and
            arms[0]["lookup_identity"] != arms[1]["lookup_identity"], "Shared lookup instance")


def check_row(row, spec, phase, block, *, lifecycle=False, reuse=False):
    require(row["candidate_first"] == ((row["batch"] % 2 == 0) == INITIAL[block]), "Wrong arm order")
    a, b = row["baseline"], row["candidate"]
    for i, sample in enumerate((a, b)):
        require("batch_hooks" not in sample, "Instrumented hook sample cannot qualify")
        require(("retain_entry" in sample) == lifecycle, "Wrong lifecycle protocol")
        if lifecycle:
            require(sample["retain_entry"] is (phase == "ab" and i == 1), "Wrong lifecycle selection")
        require(("reuse_scope" in sample) == reuse and ("idle_scope" in sample) == reuse, "Wrong reuse protocol")
        if reuse:
            require(sample["reuse_scope"] is (phase == "ab" and i == 1), "Wrong reuse selection")
            require(sample["idle_scope"] is (sample["reuse_scope"] and spec["workload"] != "ordinary"),
                    "Wrong cleared idle-scope audit")
        enabled = lifecycle or reuse or (phase == "ab" and i == 1)
        require(all(sample.get(k) == v for k, v in {
            "arm": i, "mode": "adaptive-hashed", "capacity": 16, "batching": enabled,
            "transactions": spec["transactions"], "crafts": spec["crafts"],
            "menu_clicks": spec["clicks"], "max_wait_fraction": 0.25,
            "clock": "linux_schedstat_ns", "cgroup_throttled": 0}.items()), "Invalid arm measurement")
        require(all(isinstance(sample[k], (int, float)) and isfinite(sample[k]) and sample[k] > 0
                    for k in ("cpu_ns", "wall_ns", "menu_cpu_ns", "lookup_calls", "result_updates")),
                "Nonpositive measurement")
        require(all(isinstance(sample[k], (int, float)) and isfinite(sample[k]) and sample[k] >= 0
                    for k in ("menu_allocated_bytes", "full_content_updates")), "Invalid counter")
        require(sample.get("survival_before") == SURVIVAL and sample.get("survival_after") == SURVIVAL,
                "Missing or failed player survival evidence")
        busy = sample["smt_sibling_cpu_busy_percent"]
        if sample["quality_pass"]:
            require(busy is not None and isfinite(busy) and busy <= 15 and
                    sample["runqueue_wait_fraction"] <= .25 and sample["throttling_observed"] is True,
                    "Accepted arm violates quality threshold")
        # This field is cached registry compatibility, not active work.
        # Disabled take/defer/sendPreview paths check batching independently.
        capability = sample["recomputations"]
        require(type(capability) is bool, "Invalid registry capability flag")
        if lifecycle or reuse:
            require(capability is (spec["registry"] == "stock" and spec["workload"] != "ordinary"),
                    "Wrong lifecycle registry capability")
        elif phase == "aa" or spec["registry"] == "packet-only":
            require(capability is False, "Unexpected cached registry capability")
        elif enabled and spec["workload"] != "ordinary":
            require(capability is True, "Wrong batching path")
    require(a["pid"] == b["pid"] and a["tid"] == b["tid"], "Not same JVM/thread pair")
    require(row["quality_pass"] == (a["quality_pass"] and b["quality_pass"]), "Inconsistent quality flag")
    ordinary = spec["workload"] == "ordinary"
    if lifecycle or reuse or phase == "aa" or ordinary:
        require(a["lookup_calls"] == b["lookup_calls"] and a["result_updates"] == b["result_updates"],
                "Identical operation counts changed")
    else:
        require((b["lookup_calls"] == a["lookup_calls"] if spec["registry"] == "packet-only"
                 else b["lookup_calls"] < a["lookup_calls"]), "Lookup count gate failed")
        require(b["result_updates"] < a["result_updates"], "Packet reduction missing")
        if spec["workload"] in ("mixed", "table9"):
            require(2 * b["result_updates"] <= a["result_updates"], "Sustained packet reduction below 50%")


def selected_rows(rows):
    selected = []
    for order in (False, True):
        group = [r for r in rows if r["batch"] >= 0 and r["quality_pass"]
                 and r["candidate_first"] == order][:SELECTED_PER_ORDER]
        require(len(group) == SELECTED_PER_ORDER, "Insufficient balanced quality-passing pairs")
        selected += group
    return selected


def collect(root, cell, phase, block, gate, require_marker=True):
    spec = settings(cell)
    require(phase in ("aa", "ab") and block in range(BLOCKS), "Invalid phase/block")
    require((phase == "aa" and gate == "") or
            (phase == "ab" and len(gate) == 64 and all(c in "0123456789abcdef" for c in gate)),
            "Missing calibration gate")
    files = list(root.rglob("windows.jsonl"))
    require(len(files) == 1, "Expected exactly one JVM archive")
    file = files[0]
    meta = json.loads(file.with_name("run.json").read_text())
    expected = {"dataset": spec["dataset"], "paired_workload": spec["workload"],
                "packet_only_batching": spec["registry"] == "packet-only",
                "paired_batching": "off" if phase == "aa" else "on",
                "paired_window_transactions": spec["transactions"], "warmup": spec["warmup_pairs"],
                "trials": TRIALS, "lookup": "off", "cache_entries": 16,
                "paired_transactions": "adaptive-hashed", "paired_inventory_tracking": True,
                "trace_workload": False, "batch_crafting": False, "mixed_shift_count": 64,
                "isolated_benchmark_world": True,
                "table_menu": spec["workload"] == "table9", "profiled": False,
                "natural_gc": False, "isolated_transactions": False}
    require(all(meta.get(k) == v for k, v in expected.items()), "Manifest mismatch")
    require(meta.get("batch_hook_diagnostic") is None, "Instrumented hook diagnostic cannot qualify")
    require(meta.get("batch_lifecycle_experiment") is None, "Lifecycle experiment cannot qualify original protocol")
    require(meta.get("batch_reuse_experiment") is None, "Reuse experiment cannot qualify original protocol")
    require((meta["datapack_sha256"] is not None) == (spec["dataset"] == "same-slots") and
            (meta["fabric_fixture_recipe_sha256"] is not None) == (spec["registry"] == "packet-only"),
            "Fixture hash missing or unexpected")
    q = meta["quiet_core_gate"]
    affinity = meta["observed_transaction_affinity"]
    require(q["quiet"] and q["consecutive_quiet_samples"] >= 10 and
            q["max_busy_percent"] == 10 and q["max_cpu_pressure_some_avg10"] == 5 and
            len(q["siblings"]) == 2 and q["cpu"] == meta["transaction_quality_cpu"] and
            affinity["server_thread"] == [q["cpu"]] and len(affinity["jvm_leader"]) >= 2 and
            not set(affinity["jvm_leader"]) & set(q["siblings"]), "Host topology/quiet gate mismatch")
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    require([r["batch"] for r in rows] == list(range(-spec["warmup_pairs"], TRIALS)),
            "Incomplete scheduled pairs")
    for row in rows:
        check_row(row, spec, phase, block)
    # Fresh JVM starts unchecked. The first enabled stock result-taking
    # scope establishes compatibility; the cached value survives arm switches.
    # Ordinary pickup never establishes this capability.
    capability = False
    for row in rows:
        for name in (("candidate", "baseline") if row["candidate_first"] else ("baseline", "candidate")):
            sample = row[name]
            if (phase == "ab" and spec["registry"] == "stock" and
                    spec["workload"] != "ordinary" and name == "candidate"):
                capability = True
            require(sample["recomputations"] is capability, "Unexpected registry capability history")
    require(len({(r[a]["pid"], r[a]["tid"]) for r in rows for a in ("baseline", "candidate")}) == 1,
            "JVM/thread changed within run")
    audit = json.loads(file.with_name("arm-audit.json").read_text())
    audit_valid(audit)
    world_audit = json.loads(file.with_name("world-isolation.json").read_text())
    expected_world = {"world": WORLD, "player": SURVIVAL}
    require(world_audit == {"before": expected_world, "after": expected_world},
            "Missing or changed isolated benchmark world")
    selected = selected_rows(rows)
    metrics = {}
    for metric in METRICS:
        effects = [100 * (r["candidate"][metric] / r["baseline"][metric] - 1)
                   if r["baseline"][metric] > 0 else None for r in selected]
        values = {arm: [r[arm][metric] for r in selected] for arm in ("baseline", "candidate")}
        defined = all(x is not None for x in effects)
        metrics[metric] = {"changes_percent": effects,
            "median_percent": median(effects) if defined else None,
            "order_medians_percent": {name: median(effects[i*8:(i+1)*8]) if defined else None
                                     for i, name in enumerate(ORDERS)},
            "baseline_median": median(values["baseline"]), "candidate_median": median(values["candidate"])}
    require(metrics["cpu_ns"]["median_percent"] is not None, "Missing primary endpoint")
    inputs = list(root.rglob("confirmatory-inputs.txt"))
    require(len(inputs) == 1, "Missing input identity")
    before = list(root.rglob("cgroup-before.json"))
    after = list(root.rglob("cgroup-after.json"))
    require(len(before) == len(after) == 1, "Missing cgroup evidence")
    x, y = (json.loads(p[0].read_text()) for p in (before, after))
    require(x["cgroup"] == y["cgroup"] and x["nr_throttled"] == y["nr_throttled"], "Cgroup changed")
    manifest = {"protocol": PROTOCOL, "cell": cell, "phase": phase, "block": block, "gate": gate,
                "session": file.parent.name, "raw_sha256": sha256(file.read_bytes()).hexdigest(),
                "input_sha256": sha256(inputs[0].read_bytes()).hexdigest(),
                "fixture": {k: meta[k] for k in ("datapack_sha256", "fabric_fixture_recipe_sha256",
                           "jar_sha256", "extra_mods", "jvm_args", "mc_lab", "seed")},
                "audit_sha256": digest(audit), "world_audit_sha256": digest(world_audit)}
    if require_marker:
        markers = list(root.rglob("confirmatory-complete.json"))
        require(len(markers) == 1 and json.loads(markers[0].read_text()) == manifest,
                "Missing or mismatched successful-completion marker")
    return {"manifest": manifest, "metrics": metrics, "selected_batches": [r["batch"] for r in selected],
            "accepted_pairs": sum(r["quality_pass"] for r in rows if r["batch"] >= 0),
            "scheduled_pairs": TRIALS}


def summarize_runs(runs, phase):
    require(len(runs) == BLOCKS and len({r["manifest"]["session"] for r in runs}) == BLOCKS,
            "Incomplete or duplicate independent sessions")
    require(len({r["manifest"]["input_sha256"] for r in runs}) == 1 and
            len({digest(r["manifest"]["fixture"]) for r in runs}) == 1, "Mixed artifacts or fixtures")
    metrics = {}
    for metric in METRICS:
        values = [r["metrics"][metric]["median_percent"] for r in runs]
        order_values = {name: [r["metrics"][metric]["order_medians_percent"][name] for r in runs]
                        for name in ORDERS}
        defined = all(v is not None for v in values)
        metrics[metric] = {"interval": interval(values) if defined else None,
            "order_medians_percent": {name: median(v) if defined else None for name, v in order_values.items()},
            "order_intervals": {name: interval(v) if defined else None for name, v in order_values.items()},
            "baseline_median": median(r["metrics"][metric]["baseline_median"] for r in runs),
            "candidate_median": median(r["metrics"][metric]["candidate_median"] for r in runs)}
    broad = metrics["cpu_ns"]
    ci = broad["interval"]
    order = broad["order_medians_percent"]
    passes = (ci["ci_high_percent"] <= 3 and all(v <= 3 for v in order.values())
              and (phase == "ab" or (ci["ci_low_percent"] >= -3 and all(v >= -3 for v in order.values()))))
    return {"pass": passes, "metrics": metrics, "runs": runs,
            "accepted_pairs": sum(r["accepted_pairs"] for r in runs),
            "selected_pairs": BLOCKS * SELECTED_PER_ORDER * 2}


def aggregate(root, phase, calibration=None):
    results = {}
    for cell in CELLS:
        if phase == "ab" and not calibration[cell].get("pass"):
            results[cell] = {"pass": False, "status": "not_run_calibration_failed"}
            continue
        gate = digest(calibration[cell]) if phase == "ab" else ""
        runs, errors = [], {}
        for block in range(BLOCKS):
            try:
                folders = list(root.glob(f"batching-confirmatory-{phase}-{cell}-{block}"))
                require(len(folders) == 1, "Missing or duplicate runner artifact")
                runs.append(collect(folders[0], cell, phase, block, gate))
            except (ValueError, KeyError, OSError, TypeError) as error:
                errors[str(block)] = str(error)
        if errors:
            results[cell] = {"pass": False, "status": "incomplete", "errors": errors,
                             "completed_jvms": len(runs), "runs": runs}
            continue
        try:
            summary = summarize_runs(runs, phase)
            if phase == "ab":
                aa = calibration[cell]["runs"][0]["manifest"]
                ab = runs[0]["manifest"]
                require(aa["input_sha256"] == ab["input_sha256"] and aa["fixture"] == ab["fixture"],
                        "A/A and A/B input/fixture mismatch")
                require(not {r["manifest"]["session"] for r in runs} &
                        {r["manifest"]["session"] for r in calibration[cell]["runs"]},
                        "A/A and A/B reused JVM session")
            summary["status"] = "passed" if summary["pass"] else "not_qualified"
            results[cell] = summary
        except (ValueError, KeyError, TypeError) as error:
            results[cell] = {"pass": False, "status": "invalid", "error": str(error), "runs": runs}
    return results


def verify_validation(root):
    runs = []
    for cell, block in VALIDATION:
        path = root / f"batching-environment-validation-aa-{cell}-{block}"
        runs.append(collect(path, cell, "aa", block, ""))
    require(len({r["manifest"]["session"] for r in runs}) == len(VALIDATION),
            "Duplicate validation sessions")
    require(len({r["manifest"]["input_sha256"] for r in runs}) == 1,
            "Validation runners disagree on shared input identity")
    return {"protocol": PROTOCOL, "validation_pass": True, "runs": runs,
            "accepted_pairs": sum(r["accepted_pairs"] for r in runs)}


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def report(results):
    for cell, result in results.items():
        broad = result.get("metrics", {}).get("cpu_ns", {})
        print(json.dumps({"cell": cell, "status": result["status"], "cpu": broad,
                          "accepted_pairs": result.get("accepted_pairs"),
                          "errors": result.get("errors", result.get("error"))}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("matrix")
    sub.add_parser("validation-matrix")
    verify = sub.add_parser("verify-validation")
    verify.add_argument("root", type=Path)
    verify.add_argument("output", type=Path)
    setup = sub.add_parser("settings")
    setup.add_argument("cell", choices=CELLS)
    setup.add_argument("block", type=int, choices=range(BLOCKS))
    record = sub.add_parser("record")
    record.add_argument("root", type=Path)
    record.add_argument("cell", choices=CELLS)
    record.add_argument("phase", choices=("aa", "ab"))
    record.add_argument("block", type=int, choices=range(BLOCKS))
    record.add_argument("gate")
    record.add_argument("output", type=Path)
    for name in ("calibrate", "decide"):
        cmd = sub.add_parser(name)
        cmd.add_argument("root", type=Path)
        cmd.add_argument("output", type=Path)
        if name == "calibrate":
            cmd.add_argument("--github-output", type=Path, required=True)
    args = p.parse_args()
    if args.command == "matrix":
        print(json.dumps(matrix(), separators=(",", ":")))
    elif args.command == "validation-matrix":
        print(json.dumps(validation_matrix(), separators=(",", ":")))
    elif args.command == "verify-validation":
        result = verify_validation(args.root)
        save(args.output, result)
        print(f"Validated {len(result['runs'])} full-duration JVMs, {result['accepted_pairs']} accepted pairs, identical shared inputs")
    elif args.command == "settings":
        s = settings(args.cell)
        print(s["dataset"], s["workload"], s["registry"], s["transactions"], s["warmup_pairs"],
              "ba" if INITIAL[args.block] else "ab")
    elif args.command == "record":
        result = collect(args.root, args.cell, args.phase, args.block, args.gate, require_marker=False)
        save(args.output, result["manifest"])
        print(f"Verified {args.cell} {args.phase} block {args.block}: {result['accepted_pairs']}/32")
    else:
        aa = aggregate(args.root, "aa")
        if args.command == "calibrate":
            save(args.output, {"protocol": PROTOCOL, "calibration": aa})
            report(aa)
            passed = [c for c in CELLS if aa[c]["pass"]]
            with args.github_output.open("a") as out:
                print("has_treatment=" + ("true" if passed else "false"), file=out)
                print("matrix=" + json.dumps(matrix(passed, {c: digest(aa[c]) for c in passed}),
                                             separators=(",", ":")), file=out)
        else:
            ab = aggregate(args.root, "ab", aa)
            save(args.output, {"protocol": PROTOCOL, "calibration": aa, "treatment": ab,
                               "all_cpu_gates_pass": all(r["pass"] for r in ab.values()),
                               "release_promoted": False})
            print("A/A:"); report(aa)
            print("A/B:"); report(ab)
            if not all(r["pass"] for r in ab.values()):
                raise SystemExit("One or more confirmatory cells not qualified")


if __name__ == "__main__":
    main()

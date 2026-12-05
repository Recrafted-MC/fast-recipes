#!/usr/bin/env python3
"""Resume a pinned dedicated-server release study and summarize completed blocks."""

import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "mc-tooling" / "mc-lab"))
from mc_lab.design import balanced_orders
from mc_lab.profile import LabConfig
from mc_lab.host import cpu_thread_siblings
from mc_lab.stats import assess_paired_precision, percent_change, percentile_nearest_rank, summarize_paired_changes

ARMS = {
    "off": ("off", False),
    "off-repeat": ("off", False),
    "combined-cache": ("combined-cache", False),
    "hash-tree-cache": ("hash-tree-cache", False),
    "adaptive-cache": ("adaptive-cache", False),
    "adaptive-repeat": ("adaptive-cache", False),
    "adaptive-batch": ("adaptive-cache", True),
}


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def save(path: Path, data) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def natural_gc_summary(path: Path, spec: dict, rows: list) -> dict:
    events = json.loads((path / "phase-events.json").read_text())
    bounds = {event["phase"]: event["epoch_ns"] for event in events}
    start, end = bounds["steady-start"], bounds["steady-end"]
    if end <= start:
        raise RuntimeError("Invalid natural GC phase bounds")
    log = (path / "gc.log").read_text()
    if "Using The Z Garbage Collector" not in log:
        raise RuntimeError("Expected ZGC log")
    cycles, pauses, stalls = [], [], []
    for line in log.splitlines():
        stamp = re.match(r"^\[([^\]]+)\]", line)
        if not stamp:
            continue
        when = int(datetime.fromisoformat(stamp[1]).timestamp() * 1_000_000_000)
        if not start <= when <= end:
            continue
        cycle = re.search(r"\[gc\s*\] GC\((\d+)\) (Minor|Major) Collection \(([^)]*)\).*?->.*? ([\d.]+)s$", line)
        pause = re.search(r"\[gc,phases\s*\] GC\(\d+\).*?Pause .*? ([\d.]+)ms$", line)
        stall = re.search(r"Allocation Stall.*? ([\d.]+)ms$", line)
        if cycle:
            cycles.append({"id": int(cycle[1]), "kind": cycle[2], "cause": cycle[3], "duration_s": float(cycle[4])})
        if pause:
            pauses.append(float(pause[1]))
        if stall:
            stalls.append(float(stall[1]))
    if len({cycle["id"] for cycle in cycles}) != len(cycles):
        raise RuntimeError("Duplicate completed GC cycles")
    if any("Heap Inspection" in cycle["cause"] for cycle in cycles):
        raise RuntimeError("Unexpected heap-inspection GC during natural exposure")
    reloads = [json.loads(line) for line in (path / "natural-reloads.jsonl").read_text().splitlines()]
    expected = 0 if spec["dataset"] == "dense-pivot" else 72
    if [(row["generation"], row["exposure"]) for row in reloads] != [(g, e) for g in range(1, 4) for e in range(4)] or any(
            row["crafts"] != expected for row in reloads):
        raise RuntimeError("Incomplete or incorrect natural reload transactions")
    elapsed = (end - start) / 1e9
    return {"steady_seconds": elapsed, "completed_cycles": cycles, "cycles_per_minute": len(cycles) * 60 / elapsed,
            "pause_count": len(pauses), "pause_total_ms": sum(pauses), "pause_max_ms": max(pauses, default=0),
            "allocation_stalls_ms": stalls, "measured_windows": len(rows),
            "steady_work_units": len(rows) * (32 if expected == 0 else expected),
            "steady_work_unit": "invalid grid swaps" if expected == 0 else "crafts",
            "cycles_per_1000_work_units": len(cycles) * 1000 / (len(rows) * (32 if expected == 0 else expected)),
            "steady_quality_passing_windows": sum(row["quality_pass"] for row in rows),
            "reloads": reloads, "setup": (path / "setup.log").read_text().splitlines()}


def collect(path: Path, spec: dict) -> dict:
    rows = [json.loads(line) for line in (path / "windows.jsonl").read_text().splitlines()]
    meta = json.loads((path / "run.json").read_text())
    if spec.get("lookup_mode") and meta["lookup"] != spec["lookup_mode"]:
        raise RuntimeError(f"Lookup mode mismatch under {path}")
    if meta["cache_entries"] != spec.get("cache_entries", 1):
        raise RuntimeError(f"Cache capacity mismatch under {path}")
    measured = [row for row in rows if row["batch"] >= 0]
    if len(measured) != spec["trials"]:
        raise RuntimeError(f"Incomplete windows under {path}")
    expected = 0 if spec["dataset"] == "dense-pivot" else 8 + spec.get("mixed_shift_count", 4) + (8 if spec.get("recrafted_mixed") else 0) if spec.get("mixed") else 64
    if spec.get("probe"):
        if any(row["lookups"] <= 0 or row["cpu_ns"] <= 0 or row["allocated_bytes"] < 0 for row in rows):
            raise RuntimeError(f"Invalid lookup probe samples under {path}")
    elif any(row["crafts"] != expected or row["result_updates"] <= 0 for row in measured):
        raise RuntimeError(f"Unexpected measured results under {path}")
    if not spec.get("probe") and expected == 0 and any(row["result_updates"] != 32 for row in measured):
        raise RuntimeError(f"Unexpected number of dense-pivot updates under {path}")
    attempted = measured
    if "hosted_cpu" in spec:
        metadata = json.loads((path / "run.json").read_text())
        cpu = spec["hosted_cpu"]
        gate = metadata.get("quiet_core_gate", {})
        if (not gate.get("quiet") or gate.get("cpu") != cpu or
                gate.get("siblings") != list(cpu_thread_siblings(cpu)) or
                gate.get("consecutive_quiet_samples", 0) < 10 or
                metadata.get("transaction_quality_cpu") != cpu or
                metadata["lab"].get("cpus") != spec["worker_cpus"]):
            raise RuntimeError(f"Hosted transaction gate did not match plan under {path}")
        if [row["batch"] for row in rows] != list(range(-spec["warmup"], spec["trials"])):
            raise RuntimeError(f"Incomplete transaction sequence under {path}")
        if any(row["crafts"] != expected for row in rows):
            raise RuntimeError(f"Incorrect warmup or measured crafts under {path}")
        if any("smt_sibling_cpu_busy_percent" not in row or row["max_wait_fraction"] != 0.25 for row in rows):
            raise RuntimeError(f"Missing transaction host diagnostics under {path}")
        if spec.get("isolated_transactions"):
            if any(row.get("isolated_cpu_ns", 0) <= 0 or set(row.get("isolated_segments", {})) != {"ordinary", "shift"} for row in rows):
                raise RuntimeError(f"Missing isolated timing samples under {path}")
        measured = [row for row in attempted if row["quality_pass"] and (not spec.get("isolated_transactions") or row["isolated_quality_pass"])][:spec["valid_trials"]]
        if len(measured) != spec["valid_trials"]:
            raise RuntimeError(f"Insufficient passing transaction windows under {path}")
    result = {
        "attempted_windows": len(attempted),
        "rejected_windows": sum(not row["quality_pass"] for row in attempted),
        "accepted_batches": [row["batch"] for row in measured],
        "cpu_ns": median(row["cpu_ns"] for row in measured),
        "wall_ns": median(row["wall_ns"] for row in measured),
        "quality_passes": sum(row["quality_pass"] for row in measured),
        "windows": len(measured),
        "result_path": str(path),
        "datapack_sha256": json.loads((path / "run.json").read_text())["datapack_sha256"],
    }
    if spec.get("isolated_transactions"):
        result["isolated_cpu_ns"] = median(row["isolated_cpu_ns"] for row in measured)
        result["isolated_rejected_windows"] = sum(not row["isolated_quality_pass"] for row in attempted)
        for segment in ("ordinary", "shift"):
            result[f"{segment}_cpu_ns"] = median(row["isolated_segments"][segment]["cpu_ns"] for row in measured)
    if spec.get("menu_probe"):
        if any(row.get("menu_clicks") != (18 if spec.get("recrafted_mixed") else 15)
               or row.get("menu_cpu_ns", 0) <= 0 or row.get("menu_allocated_bytes", -1) < 0 for row in rows):
            raise RuntimeError(f"Invalid menu diagnostic samples under {path}")
        for metric in ("menu_cpu_ns", "menu_allocated_bytes", "menu_clicks"):
            result[metric] = median(row[metric] for row in measured)
    if spec.get("probe"):
        result["allocated_bytes_per_lookup"] = median(row["allocated_bytes"] / row["lookups"] for row in measured)
        result["lookups"] = sum(row["lookups"] for row in measured)
    else:
        result["result_updates"] = median(row["result_updates"] for row in measured)
    if spec.get("calibration"):
        warmup = [row for row in rows if row["batch"] < 0]
        if len(warmup) != spec["warmup"] or (not spec.get("probe") and any(row["crafts"] != expected for row in warmup)):
            raise RuntimeError(f"Incomplete or incorrect warmup under {path}")
        cpu = [row["cpu_ns"] for row in measured]
        half = len(cpu) // 2
        result["first_half_cpu_ns"] = median(cpu[:half])
        result["second_half_cpu_ns"] = median(cpu[half:])
        result["even_cpu_ns"] = median(cpu[::2])
        result["odd_cpu_ns"] = median(cpu[1::2])
        result["late_warmup_cpu_ns"] = median(row["cpu_ns"] for row in warmup[-half:])
    if spec["diagnostic"]:
        for stage in ("initial", "reloaded"):
            contents = (path / f"heap-{stage}.txt").read_text()
            result[f"live_heap_{stage}_bytes"] = int(re.search(r"^Total\s+\d+\s+(\d+)", contents, re.M)[1])
        result["setup"] = (path / "setup.log").read_text().splitlines()
    if spec.get("natural_gc"):
        meta = json.loads((path / "run.json").read_text())
        if (not meta.get("natural_gc") or meta.get("observed_transaction_affinity") != {"server_thread": [spec["diagnostic_hosted_cpu"]], "jvm_leader": spec["worker_cpus"]} or not meta.get("quiet_core_gate", {}).get("quiet")):
            raise RuntimeError(f"Natural GC affinity or gate mismatch under {path}")
        if [row["batch"] for row in rows] != list(range(-spec["warmup"], spec["trials"])) or any(row["crafts"] != expected for row in rows):
            raise RuntimeError("Incomplete steady GC exposure")
        result["natural_gc"] = natural_gc_summary(path, spec, attempted)
    if spec.get("heap_key_exposure"):
        exposures = json.loads((path / "heap-key-exposure.json").read_text())
        if ([entry["generation"] for entry in exposures] != ["initial", "reloaded"]
                or any(entry["distinct_exposed_keys"] != 16 or len(set(entry["inputs"])) != 16 for entry in exposures)):
            raise RuntimeError("Incomplete heap key exposure")
        result["heap_key_exposure"] = exposures
    if spec.get("cold"):
        reload_rows = [json.loads(line) for line in (path / "reload-windows.jsonl").read_text().splitlines()]
        if len(reload_rows) != spec["trials"] or any(row["crafts"] != expected for row in reload_rows):
            raise RuntimeError(f"Incorrect reload transactions under {path}")
        if "diagnostic_hosted_cpu" in spec:
            meta = json.loads((path / "run.json").read_text())
            cpu = spec["diagnostic_hosted_cpu"]
            if (meta.get("observed_transaction_affinity") != {"server_thread": [cpu], "jvm_leader": spec["worker_cpus"]}
                    or not meta.get("quiet_core_gate", {}).get("quiet")):
                raise RuntimeError(f"Cold diagnostic affinity or gate mismatch under {path}")
        result["first_window_cpu_ns"] = measured[0]["cpu_ns"]
        result["first_window_wall_ns"] = measured[0]["wall_ns"]
        result["first_window_quality_pass"] = measured[0]["quality_pass"]
        result["reloaded_first_window_cpu_ns"] = reload_rows[0]["cpu_ns"]
        result["reloaded_first_window_wall_ns"] = reload_rows[0]["wall_ns"]
        result["reloaded_first_window_quality_pass"] = reload_rows[0]["quality_pass"]
        result["reloaded_quality_passes"] = sum(row["quality_pass"] for row in reload_rows)
        result["phase_events"] = json.loads((path / "phase-events.json").read_text())
        if not (path / "gc.log").is_file():
            raise RuntimeError(f"Missing GC diagnostic under {path}")
    return result


def assess_margin(changes, gate, quality_pass):
    # A central 90% interval supplies each one-sided 95% bound for the paired median.
    bounds = summarize_paired_changes(changes, confidence=0.90)
    low, high = bounds["ci_low_percent"], bounds["ci_high_percent"]
    coverage = bounds["confidence_achieved"]
    limit = gate["max_cpu_change_percent"]
    if not changes or coverage < 0.90:
        decision = "insufficient_pairs"
    elif not quality_pass:
        decision = "host_quality_failed"
    elif high <= limit:
        decision = "passes"
    elif low > limit:
        decision = "exceeds_limit"
    else:
        decision = "unresolved"
    return {**gate, "lower_percent": low, "upper_percent": high,
            "one_sided_coverage": (1 + coverage) / 2 if coverage is not None else None,
            "decision": decision}


def calibrate(blocks, margins):
    between = {}
    quality_pass = all(run["quality_passes"] == run["windows"] for block in blocks for run in block.values())
    for name, metric in (("first_half", "first_half_cpu_ns"), ("all_windows", "cpu_ns")):
        deltas = [percent_change(block["off-repeat"][metric], block["off"][metric]) for block in blocks]
        between[name] = assess_paired_precision(deltas, margins, quality_pass=quality_pass)
    within = {}
    for name, candidate, baseline in (("first_half_vs_late_warmup", "first_half_cpu_ns", "late_warmup_cpu_ns"),
                                      ("second_vs_first_half", "second_half_cpu_ns", "first_half_cpu_ns"),
                                      ("odd_vs_even_windows", "odd_cpu_ns", "even_cpu_ns")):
        deltas = [percent_change(run[candidate], run[baseline]) for block in blocks for run in block.values()]
        within[name] = {"deltas": deltas, "median_percent": median(deltas) if deltas else None,
                        "p90_absolute_percent": percentile_nearest_rank([abs(d) for d in deltas], 0.9)
                        if deltas else None}
    return {"margins_percent": margins, "between_servers": between, "within_server": within}


def summarize(output: Path, plan: dict) -> None:
    blocks = defaultdict(lambda: defaultdict(dict))
    diagnostics = {}
    for spec in plan["runs"]:
        checkpoint = output / (spec["id"] + ".json")
        if checkpoint.exists():
            result = json.loads(checkpoint.read_text())
            if spec["diagnostic"] or spec.get("natural_gc"):
                diagnostics[spec["id"]] = result
            else:
                blocks[spec["dataset"]][spec["block"]][spec["arm"]] = result

    effects = {}
    calibration = {}
    isolated_calibration = {}
    for dataset, dataset_blocks in blocks.items():
        expected = {spec["arm"] for spec in plan["runs"] if spec["dataset"] == dataset and not spec["diagnostic"]}
        full = [arms for arms in dataset_blocks.values() if set(arms) == expected]
        if len({result["datapack_sha256"] for block in full for result in block.values()}) > 1:
            raise RuntimeError(f"{dataset} was measured with mixed datapacks")
        effects[dataset] = {}
        if "calibration_margins_percent" in plan:
            calibration[dataset] = calibrate(full, plan["calibration_margins_percent"])
        if plan.get("hosted_release_screen", {}).get("phase") == "calibration":
            aa = [percent_change(block["off-repeat"]["cpu_ns"], block["off"]["cpu_ns"]) for block in full]
            quality = len(full) == plan["hosted_release_screen"]["required_blocks"] and all(
                run["quality_passes"] == run["windows"] for block in full for run in block.values())
            calibration[dataset] = assess_paired_precision(aa, [3, 5], quality_pass=quality)
            if plan.get("isolated_transactions"):
                isolated_calibration[dataset] = assess_paired_precision(
                    [percent_change(block["off-repeat"]["isolated_cpu_ns"], block["off"]["isolated_cpu_ns"]) for block in full],
                    [3, 5], quality_pass=quality)
        baseline = "adaptive-cache" if plan.get("table_craft") else "off"
        for arm in sorted(expected - {baseline}):
            control = "adaptive-cache" if arm in ("adaptive-batch", "adaptive-repeat") else "off"
            delta = [100 * (block[arm]["cpu_ns"] / block[control]["cpu_ns"] - 1) for block in full]
            effects[dataset][arm] = {
                **summarize_paired_changes(delta, minimum_gain_percent=None if arm.endswith("-repeat") else 5),
                "control": control,
                "paired_deltas": delta,
            }
            if plan.get("isolated_transactions"):
                for metric in ("isolated_cpu_ns", "ordinary_cpu_ns", "shift_cpu_ns"):
                    effects[dataset][arm][metric] = summarize_paired_changes(
                        [percent_change(block[arm][metric], block[control][metric]) for block in full], confidence=0.90)
            if plan.get("menu_diagnostic"):
                for metric in ("menu_cpu_ns", "menu_allocated_bytes"):
                    changes = [percent_change(block[arm][metric], block[control][metric])
                               for block in full if block[control][metric] > 0]
                    effects[dataset][arm][metric] = summarize_paired_changes(changes, confidence=0.90)
                if arm == "off-repeat":
                    effects[dataset][arm]["menu_cpu_precision"] = assess_paired_precision(
                        [percent_change(block[arm]["menu_cpu_ns"], block[control]["menu_cpu_ns"]) for block in full],
                        [3, 5], quality_pass=len(full) == plan["hosted_release_screen"]["required_blocks"])
            if arm == "adaptive-cache" and (gate := plan.get("gates", {}).get(dataset)):
                quality_pass = all(run["quality_passes"] == run["windows"] for block in full for run in block.values())
                release_gate = assess_margin(delta, gate, quality_pass)
                if (hosted := plan.get("hosted_release_screen")):
                    release_gate["raw_treatment_decision"] = release_gate["decision"]
                    if len(full) != hosted["required_blocks"]:
                        release_gate["decision"] = "incomplete_blocks"
                    elif hosted.get("phase") == "treatment":
                        release_gate["decision"] = "requires_linked_calibration"
                    else:
                        aa = [percent_change(block["off-repeat"]["cpu_ns"], block["off"]["cpu_ns"]) for block in full]
                        precision = assess_paired_precision(aa, [3, 5], quality_pass=quality_pass)
                        release_gate["identical_control_precision"] = precision
                        if precision["margin_decisions"]["3"] != "within_margin":
                            release_gate["decision"] = "calibration_unestablished"
                if plan.get("menu_diagnostic") or plan.get("isolated_transactions"):
                    release_gate["decision"] = "diagnostic_only"
                effects[dataset][arm]["release_gate"] = release_gate
    summary = {"effects": effects, "diagnostics": diagnostics}
    diagnostic_arms = {"off", "adaptive-16", "hashed-16"} if plan.get("hash_study") else {"off", "adaptive-cache", "adaptive-16"} if plan.get("capacity_study") else {"off", "adaptive-cache"}
    diagnostic_candidate = "hashed-16" if plan.get("hash_study") else "adaptive-cache"
    if plan.get("cold_diagnostics"):
        grouped = defaultdict(lambda: defaultdict(dict))
        for spec in plan["runs"]:
            if spec["id"] in diagnostics:
                grouped[spec["dataset"]][spec["block"]][spec["arm"]] = diagnostics[spec["id"]]
        cold = {}
        for dataset, blocks in grouped.items():
            complete = [block for block in blocks.values() if set(block) == diagnostic_arms]
            cold[dataset] = {"complete_blocks": len(complete), "diagnostic_only": True}
            if not plan.get("capacity_study") and not plan.get("hash_study"):
                cold[dataset]["complete_pairs"] = len(complete)
            for metric in ("first_window_cpu_ns", "reloaded_first_window_cpu_ns",
                           "live_heap_initial_bytes", "live_heap_reloaded_bytes"):
                differences = [block[diagnostic_candidate][metric] - block["off"][metric] for block in complete]
                cold[dataset][metric] = {"candidate_minus_off": differences,
                                         "median_difference": median(differences) if differences else None}
                if plan.get("hash_study"):
                    deltas = [block["hashed-16"][metric] - block["adaptive-16"][metric] for block in complete]
                    cold[dataset][metric]["hashed16_minus_adaptive16"] = {"differences": deltas, "median": median(deltas) if deltas else None}
                if plan.get("capacity_study"):
                    for control in ("off", "adaptive-cache"):
                        deltas = [block["adaptive-16"][metric] - block[control][metric] for block in complete]
                        cold[dataset][metric][f"adaptive16_minus_{control}"] = {"differences": deltas, "median": median(deltas) if deltas else None}
            cold[dataset]["all_windows_quality_passed"] = bool(complete) and all(
                arm["quality_passes"] == arm["windows"] == arm["reloaded_quality_passes"]
                for block in complete for arm in block.values())
        summary["cold_diagnostics"] = cold
    if plan.get("natural_gc"):
        grouped = defaultdict(lambda: defaultdict(dict))
        for spec in plan["runs"]:
            if spec["id"] in diagnostics:
                grouped[spec["dataset"]][spec["block"]][spec["arm"]] = diagnostics[spec["id"]]["natural_gc"]
        summary["natural_gc"] = {}
        for dataset, blocks in grouped.items():
            complete = [block for block in blocks.values() if set(block) == diagnostic_arms]
            summary["natural_gc"][dataset] = {"complete_blocks": len(complete), "diagnostic_only": True}
            if not plan.get("capacity_study") and not plan.get("hash_study"):
                summary["natural_gc"][dataset]["complete_pairs"] = len(complete)
            for metric in ("cycles_per_minute", "cycles_per_1000_work_units", "pause_total_ms", "pause_max_ms"):
                differences = [block[diagnostic_candidate][metric] - block["off"][metric] for block in complete]
                summary["natural_gc"][dataset][metric] = {"candidate_minus_off": differences, "median_difference": median(differences) if differences else None}
                if plan.get("hash_study"):
                    deltas = [block["hashed-16"][metric] - block["adaptive-16"][metric] for block in complete]
                    summary["natural_gc"][dataset][metric]["hashed16_minus_adaptive16"] = {"differences": deltas, "median": median(deltas) if deltas else None}
                if plan.get("capacity_study"):
                    for control in ("off", "adaptive-cache"):
                        deltas = [block["adaptive-16"][metric] - block[control][metric] for block in complete]
                        summary["natural_gc"][dataset][metric][f"adaptive16_minus_{control}"] = {"differences": deltas, "median": median(deltas) if deltas else None}
    if "calibration_margins_percent" in plan or plan.get("hosted_release_screen", {}).get("phase") == "calibration":
        summary["calibration"] = calibration
    if plan.get("isolated_transactions"):
        summary["isolated_calibration"] = isolated_calibration
    save(output / "summary.json", summary)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for flag in ("install", "packets", "mod"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--blocks", type=int, default=6)
    parser.add_argument("--hash-study", action="store_true", help="off/list16/hash16 memory and GC triplets")
    parser.add_argument("--candidate-lookup", choices=("adaptive-cache", "adaptive-hashed"), default="adaptive-cache", help="fixed-configuration adaptive treatment mode")
    parser.add_argument("--candidate-capacity", type=int, choices=(1, 16), default=1, help="capacity of fixed-configuration adaptive release arm")
    parser.add_argument("--capacity-study", action="store_true", help="off, adaptive capacity one and adaptive capacity sixteen diagnostic triplets")
    parser.add_argument("--dataset", choices=("vanilla", "same-slots", "dense-pivot"), help="restrict adaptive release or cold diagnostics to one dataset")
    parser.add_argument("--hosted-phase", choices=("triplet", "calibration", "treatment"), default="triplet")
    parser.add_argument("--isolated-transactions", action="store_true", help="diagnostic staged result-taking CPU endpoint")
    parser.add_argument("--menu-probe", type=Path, help="companion JAR for diagnostic-only menu timing")
    parser.add_argument("--recrafted-mixed", action="store_true", help="append native copper-shears transactions")
    parser.add_argument("--amplified", action="store_true", help="eight ordinary takes and 64 shift-click crafts per window")
    parser.add_argument("--hosted-cpu", type=int, help="hosted adaptive release: strict SMT transaction checks")
    parser.add_argument("--calibration-warmup", type=int, help="warmup windows per server in calibration mode")
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--mixed", action="store_true", help="measure mixed crafting and diagnose dense tree setup")
    study.add_argument("--adaptive-release", action="store_true", help="apply the ordinary and heavy crafting CPU gates")
    study.add_argument("--calibrate", action="store_true", help="compare identical mixed crafting controls")
    study.add_argument("--batching", action="store_true", help="compare repeated adaptive controls and 3×3 batching")
    study.add_argument("--natural-gc", action="store_true", help="sustained natural GC exposure and repeated reload diagnostics")
    study.add_argument("--cold-only", action="store_true", help="replicated first-use, reload, heap and GC diagnostics")
    parser.add_argument("--extra-mod", action="append", type=Path, default=[])
    parser.add_argument("--lookup-probe", type=Path, help="run calibration with the local server lookup probe JAR")
    parser.add_argument("--accept-eula", action="store_true", required=True)
    args = parser.parse_args()
    if args.blocks < 1:
        parser.error("--blocks must be at least one")
    if args.candidate_lookup != "adaptive-cache" and not args.adaptive_release:
        parser.error("candidate lookup requires adaptive-release")
    if args.candidate_capacity != 1 and not args.adaptive_release:
        parser.error("candidate capacity requires adaptive-release")
    if args.hash_study and (args.capacity_study or not (args.cold_only or args.natural_gc) or args.hosted_cpu is None):
        parser.error("hash study requires hosted cold or natural GC diagnostics, independently of capacity study")
    if args.capacity_study and (not (args.cold_only or args.natural_gc) or args.hosted_cpu is None):
        parser.error("capacity study requires hosted cold or natural GC diagnostics")
    if args.natural_gc and args.hosted_cpu is None:
        parser.error("natural GC requires hosted CPU qualification")
    if args.dataset and not (args.adaptive_release or args.cold_only or args.natural_gc):
        parser.error("--dataset requires adaptive-release or cold-only")
    if args.adaptive_release and args.dataset == "dense-pivot":
        parser.error("mixed release supports built-in and same-slots only")
    if args.cold_only and args.dataset == "same-slots":
        parser.error("cold diagnostics support built-in and dense-pivot only")
    if args.isolated_transactions and (not args.adaptive_release or args.hosted_cpu is None or args.menu_probe or args.recrafted_mixed):
        parser.error("isolated transaction study requires hosted stock adaptive-release without companion probe")
    if args.menu_probe:
        if not args.adaptive_release or args.hosted_cpu is None or args.hosted_phase != "triplet":
            parser.error("menu diagnostics require hosted triplet adaptive-release")
        args.extra_mod.append(args.menu_probe)
    if args.recrafted_mixed and (not args.adaptive_release or args.dataset != "vanilla" or not args.extra_mod):
        parser.error("Recrafted transactions require native registry and extra mod JARs")
    if (args.hosted_phase != "triplet" or args.amplified) and (not args.adaptive_release or args.hosted_cpu is None):
        parser.error("amplified/phased protocol requires hosted adaptive-release")
    if args.hosted_cpu is not None:
        if not (args.adaptive_release or args.cold_only or args.natural_gc) or args.blocks < 6:
            parser.error("--hosted-cpu requires adaptive-release or cold-only and at least six blocks")
        if len(cpu_thread_siblings(args.hosted_cpu)) != 2:
            parser.error("hosted release screen requires an exposed two-thread core")
        # Use the same separate worker placement for transaction and cold runs.
        workers = sorted(os.sched_getaffinity(0) - set(cpu_thread_siblings(args.hosted_cpu)))
        if len(workers) < 2:
            parser.error("hosted study requires two worker CPUs outside the target core")
        os.environ["MC_LAB_CPUS"] = ",".join(f"{cpu}-{cpu}" for cpu in workers)
    if args.calibration_warmup is not None and (not args.calibrate or args.calibration_warmup < 1):
        parser.error("--calibration-warmup requires --calibrate and a positive count")
    if args.lookup_probe:
        if not args.calibrate:
            parser.error("--lookup-probe requires --calibrate")
        args.extra_mod.append(args.lookup_probe)
    if len({jar.name for jar in [args.mod, *args.extra_mod]}) != len(args.extra_mod) + 1:
        parser.error("use distinct filenames for the mod and extra mod JARs")
    args.output.mkdir(parents=True, exist_ok=True)
    inputs = {key: sha256(path) for key, path in {
        "experiment": args.mod, "packets": args.packets, "harness": ROOT / "benchmarks/server_baseline.py",
        "launcher": args.install / "fabric-server-launch.jar",
        "launcher_properties": args.install / "fabric-server-launcher.properties",
    }.items()}
    runs = []
    original_arms = tuple(arm for arm in ARMS if arm != "adaptive-repeat")
    scenarios = (
        ("vanilla", original_arms), ("same-slots", original_arms), ("dense-pivot", original_arms[:5]),
    )
    diagnostic_arms = ("off", "combined-cache", "hash-tree-cache", "adaptive-cache")
    if args.mixed or args.adaptive_release or args.calibrate:
        mixed_arms = {"triplet": ("off", "off-repeat", "adaptive-cache"),
                      "calibration": ("off", "off-repeat"),
                      "treatment": ("off", "adaptive-cache")}[args.hosted_phase]
        scenarios = (("vanilla", mixed_arms), ("same-slots", mixed_arms))
        diagnostic_arms = () if args.adaptive_release else ("adaptive-cache", "off")
    if args.calibrate:
        scenarios = tuple((dataset, ("off", "off-repeat")) for dataset, _ in scenarios)
        diagnostic_arms = ()
    if args.batching:
        scenarios = (("vanilla", ("adaptive-cache", "adaptive-repeat", "adaptive-batch")),)
        diagnostic_arms = ()
    if args.dataset:
        scenarios = tuple((dataset, arms) for dataset, arms in scenarios if dataset == args.dataset)
    capacity_arms = ("off", "adaptive-16", "hashed-16") if args.hash_study else ("off", "adaptive-cache", "adaptive-16") if args.capacity_study else ("off", "adaptive-cache")
    if args.natural_gc:
        scenarios = ()
        diagnostic_arms = ()
        for dataset in ([args.dataset] if args.dataset else ["vanilla", "same-slots", "dense-pivot"]):
            for block, order in enumerate(balanced_orders(capacity_arms, args.blocks, 263)):
                for arm in order:
                    runs.append(dict(id=f"natural-{dataset}-{block:02d}-{arm}", dataset=dataset, block=block,
                                     arm=arm, trials=240, warmup=30, diagnostic=False, natural_gc=True,
                                     mixed=dataset != "dense-pivot", mixed_shift_count=64,
                                     diagnostic_hosted_cpu=args.hosted_cpu, worker_cpus=workers,
                                     cache_entries=16 if arm in ("adaptive-16", "hashed-16") else 1))
    if args.cold_only:
        scenarios = ()
        diagnostic_arms = ()
        for dataset in ([args.dataset] if args.dataset else ["vanilla", "dense-pivot"]):
            for block, order in enumerate(balanced_orders(capacity_arms, args.blocks, 263)):
                for arm in order:
                    spec = dict(id=f"cold-{dataset}-{block:02d}-{arm}", dataset=dataset,
                                block=block, arm=arm, trials=4, warmup=0, diagnostic=True, cold=True,
                                cache_entries=16 if arm in ("adaptive-16", "hashed-16") else 1,
                                heap_key_exposure=args.capacity_study or args.hash_study)
                    if args.hosted_cpu is not None:
                        spec["diagnostic_hosted_cpu"] = args.hosted_cpu
                        spec["worker_cpus"] = workers
                    runs.append(spec)
    for dataset, arms in scenarios:
        count = min(2, args.blocks) if dataset == "dense-pivot" else args.blocks
        for block, order in enumerate(balanced_orders(arms, count, 263)):
            for arm in order:
                spec = dict(id=f"{dataset}-{block:02d}-{arm}", dataset=dataset, block=block,
                            arm=arm, trials=4, diagnostic=False)
                if args.mixed or args.adaptive_release or args.calibrate:
                    spec["mixed"] = True
                    if args.amplified:
                        spec["mixed_shift_count"] = 64
                    if args.menu_probe:
                        spec["menu_probe"] = True
                    if args.isolated_transactions:
                        spec["isolated_transactions"] = True
                    if args.recrafted_mixed:
                        spec["recrafted_mixed"] = True
                if args.adaptive_release:
                    spec["cache_entries"] = args.candidate_capacity if arm == "adaptive-cache" else 1
                    if arm == "adaptive-cache":
                        spec["lookup_mode"] = args.candidate_lookup
                    spec.update(trials=8, warmup=6)
                    if args.hosted_cpu is not None:
                        spec.update(trials=32, warmup=30, valid_trials=16, hosted_cpu=args.hosted_cpu,
                                    worker_cpus=workers)
                if args.calibrate:
                    spec.update(trials=16, warmup=args.calibration_warmup or 6, calibration=True)
                if args.lookup_probe:
                    spec["probe"] = True
                runs.append(spec)
    if args.hash_study:
        for spec in runs:
            spec["lookup_mode"] = {"off": "off", "adaptive-16": "adaptive-cache", "hashed-16": "adaptive-hashed"}[spec["arm"]]
    runs.sort(key=lambda spec: spec["block"])
    for arm in diagnostic_arms:
        runs.insert(0, dict(id=f"heap-dense-{arm}", dataset="dense-pivot", block=0, arm=arm,
                            trials=2, diagnostic=True))
    plan = {"inputs": inputs, "lab": LabConfig.from_env().as_dict(), "runs": runs}
    if args.capacity_study:
        plan["capacity_study"] = True
    if args.hash_study:
        plan["hash_study"] = True
    if args.calibrate:
        plan["inputs"]["runner"] = sha256(Path(__file__))
        plan["inputs"]["mc_lab_stats"] = sha256(ROOT.parent / "mc-tooling/mc-lab/mc_lab/stats.py")
        plan["calibration_margins_percent"] = [3, 5]
    if args.adaptive_release:
        plan["inputs"]["runner"] = sha256(Path(__file__))
        plan["gates"] = {
            "vanilla": {"kind": "non_inferiority", "max_cpu_change_percent": 3},
            "same-slots": {"kind": "minimum_gain", "max_cpu_change_percent": -5},
        }
    if args.natural_gc:
        plan["natural_gc"] = True
        plan["inputs"]["runner"] = sha256(Path(__file__))
        plan["natural_gc_protocol"] = {"warmup_windows": 30, "measured_windows": 240, "reloads": 3,
                                       "exposures_per_reload": 4, "worker_cpus": workers, "server_thread": [args.hosted_cpu]}
    if args.cold_only:
        plan["cold_diagnostics"] = True
        if args.hosted_cpu is not None:
            plan["cold_affinity"] = {"server_thread": [args.hosted_cpu], "worker_cpus": workers}
        plan["inputs"]["runner"] = sha256(Path(__file__))
    if args.hosted_cpu is not None and args.adaptive_release:
        plan["hosted_release_screen"] = {
            "cpu": args.hosted_cpu, "siblings": list(cpu_thread_siblings(args.hosted_cpu)),
            "inherited_worker_cpus": workers, "server_thread_affinity": [args.hosted_cpu],
            "required_blocks": args.blocks, "calibration_margin_percent": 3,
            "phase": args.hosted_phase, "mixed_shift_count": 64 if args.amplified else 4,
            "candidate_capacity": args.candidate_capacity,
            "candidate_lookup": args.candidate_lookup,
            "quiet_busy_percent": 10, "quiet_pressure_percent": 5, "quiet_samples": 10,
            "max_wait_fraction": 0.25, "max_sibling_busy_percent": 15,
            "selection": "first 16 passing measured windows from 32 scheduled per JVM",
        }
        plan["inputs"]["mc_lab_host"] = sha256(ROOT.parent / "mc-tooling/mc-lab/mc_lab/host.py")
    if args.isolated_transactions:
        plan["isolated_transactions"] = True
    if args.menu_probe:
        plan["menu_diagnostic"] = True
    if args.recrafted_mixed:
        plan["recrafted_native_trace"] = True
    if args.batching:
        plan["table_craft"] = True
    if args.extra_mod:
        plan["extra_mods"] = {jar.name: sha256(jar) for jar in args.extra_mod}
    plan_file = args.output / "plan.json"
    if plan_file.exists() and json.loads(plan_file.read_text()) != plan:
        raise SystemExit("Existing plan differs. Use a new study directory for changed inputs.")
    save(plan_file, plan)
    for spec in runs:
        checkpoint = args.output / (spec["id"] + ".json")
        if checkpoint.exists():
            continue
        mode, batch = ("adaptive-hashed", False) if spec["arm"] == "hashed-16" else ("adaptive-cache", False) if spec["arm"] == "adaptive-16" else ARMS[spec["arm"]]
        mode = spec.get("lookup_mode", mode)
        command = [sys.executable, str(ROOT / "benchmarks/server_baseline.py"),
                   "--accept-eula", "--install", str(args.install.resolve()), "--mod", str(args.mod.resolve()),
                   "--packets", str(args.packets.resolve()), "--dataset", spec["dataset"], "--lookup", mode,
                   "--trials", str(spec["trials"]), "--warmup", str(spec.get("warmup", 3)),
                   "--cache-entries", str(spec.get("cache_entries", 1))]
        if batch:
            command.append("--batch-crafting")
        for jar in args.extra_mod:
            command.extend(("--extra-mod", str(jar.resolve())))
        if args.batching:
            command.extend(("--table-craft", "--check-remainders"))
        elif spec.get("probe"):
            command.append("--lookup-probe")
        elif spec.get("mixed"):
            command.extend(("--mixed-crafting", "--mixed-shift-count", str(spec.get("mixed_shift_count", 4))))
        elif spec["dataset"] == "vanilla":
            command.append("--four-slot-craft")
        if spec.get("menu_probe"):
            command.append("--menu-probe")
        if spec.get("isolated_transactions"):
            command.append("--isolated-transactions")
        if spec.get("recrafted_mixed"):
            command.append("--recrafted-mixed")
        if spec["diagnostic"]:
            command.append("--heap-diagnostic")
        if spec.get("cold"):
            command.append("--cold-diagnostic")
        if spec.get("heap_key_exposure"):
            command.append("--heap-key-exposure")
        if spec.get("natural_gc"):
            command.append("--natural-gc")
        if "hosted_cpu" in spec or "diagnostic_hosted_cpu" in spec:
            cpu = str(spec.get("hosted_cpu", spec.get("diagnostic_hosted_cpu")))
            command.append("--separate-transaction-workers")
            command.extend(("--transaction-quality-cpu", cpu, "--quiet-core-cpu", cpu,
                            "--quiet-core-busy-percent", "10", "--quiet-core-pressure", "5",
                            "--quiet-core-stable-samples", "10", "--quiet-timeout", "600",
                            "--paired-max-wait-fraction", "0.25", "--smt-sibling-max-busy-percent", "15"))
        attempt = 0
        while (log := args.output / f"{spec['id']}.{attempt}.log").exists():
            attempt += 1
        for retry in range(3):
            with log.open("x") as stream:
                process = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, timeout=2400 if "hosted_cpu" in spec or "diagnostic_hosted_cpu" in spec else 480)
            contents = log.read_text()
            if process.returncode == 0:
                break
            # Offline loopback sessions still start Mojang's asynchronous key request.
            diagnostics = contents.partition("RuntimeError: Unexpected server diagnostics:\n")[2].splitlines()
            key_request_failed = len(diagnostics) == 1 and "Failed to request Minecraft Services public key" in diagnostics[0]
            client_timed_out = args.calibrate and contents.rstrip().rpartition("\n")[2].startswith(
                "mc_testkit.bot.BotError: RecipeBaseline timed out waiting to receive the expected crafting result;")
            if retry == 2 or not (key_request_failed or client_timed_out):
                raise SystemExit(f"{spec['id']} exited {process.returncode}. See {log}")
            attempt += 1
            print(f"Retrying {spec['id']} after a transient failure. See {log}", flush=True)
            log = args.output / f"{spec['id']}.{attempt}.log"
        path = Path(re.search(r"Results: (.*?);", contents)[1])
        save(checkpoint, collect(path, spec))
        summarize(args.output, plan)
        print(f"Finished {spec['id']}", flush=True)
    if args.calibrate:
        summarize(args.output, plan)


if __name__ == "__main__":
    main()

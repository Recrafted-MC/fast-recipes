#!/usr/bin/env python3
"""Predeclared same-JVM, real-inventory AB/BA pilot; not a fixed-config release test."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "mc-tooling/mc-lab"))
from mc_lab.design import balanced_orders
from mc_lab.host import cpu_thread_siblings
from mc_lab.stats import assess_paired_precision, percent_change, summarize_paired_changes


def sha(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def collect(path, plan, run):
    rows = [json.loads(line) for line in (path / "windows.jsonl").read_text().splitlines()]
    if [row["batch"] for row in rows] != list(range(-30, 32)):
        raise RuntimeError("Incomplete paired transaction sequence")
    meta = json.loads((path / "run.json").read_text())
    gate = meta["quiet_core_gate"]
    if (not gate["quiet"] or gate["cpu"] != plan["cpu"] or gate["siblings"] != plan["siblings"]
            or gate["consecutive_quiet_samples"] < 10
            or meta["observed_transaction_affinity"] != {"server_thread": [plan["cpu"]], "jvm_leader": plan["workers"]}
            or meta["paired_transactions"] != plan["candidate_mode"]
            or meta["cache_entries"] != plan["capacity"]):
        raise RuntimeError("Paired transaction manifest mismatch")
    for row in rows:
        if row["candidate_first"] != ((row["batch"] % 2 == 0) == run["candidate_first"]):
            raise RuntimeError("Unexpected arm order")
        for arm, name in enumerate(("baseline", "candidate")):
            sample = row[name]
            if (sample["arm"] != arm or sample["mode"] != ("off" if arm == 0 else plan["candidate_mode"])
                    or sample["capacity"] != (1 if arm == 0 else plan["capacity"])
                    or sample["crafts"] != 72 or sample["menu_clicks"] != 15 or sample["cpu_ns"] <= 0
                    or sample["menu_cpu_ns"] <= 0 or sample["menu_allocated_bytes"] < 0
                    or sample["lookup_calls"] <= 0 or sample["max_wait_fraction"] != 0.25):
                raise RuntimeError("Unexpected measured arm result")
        if row["baseline"]["lookup_calls"] != row["candidate"]["lookup_calls"]:
            raise RuntimeError("Lookup invocation count changed")
    audit = json.loads((path / "arm-audit.json").read_text())
    if set(audit) != {"after_warmup", "after_measurement"} or audit["after_warmup"] != audit["after_measurement"]:
        raise RuntimeError("Arm isolation audit changed or missing")
    state = audit["after_warmup"]
    if state.get("production_lookup_absent") is not True or len(state["arms"]) != 2:
        raise RuntimeError("Invalid arm isolation audit")
    for arm, entry in enumerate(state["arms"]):
        mode = "off" if arm == 0 else plan["candidate_mode"]
        if any(entry.get(key) != value for key, value in {"arm": arm, "mode": mode,
                "capacity": 1 if arm == 0 else plan["capacity"], "lookup_present": mode != "off",
                "hashed_storage": mode == "adaptive-hashed"}.items()):
            raise RuntimeError("Arm isolation manifest mismatch")
    attempts = [row for row in rows if row["batch"] >= 0]
    selected = []
    for first in (False, True):
        selected += [row for row in attempts if row["quality_pass"] and row["candidate_first"] == first][:8]
    if len(selected) != 16:
        raise RuntimeError("Not enough balanced passing pairs")
    metrics = {}
    for metric in ("cpu_ns", "menu_cpu_ns", "menu_allocated_bytes", "wall_ns"):
        effects = [percent_change(row["candidate"][metric], row["baseline"][metric])
                   for row in selected if row["baseline"][metric] > 0]
        if len(effects) != 16:
            raise RuntimeError(f"Incomplete {metric} pairs")
        metrics[metric] = {"median_change_percent": median(effects), "changes_percent": effects,
                           "order_medians_percent": {"baseline_first": median(effects[:8]), "candidate_first": median(effects[8:])},
                           "baseline_median": median(row["baseline"][metric] for row in selected),
                           "candidate_median": median(row["candidate"][metric] for row in selected)}
    return {"id": run["id"], "result_path": str(path), "accepted_batches": sorted(row["batch"] for row in selected),
            "attempted_pairs": len(attempts), "rejected_pairs": sum(not row["quality_pass"] for row in attempts),
            "metrics": metrics, "arm_audit": audit, "datapack_sha256": meta["datapack_sha256"]}


def summarize(output, plan):
    runs = [json.loads((output / (run["id"] + ".json")).read_text()) for run in plan["runs"]
            if (output / (run["id"] + ".json")).exists()]
    complete = len(runs) == len(plan["runs"])
    if len({run["datapack_sha256"] for run in runs}) > 1:
        raise RuntimeError("Mixed datapacks")
    metrics = {}
    for metric in ("cpu_ns", "menu_cpu_ns", "menu_allocated_bytes", "wall_ns"):
        effects = [run["metrics"][metric]["median_change_percent"] for run in runs]
        order_effects = {order: [run["metrics"][metric]["order_medians_percent"][order] for run in runs]
                         for order in ("baseline_first", "candidate_first")}
        metrics[metric] = {"order_intervals": {order: summarize_paired_changes(values, confidence=0.90) for order, values in order_effects.items()},
                           "order_difference_interval": summarize_paired_changes([b - a for a, b in zip(order_effects["baseline_first"], order_effects["candidate_first"])], confidence=0.90),
                           "interval": summarize_paired_changes(effects, confidence=0.90),
                           "precision": assess_paired_precision(effects, [3, 5], quality_pass=complete)}
    save(output / "summary.json", {"diagnostic_only": True, "arm_isolation_verified": complete, "independent_jvms": len(runs), "complete": complete,
                                  "metrics": metrics, "runs": runs})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for flag in ("install", "packets", "mod", "probe"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--dataset", choices=("vanilla", "same-slots"), required=True)
    parser.add_argument("--candidate-mode", choices=("off", "adaptive-cache", "adaptive-hashed"), required=True)
    parser.add_argument("--capacity", type=int, choices=(1, 16), default=1)
    parser.add_argument("--benchmark-cpu", type=int, required=True)
    parser.add_argument("--blocks", type=int, default=12)
    parser.add_argument("--accept-eula", action="store_true", required=True)
    args = parser.parse_args()
    if args.blocks < 6 or args.blocks % 2 or (args.candidate_mode == "off" and args.capacity != 1):
        parser.error("Use an even number of at least six blocks; off calibration uses capacity one")
    siblings = cpu_thread_siblings(args.benchmark_cpu)
    workers = sorted(os.sched_getaffinity(0) - set(siblings))
    if len(siblings) != 2 or len(workers) < 2:
        parser.error("Require a two-thread measured core and at least two worker CPUs outside it")
    env = {**os.environ, "MC_LAB_CPUS": ",".join(f"{cpu}-{cpu}" for cpu in workers)}
    plan = {"dataset": args.dataset, "candidate_mode": args.candidate_mode, "capacity": args.capacity,
            "cpu": args.benchmark_cpu, "siblings": list(siblings), "workers": workers,
            "protocol": "crossover-v2-isolation-order", "warmup_pairs": 30, "scheduled_pairs": 32, "selected_pairs": 16, "crafts_per_arm": 72,
            "inputs": {"mod": sha(args.mod), "probe": sha(args.probe), "packets": sha(args.packets),
                       "launcher": sha(args.install / "fabric-server-launch.jar"),
                       "runner": sha(__file__), "harness": sha(ROOT / "benchmarks/server_baseline.py"),
                       "host": sha(ROOT.parent / "mc-tooling/mc-lab/mc_lab/host.py"),
                       "stats": sha(ROOT.parent / "mc-tooling/mc-lab/mc_lab/stats.py")},
            "runs": [{"id": f"pair-{index:02d}", "candidate_first": order[0] == "candidate"}
                     for index, order in enumerate(balanced_orders(("baseline", "candidate"), args.blocks, 263))]}
    args.output.mkdir(parents=True, exist_ok=True)
    plan_path = args.output / "plan.json"
    if plan_path.exists() and json.loads(plan_path.read_text()) != plan:
        raise SystemExit("Changed plan; use a new directory")
    save(plan_path, plan)
    for run in plan["runs"]:
        checkpoint = args.output / (run["id"] + ".json")
        if checkpoint.exists():
            continue
        command = [sys.executable, str(ROOT / "benchmarks/server_baseline.py"), "--accept-eula",
                   "--install", str(args.install.resolve()), "--packets", str(args.packets.resolve()),
                   "--mod", str(args.mod.resolve()), "--extra-mod", str(args.probe.resolve()),
                   "--dataset", args.dataset, "--lookup", "off", "--paired-transactions", args.candidate_mode,
                   "--cache-entries", str(args.capacity), "--mixed-crafting", "--mixed-shift-count", "64",
                   "--warmup", "30", "--trials", "32", "--transaction-quality-cpu", str(args.benchmark_cpu),
                   "--separate-transaction-workers", "--quiet-core-cpu", str(args.benchmark_cpu),
                   "--quiet-core-busy-percent", "10", "--quiet-core-pressure", "5",
                   "--quiet-core-stable-samples", "10", "--quiet-timeout", "600",
                   "--paired-max-wait-fraction", "0.25", "--smt-sibling-max-busy-percent", "15"]
        if run["candidate_first"]:
            command.append("--paired-candidate-first")
        attempt = 0
        while (log := args.output / f"{run['id']}.{attempt}.log").exists():
            attempt += 1
        with log.open("x") as stream:
            process = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=2400)
        if process.returncode:
            raise SystemExit(f"{run['id']} failed: {log}")
        match = re.search(r"Results: (.*?); console:", log.read_text())
        if not match:
            raise RuntimeError("Missing report path")
        save(checkpoint, collect(Path(match.group(1)), plan, run))
        summarize(args.output, plan)
        print(f"Finished {run['id']}", flush=True)
    summarize(args.output, plan)


if __name__ == "__main__":
    main()

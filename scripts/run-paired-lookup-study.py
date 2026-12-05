#!/usr/bin/env python3
"""Run a quiet-host, within-JVM paired lookup calibration or comparison."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "mc-tooling" / "mc-lab"))
from mc_lab.design import balanced_orders
from mc_lab.host import cpu_thread_siblings
from mc_lab.profile import LabConfig
from mc_lab.stats import assess_paired_precision, percent_change, summarize_paired_changes


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def save(path: Path, data) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def collect(log: Path, spec: dict, args) -> dict:
    contents = log.read_text()
    match = re.search(r"Results: (.*?); console:", contents)
    if not match:
        raise RuntimeError(f"Server report path is missing from {log}")
    report = Path(match.group(1))
    rows = [json.loads(line) for line in (report / "windows.jsonl").read_text().splitlines()]
    expected_batches = list(range(-args.warmup, args.trials))
    if [row["batch"] for row in rows] != expected_batches:
        raise RuntimeError(f"Unexpected or incomplete paired windows in {report}")
    attempted = [row for row in rows if row["batch"] >= 0]
    per_order = {True: [], False: []}
    for row in attempted:
        order = row["candidate_first"]
        if row["quality_pass"] and len(per_order[order]) < args.valid_trials // 2:
            per_order[order].append(row)
    if any(len(samples) != args.valid_trials // 2 for samples in per_order.values()):
        counts = {str(order): len(samples) for order, samples in per_order.items()}
        raise RuntimeError(f"Insufficient quality-passing paired windows by start order in {report}: {counts}")
    measured = sorted(per_order[True] + per_order[False], key=lambda row: row["batch"])
    if any(row["lookups_per_arm"] != spec["lookups_per_arm"] for row in measured):
        raise RuntimeError(f"Paired lookup count changed in {report}")
    if any(row["baseline_cpu_ns"] <= 0 or row["candidate_cpu_ns"] <= 0 for row in measured):
        raise RuntimeError(f"Invalid paired CPU counter in {report}")
    candidate_first = sum(row["candidate_first"] for row in measured)
    if candidate_first != args.valid_trials // 2:
        raise RuntimeError(f"Candidate order was not balanced in {report}: {candidate_first}/{args.valid_trials}")
    metadata = json.loads((report / "run.json").read_text())
    gate = metadata.get("quiet_core_gate")
    if (not gate or not gate["quiet"] or gate["cpu"] != args.benchmark_cpu
            or gate["siblings"] != list(cpu_thread_siblings(args.benchmark_cpu))
            or gate["max_busy_percent"] != args.quiet_core_busy_percent
            or gate["max_cpu_pressure_some_avg10"] != args.quiet_core_pressure
            or gate["stable_samples_required"] != args.quiet_core_stable_samples
            or gate["consecutive_quiet_samples"] < args.quiet_core_stable_samples):
        raise RuntimeError(f"Quiet-core gate missing or failed in {report}")
    if metadata["paired_lookup_probe"].get("baseline_mode") != ("combined" if args.candidate_mode.startswith("combined-to-") else "adaptive-cache" if args.candidate_mode.startswith(("adaptive-to-", "adaptive16-to-", "hashed16-to-")) else "off"):
        raise RuntimeError(f"Probe baseline did not match plan in {report}")
    if metadata["paired_lookup_probe"].get("trace") != args.trace or metadata["paired_lookup_probe"].get("capacity") != args.capacity:
        raise RuntimeError(f"Probe workload or cache capacity did not match plan in {report}")
    if metadata["lab"].get("cpus") != [args.benchmark_cpu]:
        raise RuntimeError(f"JVM CPU affinity did not match the single-core study plan in {report}")
    cache_replay = None
    if args.candidate_mode.startswith(("adaptive16-to-", "hashed16-to-")):
        fields = ("baseline_key_hits", "baseline_key_misses", "candidate_key_hits", "candidate_key_misses",
                  "baseline_admission_bypasses", "candidate_admission_bypasses",
                  "baseline_probation_replacements", "candidate_probation_replacements")
        replay = [tuple(row[key] for key in fields) for row in rows]
        if len(set(replay)) != 1 or (args.candidate_mode not in ("hashed16-to-admission", "hashed16-to-probation") and replay[0][:2] != replay[0][2:4]) or sum(replay[0][:2]) != sum(replay[0][2:4]) or replay[0][4] != 0 or replay[0][5] > replay[0][3] or replay[0][6] != 0 or not 0 <= replay[0][7] <= replay[0][3]:
            raise RuntimeError("Cache replay decisions differ")
        cache_replay = dict(zip(fields, replay[0]))
        if args.trace == "wide64-phase":
            for arm in ("baseline", "candidate"):
                key = f"{arm}_phase_sweep_misses"
                sweeps = [tuple(row[key]) for row in rows]
                if (len(set(sweeps)) != 1 or len(sweeps[0]) != 64
                        or any(not isinstance(n, int) or not 0 <= n <= 128 for n in sweeps[0])
                        or sum(sweeps[0]) != cache_replay[f"{arm}_key_misses"]):
                    raise RuntimeError(f"Invalid phase adaptation replay: {arm}")
                cache_replay[key] = list(sweeps[0])
    deltas = [percent_change(row["candidate_cpu_ns"], row["baseline_cpu_ns"]) for row in measured]
    return {
        "id": spec["id"],
        "cache_replay": cache_replay,
        "candidate_first_initially": spec["candidate_first"],
        "result_path": str(report),
        "quiet_core_gate": gate,
        "host_at_start": metadata["host"],
        "windows": len(measured),
        "attempted_windows": len(attempted),
        "rejected_windows": sum(not row["quality_pass"] for row in attempted),
        "accepted_batches": [row["batch"] for row in measured],
        "candidate_first_windows": candidate_first,
        "baseline_median_cpu_ns": statistics.median(row["baseline_cpu_ns"] for row in measured),
        "candidate_median_cpu_ns": statistics.median(row["candidate_cpu_ns"] for row in measured),
        "baseline_median_allocated_bytes_per_lookup": statistics.median(row["baseline_allocated_bytes"] / row["lookups_per_arm"] for row in measured),
        "candidate_median_allocated_bytes_per_lookup": statistics.median(row["candidate_allocated_bytes"] / row["lookups_per_arm"] for row in measured),
        "median_paired_change_percent": statistics.median(deltas),
        "p90_abs_window_change_percent": sorted(abs(delta) for delta in deltas)[
            max(0, int(0.9 * len(deltas) + 0.999999) - 1)],
        "paired_changes_percent": deltas,
        "quality_passes": sum(row["quality_pass"] for row in measured),
        "lookups_per_arm_per_window": spec["lookups_per_arm"],
        "smt_sibling_busy_p90_percent": sorted(
            row["smt_sibling_cpu_busy_percent"] for row in measured)[
                max(0, int(0.9 * len(measured) + 0.999999) - 1)],
        "total_lookups_per_arm": sum(row["lookups_per_arm"] for row in measured),
    }


def summarize(output: Path, plan: dict, args) -> None:
    runs = []
    for spec in plan["runs"]:
        checkpoint = output / f"{spec['id']}.json"
        if checkpoint.exists():
            runs.append(json.loads(checkpoint.read_text()))
    deltas = [run["median_paired_change_percent"] for run in runs]
    quality = len(runs) == len(plan["runs"]) and all(
        run["quality_passes"] == run["windows"] for run in runs)
    summary = {
        "candidate_mode": args.candidate_mode,
        "baseline_mode": "combined" if args.candidate_mode.startswith("combined-to-") else "adaptive-cache" if args.candidate_mode.startswith(("adaptive-to-", "adaptive16-to-", "hashed16-to-")) else "off",
        "trace": args.trace,
        "capacity": args.capacity,
        "dataset": args.dataset,
        "cpu_affinity": plan["cpu_affinity"],
        "independent_jvms": len(runs),
        "completed_jvms": len(runs),
        "all_window_quality_passed": quality,
        "paired_server_median_changes_percent": deltas,
        "precision_pm3_pm5": assess_paired_precision(deltas, [3, 5], quality_pass=quality),
        "paired_server_median_interval": summarize_paired_changes(deltas, confidence=0.90),
        "runs": runs,
    }
    save(output / "summary.json", summary)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for flag in ("install", "packets", "mod", "probe"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--candidate-mode", choices=("off", "combined", "hash-tree", "cache", "combined-cache", "adaptive-cache", "combined-to-combined", "combined-to-adaptive-cache", "adaptive-to-adaptive-cache", "adaptive16-to-adaptive-cache", "adaptive16-to-hashed", "hashed16-to-hashed", "hashed16-to-admission", "hashed16-to-probation", "combined-to-hashed", "adaptive-to-hashed", "combined-to-probation", "adaptive-to-probation"), default="off",
                        help="off runs an A/A precision pilot; adaptive-cache compares the index and cache")
    parser.add_argument("--trace", choices=("original", "alternating", "diverse", "wide32", "wide64", "wide64-burst", "wide64-hot", "wide64-mixed", "wide64-phase"), default="original")
    parser.add_argument("--capacity", type=int, choices=range(1, 17), default=1)
    parser.add_argument("--dataset", choices=("vanilla", "same-slots"), default="same-slots")
    parser.add_argument("--blocks", type=int, default=6, help="independent fresh JVMs")
    parser.add_argument("--trials", type=int, default=16,
                        help="maximum scheduled measured windows per JVM")
    parser.add_argument("--valid-trials", type=int, default=16,
                        help="quality-passing windows retained per JVM, balanced by start order")
    parser.add_argument("--warmup", type=int, default=30, help="paired warmup windows per JVM")
    parser.add_argument("--benchmark-cpu", type=int, default=14,
                        help="pin the JVM and server thread to this logical CPU")
    parser.add_argument("--allow-single-thread-topology", action="store_true",
                        help="hosted screening only: allow a guest exposing no SMT sibling")
    parser.add_argument("--quiet-core-busy-percent", type=float, default=10.0)
    parser.add_argument("--quiet-core-pressure", type=float, default=5.0)
    parser.add_argument("--quiet-core-stable-samples", type=int, default=10,
                        help="consecutive one-second quiet-core samples required before each server")
    parser.add_argument("--sibling-max-busy-percent", type=float, default=15.0)
    parser.add_argument("--max-wait-fraction", type=float, default=0.25)
    parser.add_argument("--quiet-timeout", type=float, default=600.0)
    parser.add_argument("--seed", type=int, default=263)
    parser.add_argument("--accept-eula", action="store_true", required=True)
    args = parser.parse_args()
    if (args.blocks < 2 or args.trials < 2 or args.trials % 2 or args.warmup < 0
            or args.valid_trials < 2 or args.valid_trials % 2 or args.valid_trials > args.trials):
        parser.error("blocks must be at least 2; scheduled and valid trials must be positive, even, and valid <= scheduled")
    if (args.benchmark_cpu < 0 or args.quiet_core_busy_percent < 0
            or args.quiet_core_pressure < 0 or args.sibling_max_busy_percent < 0
            or args.max_wait_fraction < 0 or args.max_wait_fraction > 1 or args.quiet_timeout <= 0):
        parser.error("CPU and quiet-core limits must be nonnegative and quiet timeout positive")
    if args.quiet_core_stable_samples < 1:
        parser.error("quiet-core stable sample count must be positive")
    siblings = cpu_thread_siblings(args.benchmark_cpu)
    if len(siblings) != 2 and not (len(siblings) == 1 and args.allow_single_thread_topology):
        parser.error(f"benchmark CPU {args.benchmark_cpu} has {len(siblings)} SMT siblings; expected a 2-thread core")
    smt_sibling = next((cpu for cpu in siblings if cpu != args.benchmark_cpu), None)
    args.output.mkdir(parents=True, exist_ok=True)
    orders = balanced_orders(("baseline-first", "candidate-first"), args.blocks, args.seed)
    repeats = 16384 if args.candidate_mode.startswith(("combined-to-", "adaptive-to-", "adaptive16-to-", "hashed16-to-")) else (1024 if args.dataset == "vanilla" else 128)
    trace_length = {"original": 13, "alternating": 16, "diverse": 16, "wide32": 32, "wide64": 64, "wide64-burst": 256, "wide64-hot": 128, "wide64-mixed": 256, "wide64-phase": 1024}[args.trace]
    if args.trace.startswith("wide"):
        if not args.candidate_mode.startswith(("combined-to-", "adaptive-to-", "adaptive16-to-", "hashed16-to-")):
            parser.error("wide traces require optimized-versus-optimized modes")
        repeats = 262144 // trace_length
    lookups = trace_length * repeats
    spec_runs = []
    for block, order in enumerate(orders):
        spec_runs.append({
            "id": f"{args.dataset}-{args.candidate_mode}-{block:02d}",
            "block": block,
            "candidate_first": order[0] == "candidate-first",
            "lookups_per_arm": lookups,
        })
    inputs = {
        "experiment": sha256(args.mod),
        "lookup_probe": sha256(args.probe),
        "server_harness": sha256(ROOT / "benchmarks/server_baseline.py"),
        "mc_lab_host": sha256(ROOT.parent / "mc-tooling/mc-lab/mc_lab/host.py"),
        "runner": sha256(Path(__file__)),
        "packets": sha256(args.packets),
        "launcher": sha256(args.install / "fabric-server-launch.jar"),
    }
    plan = {
        "purpose": "Within-JVM paired A/A calibration before the same-server lookup comparison.",
        "candidate_mode": args.candidate_mode,
        "baseline_mode": "combined" if args.candidate_mode.startswith("combined-to-") else "adaptive-cache" if args.candidate_mode.startswith(("adaptive-to-", "adaptive16-to-", "hashed16-to-")) else "off",
        "trace": args.trace,
        "capacity": args.capacity,
        "dataset": args.dataset,
        "recipe_pack": "deterministic 10,000-recipe same-slots pack" if args.dataset == "same-slots" else "built-in recipes",
        "blocks": args.blocks,
        "warmup_windows_per_jvm": args.warmup,
        "scheduled_measured_windows_per_jvm": args.trials,
        "valid_windows_per_jvm": args.valid_trials,
        "quality_sample_selection": (f"retain the first {args.valid_trials // 2} quality-passing windows"
                                     " from each start order; retain every rejected attempt in raw data"),
        "orders_balanced_across_jvms": [run["candidate_first"] for run in spec_runs],
        "within_jvm_order": "alternate baseline and candidate every 8 repeats within each window; initial chunk order balanced across windows",
        "within_jvm_chunk_repeats": 8,
        "quiet_core_gate": {"cpu": args.benchmark_cpu, "siblings": list(siblings),
                             "max_busy_percent": args.quiet_core_busy_percent,
                             "max_cpu_pressure_some_avg10": args.quiet_core_pressure,
                             "consecutive_samples_required": args.quiet_core_stable_samples,
                             "sample_seconds": 1.0,
                             "timeout_seconds": args.quiet_timeout,
                             "failure": "stop without starting Minecraft if the physical-core gate times out"},
        "cpu_affinity": {"jvm": [args.benchmark_cpu], "server_thread": args.benchmark_cpu,
                         "smt_sibling_monitored": smt_sibling,
                         "topology": "single-exposed-thread-screening" if smt_sibling is None else "two-exposed-threads"},
        "window_quality": {"max_server_thread_runqueue_wait_fraction": args.max_wait_fraction,
                            "max_smt_sibling_busy_percent": args.sibling_max_busy_percent},
        "perf_counters": {"cycles": "not enabled; checked separately and requires host permission",
                           "instructions": "not enabled; checked separately and requires host permission"},
        "lookups_per_arm_per_window": lookups,
        "repeats_per_window": repeats,
        "inputs": inputs,
        "mc_lab": LabConfig.from_env(environ={**os.environ, "MC_LAB_CPUS": f"{args.benchmark_cpu}-{args.benchmark_cpu}"}).as_dict(),
        "runs": spec_runs,
    }
    plan_file = args.output / "plan.json"
    if plan_file.exists() and json.loads(plan_file.read_text()) != plan:
        raise SystemExit("Existing plan differs. Use a new study directory for changed inputs.")
    save(plan_file, plan)
    env = {**os.environ, "MC_LAB_CPUS": f"{args.benchmark_cpu}-{args.benchmark_cpu}"}
    for spec in spec_runs:
        checkpoint = args.output / f"{spec['id']}.json"
        if checkpoint.exists():
            continue
        command = [
            sys.executable, str(ROOT / "benchmarks/server_baseline.py"), "--accept-eula",
            "--install", str(args.install.resolve()), "--mod", str(args.mod.resolve()),
            "--packets", str(args.packets.resolve()), "--dataset", args.dataset,
            "--lookup", "off", "--lookup-probe", "--extra-mod", str(args.probe.resolve()),
            "--paired-lookup-mode", args.candidate_mode, "--paired-trace", args.trace,
            "--cache-entries", str(args.capacity),
            "--warmup", str(args.warmup), "--trials", str(args.trials),
            "--server-thread-cpu", str(args.benchmark_cpu), "--quiet-core-cpu", str(args.benchmark_cpu),
            "--quiet-core-busy-percent", str(args.quiet_core_busy_percent),
            "--quiet-core-pressure", str(args.quiet_core_pressure),
            "--quiet-core-stable-samples", str(args.quiet_core_stable_samples),
            "--smt-sibling-max-busy-percent", str(args.sibling_max_busy_percent),
            "--paired-max-wait-fraction", str(args.max_wait_fraction),
            "--quiet-timeout", str(args.quiet_timeout),
        ]
        if spec["candidate_first"]:
            command.append("--paired-candidate-first")
        attempt = 0
        while (log := args.output / f"{spec['id']}.{attempt}.log").exists():
            attempt += 1
        with log.open("x") as stream:
            process = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                     timeout=args.quiet_timeout + 1800)
        if process.returncode:
            raise SystemExit(f"{spec['id']} exited {process.returncode}. See {log}")
        result = collect(log, spec, args)
        save(checkpoint, result)
        summarize(args.output, plan, args)
        print(f"Finished {spec['id']}; core gate wait {result['quiet_core_gate']['waited_seconds']:.1f}s", flush=True)
    summarize(args.output, plan, args)


if __name__ == "__main__":
    main()

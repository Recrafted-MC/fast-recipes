#!/usr/bin/env python3
"""R-008 intensity/duration feasibility, not A/A qualification or treatment."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
SOURCE = json.loads((HERE.parent / "docs/research/evidence/r008-furnace-aa-v3-recovery-source.json").read_text())
PROTOCOL = "r008-furnace-intensity-v1"
POPULATIONS = (96, 192, 384, 768)
ORDER = (96, 384, 192, 768)
SEGMENTS = 8
TICKS = 10125
GROUP_SIZES = (1, 2, 4)
PREFIX_SIZES = (1, 2, 4, 8)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def schedule():
    return [{"population": n, "block": block, "pair": POPULATIONS.index(n)}
            for block, order in enumerate((ORDER, ORDER[::-1])) for n in order]


def positions(n):
    require(n in POPULATIONS, "Unsupported population")
    return tuple(f"{x} {200 + 2 * layer} {z}" for layer in range(n // 96)
                 for x in range(2, 14) for z in range(2, 10))


def configure(module, population):
    # Only a newly loaded private module instance is configured; frozen v3
    # source files and v3 artifacts are not changed.
    require(module.PROTOCOL in ("r008-furnace-aa-v3", PROTOCOL), "Unexpected base protocol")
    module.PROTOCOL = PROTOCOL
    module.POPULATION = population
    module.MEASUREMENT_SEGMENTS = SEGMENTS
    module.MEASURE_TICKS = SEGMENTS * TICKS
    require(module.MEASURE_SEGMENT_TICKS == TICKS
            and module.WARMUP_TICKS == 4050 and module.RECHARGE_TICKS == 2000
            and module.STABILITY_PROBE_MAX == 8 and module.STABILITY_CONSECUTIVE == 3
            and module.STABILITY_RANGE_LIMIT_PERCENT == 3.0
            and module.MEASUREMENT_STATIONARITY_LIMIT_PERCENT == 5.0,
            "Base protocol gates changed")


def directory(root, cell):
    return root / f"p{cell['population']}-b{cell['block']}"


def rate(windows):
    require(bool(windows), "Empty CPU group")
    return sum(w["cpu_ns"] for w in windows) / sum(w["elapsed_ticks"] for w in windows)


def relative_range(values):
    return 100 * (max(values) - min(values)) / median(values)


def duration_metrics(windows):
    require(len(windows) == SEGMENTS, "Expected eight primary windows")
    for i, window in enumerate(windows):
        require(window["index"] == i and window["phase"] == "measurement"
                and window["requested_ticks"] == TICKS
                and window["elapsed_ticks"] in (TICKS, TICKS + 1)
                and type(window["cpu_ns"]) is int and window["cpu_ns"] > 0,
                "Invalid primary window")
        require(math.isclose(window["cpu_ns_per_game_tick"], rate([window]), rel_tol=0, abs_tol=0.01),
                "Incorrect window normalization")
    groups = {}
    for size in GROUP_SIZES:
        chunks = [windows[i:i + size] for i in range(0, SEGMENTS, size)]
        rates = [rate(chunk) for chunk in chunks]
        groups[str(size)] = {
            "requested_ticks_per_group": size * TICKS,
            "groups": len(chunks), "cpu_ns_per_tick": rates,
            "relative_range_percent": relative_range(rates),
            "cpu_seconds_per_group": [sum(w["cpu_ns"] for w in chunk) / 1e9 for chunk in chunks],
        }
    return {"groups": groups, "prefix_cpu_ns_per_tick": {str(n): rate(windows[:n]) for n in PREFIX_SIZES},
            "total_cpu_seconds": sum(w["cpu_ns"] for w in windows) / 1e9,
            "elapsed_ticks": sum(w["elapsed_ticks"] for w in windows)}


def gate_rejection(error):
    message = str(error)
    if isinstance(error, ValueError) and message.startswith("JVM did not reach 3.0% stability within 8 probes"):
        return "stability-rejected"
    if isinstance(error, ValueError) and message.startswith("Primary measurement windows are non-stationary:"):
        return "stationarity-rejected"
    return None


def configure_runner():
    runner = load("intensity_runner", "run-furnace-aa-calibration.py")
    return runner


def fixture_test():
    from types import SimpleNamespace
    runner = configure_runner()
    with TemporaryDirectory() as temporary:
        for n in POPULATIONS:
            world = Path(temporary) / str(n)
            configure(runner, n)
            runner.fixture.POSITIONS = positions(n)
            runner.fixture.install_fixture(world, 0)
            digest = runner.write_timing_functions(SimpleNamespace(world=world))
            functions = world / "datapacks" / runner.fixture.NAMESPACE / "data" / runner.fixture.NAMESPACE / "function"
            for name, multiplier in (("place", 1), ("remove", 2), ("load_preheat", 3),
                                     ("load_invalid", 2), ("recharge", 3),
                                     ("check_invalid", 3), ("check_preheat", 3), ("check_recharge", 3)):
                count = len((functions / (name + ".mcfunction")).read_text().splitlines())
                require(count == n * multiplier, f"Wrong {name} command count: {count}")
            if n == 96:
                require(digest == SOURCE["fixture_sha256"], "96-furnace fixture drift")
            print(f"Fixture {n}: {digest}", flush=True)


def run_campaign(args):
    runner = configure_runner()
    recovery = load("intensity_recovery_checks", "check-furnace-aa-v3-recovery.py")
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    args.install = args.install.resolve()
    args.recover_affinity = True
    os.environ["MC_TEST_PROTOCOL_VERSION"] = "777"
    physical = set(runner.cpu_thread_siblings(args.cpu))
    workers = set(os.sched_getaffinity(0))
    require(len(physical) == 2 and len(workers) >= 2 and not physical & workers,
            "Controller/measurement affinity overlap")
    lab = runner.fixture.LabConfig.from_env()
    options, lab_audit = runner.audited_lab_options(lab)
    packets = runner.fixture.PacketIds.load(args.packets)
    inputs = {k: runner.sha256(p) for k, p in {
        "fast-recipes.jar": args.mod, "lithium.jar": args.lithium,
        "minecraft-server.jar": args.install / "minecraft-server.jar",
        "fabric-server-launch.jar": args.install / "fabric-server-launch.jar",
        "packets.json": args.packets}.items()}
    require(inputs == SOURCE["inputs"] and os.environ.get("MC_TOOLING_SHA") == SOURCE["tooling_sha"],
            "Original production/tooling identity differs")
    plan = {"protocol": PROTOCOL, "diagnostic_only": True, "treatment_authorized": False,
            "schedule": schedule(), "inputs": inputs, "mc_tooling_sha": SOURCE["tooling_sha"],
            "runner": runner.runner_identity(), "cpu": args.cpu, "physical": sorted(physical),
            "workers": sorted(workers), "segments": SEGMENTS, "ticks_per_segment": TICKS,
            "configuration": runner.contract.CONFIGURATION, "lab_config_audit": lab_audit}
    save(root / "plan.json", plan)
    for cell in schedule():
        n, block, pair = cell["population"], cell["block"], cell["pair"]
        out = directory(root, cell)
        out.mkdir()
        configure(runner, n)
        configure(runner.contract, n)
        runner.fixture.POSITIONS = positions(n)
        save(out / "cell.json", {**cell, "positions": list(runner.fixture.POSITIONS)})
        print(f"Starting {n} furnaces, block {block}", flush=True)
        try:
            result = runner.run_one(args, options, lab_audit, packets, pair, block,
                                    args.cpu, physical, workers, out)
            runner.contract.check_run(result, pair, block)
            for window in [p["measurement"] for p in result["stability"]["probes"]] + result["measurement"]["segments"]:
                recovery.audit_window(result, window)
        except Exception as error:
            status = gate_rejection(error)
            save(out / "outcome.json", {"status": status or "infrastructure-failed", "error": repr(error)})
            if status is None:
                raise
            print(f"{n}/{block}: {status}: {error}", flush=True)
        else:
            save(out / "outcome.json", {"status": "accepted"})
            print(f"{n}/{block}: accepted", flush=True)


def check_raw_window(window, n, plan, recovery, phase, index):
    require(window["phase"] == phase and window["index"] == index
            and window["requested_ticks"] == TICKS and window["elapsed_ticks"] in (TICKS, TICKS + 1)
            and type(window["cpu_ns"]) is int and window["cpu_ns"] > 0
            and type(window["wall_ns"]) is int and window["wall_ns"] > 0
            and math.isclose(window["cpu_ns_per_game_tick"], rate([window]), rel_tol=0, abs_tol=.01),
            "Invalid progress-window timing")
    w = window["window"]
    require(w["quality_pass"] is True and w["clock"] == "linux_schedstat_ns"
            and w["cpu_ns"] == window["cpu_ns"] and w["wall_ns"] == window["wall_ns"]
            and w["cgroup_throttled"] == 0 and 0 <= w["runqueue_wait_fraction"] <= .25,
            "Invalid progress-window quality")
    require(window["furnace_after"]["verified_furnaces"] == n
            and window["furnace_after"]["verified_fuel_slot_count"] == 1, "Invalid furnace progress")
    before = window["tasks_before"]["jvm"]
    server = [int(tid) for tid, task in before["tasks"].items()
              if task["name"] == "Server thread" and task["affinity"] == [plan["cpu"]]]
    require(len(server) == 1, "Cannot identify pinned server thread")
    recovery.audit_window({"tid": server[0], "cpu": plan["cpu"], "workers": plan["workers"]}, window)
    f = window["cpu_frequency"]
    observations = [f["before"], *f["samples"], f["after"]]
    require(f["cpu"] == plan["cpu"] and all(x["cpu"] == plan["cpu"] for x in observations)
            and any(x["frequency_khz"] is not None for x in observations), "Missing progress frequency")
    return before["pid"], server[0]


def verify_campaign(root, output):
    spec = load("intensity_spec", "furnace-aa-calibration-spec.py")
    recovery = load("intensity_raw_checks", "check-furnace-aa-v3-recovery.py")
    report = {"protocol": PROTOCOL, "diagnostic_only": True, "treatment_authorized": False,
              "complete_schedule": False, "cells": [], "population_summary": {}, "errors": []}
    try:
        plan = read(root / "plan.json")
        require(plan["protocol"] == PROTOCOL and plan["schedule"] == schedule()
                and plan["diagnostic_only"] is True and plan["treatment_authorized"] is False
                and plan["segments"] == SEGMENTS and plan["ticks_per_segment"] == TICKS
                and plan["inputs"] == SOURCE["inputs"] and plan["mc_tooling_sha"] == SOURCE["tooling_sha"]
                and plan["configuration"] == spec.CONFIGURATION, "Wrong feasibility plan")
        report["runner"] = plan["runner"]
        require(plan["runner"]["machine"]["boot_id"], "Missing boot identity")
        require(plan["cpu"] in plan["physical"] and len(plan["physical"]) == 2
                and len(plan["workers"]) >= 2 and not set(plan["physical"]) & set(plan["workers"]),
                "Wrong core topology")
        sessions = set()
        pids = set()
        fixture_hashes = {}
        args_reference = None
        for cell in schedule():
            n, block, pair = cell["population"], cell["block"], cell["pair"]
            out = directory(root, cell)
            row = {**cell}
            report["cells"].append(row)
            try:
                require(read(out / "cell.json") == {**cell, "positions": list(positions(n))}, "Wrong cell geometry")
                outcome = read(out / "outcome.json")
                row.update(outcome)
                status = row["status"]
                configure(spec, n)
                progress = read(out / f"stability-progress-{block}.json")
                require(progress["protocol"] == PROTOCOL and progress["pair"] == pair
                        and progress["replicate"] == block, "Wrong progress identity")
                probes = progress["probes"]
                require(3 <= len(probes) <= 8, "Wrong probe count")
                row["probe_count"] = len(probes)
                row["last_probe_range_percent"] = relative_range([rate([p["measurement"]]) for p in probes[-3:]])
                identities = {check_raw_window(p["measurement"], n, plan, recovery, "stability", i)
                              for i, p in enumerate(probes)}
                require(len(identities) == 1, "Probe JVM changed")
                pid, tid = next(iter(identities))
                require(pid not in pids, "Reused JVM PID")
                pids.add(pid)
                console = out / f"console-{block}.log"
                console_text = console.read_text(errors="replace")
                require("Loading Minecraft 26.3 with Fabric Loader 0.20.1" in console_text,
                        "Unexpected server/loader in archived console")
                if status == "stability-rejected":
                    require(len(probes) == 8 and progress["accepted"] is False
                            and row["last_probe_range_percent"] > 3
                            and not (out / f"run-{block}.json").exists()
                            and not (out / f"measurement-progress-{block}.json").exists(),
                            "Misclassified stability rejection")
                    continue
                require(status in ("accepted", "stationarity-rejected")
                        and progress["accepted"] is True and row["last_probe_range_percent"] <= 3,
                        "Unexpected cell status or stability result")
                primary = read(out / f"measurement-progress-{block}.json")
                require(primary["protocol"] == PROTOCOL and primary["pair"] == pair
                        and primary["replicate"] == block, "Wrong primary progress identity")
                windows = primary["segments"]
                require(all(check_raw_window(w, n, plan, recovery, "measurement", i) == (pid, tid)
                            for i, w in enumerate(windows)), "Primary JVM changed")
                row["duration"] = duration_metrics(windows)
                spread = row["duration"]["groups"]["1"]["relative_range_percent"]
                require(math.isclose(primary["stationarity"]["relative_range_percent"], spread,
                                     rel_tol=0, abs_tol=.01), "Wrong primary stationarity")
                if status == "stationarity-rejected":
                    require(spread > 5 and not (out / f"run-{block}.json").exists(),
                            "Misclassified stationarity rejection")
                    row["duration_use"] = "rejected diagnostic only; no complete end-state record"
                    continue
                run = spec.check_run(read(out / f"run-{block}.json"), pair, block)
                require(run["measurement"]["segments"] == windows and run["stability"]["probes"] == probes
                        and run["pid"] == pid and run["tid"] == tid and run["runner"] == plan["runner"]
                        and run["cpu"] == plan["cpu"] and run["workers"] == plan["workers"]
                        and run["physical"] == plan["physical"]
                        and run["inputs"] == {k: plan["inputs"][k] for k in ("fast-recipes.jar", "lithium.jar")}
                        and run["lab_config_audit"] == plan["lab_config_audit"]
                        and run["console_sha256"] == spec.hash_file(console)
                        and run["server_process_audit"] == read(out / f"runtime-audit-{block}.json"),
                        "Accepted run evidence mismatch")
                require(run["session"] not in sessions, "Reused session")
                sessions.add(run["session"])
                if args_reference is None:
                    args_reference = run["jvm_args"]
                require(run["jvm_args"] == args_reference, "JVM flags changed")
                require(fixture_hashes.setdefault(n, run["fixture_sha256"]) == run["fixture_sha256"],
                        "Same population fixture drift")
                if n == 96:
                    require(run["fixture_sha256"] == SOURCE["fixture_sha256"], "96-furnace fixture drift")
                row["duration_use"] = "accepted diagnostic; not calibration"
            except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
                row["verification_error"] = str(error)
                report["errors"].append(f"{n}/{block}: {error}")
        require(len(set(fixture_hashes.values())) == len(fixture_hashes), "Different populations share fixture hash")
        for n in POPULATIONS:
            rows = [r for r in report["cells"] if r["population"] == n]
            accepted = [r for r in rows if r.get("status") == "accepted" and not r.get("verification_error")]
            entry = {"accepted_jvms": len(accepted), "statuses": [r.get("status") for r in rows]}
            if accepted:
                entry["median_cpu_ns_per_tick"] = median(r["duration"]["prefix_cpu_ns_per_tick"]["8"] for r in accepted)
            if len(accepted) == 2:
                a, b = [r["duration"]["prefix_cpu_ns_per_tick"] for r in accepted]
                entry["second_vs_first_percent_by_prefix"] = {str(k): 100 * (b[str(k)] / a[str(k)] - 1) for k in PREFIX_SIZES}
            report["population_summary"][str(n)] = entry
        report["complete_schedule"] = not report["errors"] and len(report["cells"]) == len(schedule())
    except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
        report["errors"].append(str(error))
    save(output, report)
    print(json.dumps({k: report[k] for k in ("complete_schedule", "population_summary", "errors")}), flush=True)
    require(report["complete_schedule"], "Incomplete/invalid feasibility evidence; treatment remains blocked")


class Tests(unittest.TestCase):
    def test_geometry_and_order(self):
        plan = schedule()
        self.assertEqual([c["population"] for c in plan[:4]], [c["population"] for c in plan[4:]][::-1])
        for n in POPULATIONS:
            p = positions(n)
            self.assertEqual(len(p), len(set(p)))
            self.assertEqual(len(p), n)
            self.assertTrue(all(0 <= int(x.split()[0]) < 16 and 0 <= int(x.split()[2]) < 16 for x in p))
            self.assertEqual(p[:96], positions(96))

    def test_duration_weighted_and_disjoint(self):
        windows = [{"index": i, "phase": "measurement", "requested_ticks": TICKS,
                    "elapsed_ticks": TICKS + i % 2, "cpu_ns": (TICKS + i % 2) * (100 + i),
                    "cpu_ns_per_game_tick": 100 + i} for i in range(8)]
        metrics = duration_metrics(windows)
        self.assertEqual([metrics["groups"][str(k)]["groups"] for k in GROUP_SIZES], [8, 4, 2])
        self.assertAlmostEqual(metrics["groups"]["2"]["cpu_ns_per_tick"][0], rate(windows[:2]))
        self.assertAlmostEqual(metrics["prefix_cpu_ns_per_tick"]["8"], rate(windows))
        windows[0]["cpu_ns_per_game_tick"] = 99
        with self.assertRaises(ValueError):
            duration_metrics(windows)

    def test_rejection_is_not_infrastructure(self):
        self.assertEqual(gate_rejection(ValueError("Primary measurement windows are non-stationary: 5.144%")),
                         "stationarity-rejected")
        self.assertEqual(gate_rejection(ValueError("JVM did not reach 3.0% stability within 8 probes")),
                         "stability-rejected")
        self.assertIsNone(gate_rejection(ValueError("Affinity violations: []")))
        self.assertIsNone(gate_rejection(RuntimeError("Primary measurement windows are non-stationary: 5.144%")))

    def test_frozen_module_isolation(self):
        v3 = load("test_frozen_v3", "furnace-aa-calibration-spec.py")
        study = load("test_intensity_spec", "furnace-aa-calibration-spec.py")
        configure(study, 768)
        self.assertEqual((v3.PROTOCOL, v3.POPULATION, v3.MEASURE_TICKS), ("r008-furnace-aa-v3", 96, 40500))
        self.assertEqual((study.PROTOCOL, study.POPULATION, study.MEASURE_TICKS), (PROTOCOL, 768, 81000))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("test")
    sub.add_parser("fixture-test")
    run = sub.add_parser("run")
    for name in ("install", "packets", "mod", "lithium", "output"):
        run.add_argument("--" + name, type=Path, required=True)
    run.add_argument("--cpu", type=int, required=True)
    run.add_argument("--accept-eula", action="store_true", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("root", type=Path)
    verify.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "test":
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Tests)
        if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
            raise SystemExit(1)
    elif args.command == "fixture-test":
        fixture_test()
    elif args.command == "run":
        run_campaign(args)
    else:
        verify_campaign(args.root, args.output)


if __name__ == "__main__":
    main()

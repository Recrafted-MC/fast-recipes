#!/usr/bin/env python3
"""One-JVM environment diagnostic using the existing focused A/A driver.

The frozen v1 campaign is not modified. All host gates are inherited.
Affinity snapshots and raw CPU tick records are outside focused timing.
"""
import argparse
import json
import os
from pathlib import Path
import time

import focused_calibration as base

PROTOCOL = "r007m-focused-environment-v1"
WARMUP = 32
TRIALS = 12


def task_snapshot(pid):
    tasks = {}
    vanished = []
    for entry in sorted((Path("/proc") / str(pid) / "task").iterdir(), key=lambda p: int(p.name)):
        tid = int(entry.name)
        try:
            affinity = sorted(os.sched_getaffinity(tid))
            stat = (entry / "stat").read_text()
            end = stat.rindex(")")
            fields = stat[end + 2:].split()
            # After comm, field 3 is at index 0; field 39 is processor.
            cpu = int(fields[36])
            sched = [int(x) for x in (entry / "schedstat").read_text().split()]
            tasks[str(tid)] = {"name": stat[stat.index("(")+1:end], "affinity": affinity,
                               "last_cpu": cpu, "runtime_ns": sched[0]}
        except (FileNotFoundError, ProcessLookupError):
            vanished.append(tid)
    return {"pid": pid, "tasks": tasks, "vanished": vanished}


def cpu_snapshot(cpus):
    keys = {f"cpu{cpu}" for cpu in cpus}
    now = time.monotonic_ns()
    rows = {}
    for line in Path("/proc/stat").read_text().splitlines():
        fields = line.split()
        if fields and fields[0] in keys:
            rows[fields[0]] = [int(x) for x in fields[1:]]
    if set(rows) != keys:
        raise RuntimeError("Missing raw CPU counters")
    return {"monotonic_ns": now, "ticks": rows}


def audit(controller, jvm, tid, cpu, physical, workers):
    violations = []
    for kind, snapshot in (("controller", controller), ("jvm", jvm)):
        for task, data in snapshot["tasks"].items():
            affinity = set(data["affinity"])
            if kind == "jvm" and int(task) == tid:
                allowed = {cpu}
            else:
                allowed = set(workers)
            if not affinity or not affinity <= allowed:
                violations.append({"kind":kind,"tid":int(task),"name":data["name"],
                                   "affinity":data["affinity"],"allowed":sorted(allowed)})
    if str(tid) not in jvm["tasks"]:
        violations.append({"kind":"jvm","tid":tid,"name":"missing server thread"})
    return violations


def main(*, protocol=PROTOCOL, warmup=WARMUP, trials=TRIALS, blocks=(0,)):
    # Read only our diagnostic restrictions; base.main parses the original CLI.
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--cpu", type=int, required=True)
    p.add_argument("--block", type=int, required=True)
    p.add_argument("--output", type=Path, required=True)
    args, _ = p.parse_known_args()
    if args.block not in blocks:
        raise SystemExit("Block outside authorized schedule")
    physical = set(base.cpu_thread_siblings(args.cpu))
    initial = set(os.sched_getaffinity(0))
    workers = initial - physical
    if len(physical) != 2 or len(workers) < 2:
        raise SystemExit("Need one measured physical core and at least two worker CPUs")
    # Pin before creating the client or any JVM threads. The workflow also
    # restricts the shell and tee; this explicitly covers direct CLI use.
    os.sched_setaffinity(0, workers)
    if set(os.sched_getaffinity(0)) != workers:
        raise RuntimeError("Controller pinning failed")
    base.PROTOCOL = protocol
    base.WARMUP = warmup
    base.TRIALS = trials
    original_window = base.arm_window
    original_counters = base.read_cpu_counters

    def window(server, player, thread, sibling, workload, arm, label):
        before = {"controller":task_snapshot(os.getpid()),"jvm":task_snapshot(thread.pid)}
        records = []
        def capture(cpus):
            raw = cpu_snapshot(physical)
            counters = original_counters(cpus)
            raw["helper_repr"] = repr(counters)
            records.append(raw)
            return counters
        # Capture at the existing two quality-counter reads, not in Java.
        base.read_cpu_counters = capture
        try:
            result = original_window(server,player,thread,sibling,workload,arm,label)
        finally:
            base.read_cpu_counters = original_counters
        after = {"controller":task_snapshot(os.getpid()),"jvm":task_snapshot(thread.pid)}
        if len(records) != 2:
            raise RuntimeError("Wrong number of CPU-counter snapshots")
        violations = {k:audit(v["controller"],v["jvm"],thread.tid,args.cpu,physical,workers)
                      for k,v in (("before",before),("after",after))}
        result["environment"] = {"cpu":args.cpu,"physical":sorted(physical),"workers":sorted(workers),
                                 "raw_cpu":records,"tasks_before":before,"tasks_after":after,
                                 "violations":violations}
        # Host-quality gate stays exactly v1. Affinity audit is an additional
        # diagnostic result, not an excuse to relabel any rejected sample.
        print(json.dumps({"environment_window":label,"busy":result["sibling_busy_percent"],
                          "quality_pass":result["quality_pass"],"violations":violations}),flush=True)
        return result

    base.arm_window = window
    base.main()
    (args.output/"environment.json").write_text(json.dumps({
        "protocol":protocol,"controller_pid":os.getpid(),"initial_affinity":sorted(initial),
        "controller_affinity":sorted(os.sched_getaffinity(0)),"physical":sorted(physical),
        "workers":sorted(workers),"cpu":args.cpu,"diagnostic_only":True},indent=2)+"\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""R-008 intensity/duration feasibility, not A/A qualification or treatment."""
import argparse
import importlib.util
import json
import math
import os
import shutil
from uuid import uuid4
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
SOURCE = json.loads((HERE.parent / "docs/research/evidence/r008-furnace-aa-v3-recovery-source.json").read_text())
PROTOCOL = "r008-furnace-intensity-v2"
POPULATIONS = (96, 192, 384, 768)
ORDER = (96, 384, 192, 768)
SEGMENTS = 8
TICKS = 10125
RECHARGE_TICKS = 20
FUEL_CAPACITY = 16000
READY_MIN = 15970
WARMUP_TICKS = 4050
SMOKE_CYCLES = 16
FUEL_POLICY = {"reset": "lit_time_remaining:0", "recharge_ticks": RECHARGE_TICKS,
               "ready_min": READY_MIN, "ready_max": FUEL_CAPACITY,
               "max_window_ticks": WARMUP_TICKS + 1 + TICKS + 1,
               "smoke_cycles": SMOKE_CYCLES}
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
            and module.WARMUP_TICKS == WARMUP_TICKS and module.RECHARGE_TICKS in (2000, RECHARGE_TICKS)
            and module.STABILITY_PROBE_MAX == 8 and module.STABILITY_CONSECUTIVE == 3
            and module.STABILITY_RANGE_LIMIT_PERCENT == 3.0
            and module.MEASUREMENT_STATIONARITY_LIMIT_PERCENT == 5.0,
            "Base protocol gates changed")
    module.RECHARGE_TICKS = RECHARGE_TICKS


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
    base_write = runner.write_timing_functions
    base_function = runner.function
    runner.fuel_audit_path = None

    def write_timing_functions(server):
        base_digest = base_write(server)
        if runner.POPULATION == 96:
            require(base_digest == SOURCE["fixture_sha256"], "Unmodified 96-furnace fixture drift")
        pack = server.world / "datapacks" / runner.fixture.NAMESPACE
        functions = pack / "data" / runner.fixture.NAMESPACE / "function"
        recharge = (functions / "recharge.mcfunction").read_text().splitlines()
        require(len(recharge) == 3 * runner.POPULATION, "Base recharge commands changed")
        fixed = []
        reset = []
        for i, pos in enumerate(runner.fixture.POSITIONS):
            fixed.extend((f"data merge block {pos} {{lit_time_remaining:0}}",
                          *recharge[i * 3:i * 3 + 3]))
            reset.append(
                f'execute if data block {pos} {{lit_time_remaining:0}} '
                f'if data block {pos} Items[{{Slot:0b,id:"minecraft:raw_iron",count:64}}] '
                f'if data block {pos} Items[{{Slot:1b,id:"minecraft:coal_block",count:2}}] '
                f'unless data block {pos} Items[{{Slot:2b}}] '
                'run scoreboard players add verified fr_furnaces 1')
        (functions / "recharge.mcfunction").write_text("\n".join(fixed) + "\n")
        (functions / "check_reset.mcfunction").write_text("\n".join(reset) + "\n")
        invalid = (functions / "check_invalid.mcfunction").read_text()
        require(invalid.count("matches 1.. run") == runner.POPULATION
                and invalid.count("cooking_time_spent:0,cooking_total_time:200") == runner.POPULATION,
                "Base invalid checks changed")
        ready = invalid.replace("matches 1.. run", f"matches {READY_MIN}..{FUEL_CAPACITY} run")
        ready = ready.replace("cooking_time_spent:0,cooking_total_time:200",
                              f"cooking_time_spent:0,cooking_total_time:200,lit_total_time:{FUEL_CAPACITY}")
        (functions / "check_ready.mcfunction").write_text(ready)
        return runner.fixture_digest(pack)

    def function(server, name):
        base_function(server, name)
        check_name = {"recharge": "check_reset", "load_invalid": "check_ready"}.get(name)
        if check_name:
            require(runner.fuel_audit_path is not None, "Missing fuel audit destination")
            # The world is frozen; these checks and RCON queries are outside CPU windows.
            check = runner.verify_furnaces(server, check_name)
            records = read(runner.fuel_audit_path) if runner.fuel_audit_path.exists() else []
            records.append({"game_tick": runner.game_time(server), "check": check})
            save(runner.fuel_audit_path, records)

    runner.write_timing_functions = write_timing_functions
    runner.function = function
    runner.FUEL_SLOT_COUNTS = {**runner.FUEL_SLOT_COUNTS, "check_reset": 2, "check_ready": 1}
    return runner


def check_fuel_audit(records, population, resets):
    require(len(records) == 2 * resets + 1, "Missing or extra fuel reset/ready observations")
    previous_tick = None
    for i, record in enumerate(records):
        name, slot = ("check_reset", 2) if i % 2 else ("check_ready", 1)
        check = record["check"]
        tick = record["game_tick"]
        require(type(tick) is int and check == {
            "function": name, "verified_furnaces": population, "verified_fuel_slot_count": slot,
            "reply": f"verified has {population} [fr_furnaces]"}, "Invalid fuel gate evidence")
        if previous_tick is not None:
            minimum = WARMUP_TICKS + TICKS if i % 2 else RECHARGE_TICKS
            maximum = minimum + (2 if i % 2 else 1)
            require(minimum <= tick - previous_tick <= maximum, "Unexpected ticks between fuel gates")
        previous_tick = tick


def generated_fixture_hashes():
    # Reconstruct full datapacks independently of the archived run.
    from types import SimpleNamespace
    runner = configure_runner()
    hashes = {}
    with TemporaryDirectory() as temporary:
        for n in POPULATIONS:
            world = Path(temporary) / str(n)
            configure(runner, n)
            runner.fixture.POSITIONS = positions(n)
            runner.fixture.install_fixture(world, 0)
            hashes[str(n)] = runner.write_timing_functions(SimpleNamespace(world=world))
    return hashes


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
                                     ("load_invalid", 2), ("recharge", 4), ("check_reset", 1), ("check_ready", 3),
                                     ("check_invalid", 3), ("check_preheat", 3), ("check_recharge", 3)):
                count = len((functions / (name + ".mcfunction")).read_text().splitlines())
                require(count == n * multiplier, f"Wrong {name} command count: {count}")
            recharge = (functions / "recharge.mcfunction").read_text().splitlines()
            require(recharge[::4] == [f"data merge block {pos} {{lit_time_remaining:0}}" for pos in positions(n)],
                    "Missing deterministic per-furnace reset")
            ready = (functions / "check_ready.mcfunction").read_text()
            require(ready.count(f"matches {READY_MIN}..{FUEL_CAPACITY} run") == n,
                    "Missing readiness checks")
            if n == 96:
                require(digest != SOURCE["fixture_sha256"], "Corrected fixture must be distinct from v3")
            print(f"Fixture {n}: {digest}", flush=True)


def fixture_smoke(runner, args, options, packets, out):
    # A separate unmeasured fresh JVM on worker CPUs exercises the maximum
    # probe + primary cycle count using the exact pinned server and mod jars.
    out.mkdir()
    configure(runner, 96)
    runner.fixture.POSITIONS = positions(96)
    runner.fuel_audit_path = out / "fuel-audit.json"
    session = "furnace-intensity-v2-smoke-" + uuid4().hex[:10]
    mods = args.install / "test-mods" / session
    mods.mkdir(parents=True)
    for jar in (args.mod, args.lithium):
        shutil.copy2(jar, mods)
    jvm_args = [*options["jvm_args"], "-Dfastrecipes.furnaceHits=false",
                "-Dfastrecipes.furnaceMisses=false", "-Dfastrecipes.lookup=off",
                "-Dfastrecipes.batchCrafting=false"]
    server = runner.fixture.ServerProcess(
        args.install, session, "java", packets, loader="fabric", mods=mods,
        command_prefix=options["command_prefix"], jvm_args=jvm_args)
    report = {"protocol": PROTOCOL, "session": session, "population": 96,
              "diagnostic_timing": False, "cycles": [], "passed": False}
    try:
        audit = runner.server_process_audit(server)
        raw = audit["actual_jvm_args"]
        require(raw.count("-Dterrarasa.faultInjection=true") == 1, "Unexpected smoke JVM defaults")
        require(not any(value and "terrarasa.faultinjection" in value.lower()
                        for value in audit["java_option_environment"].values()),
                "Unexpected smoke Java option environment")
        server.jvmOptions = lambda: [arg for arg in raw if arg != "-Dterrarasa.faultInjection=true"]
        report["jvm_args"] = server.jvmOptions()
        runner.fixture.install_fixture(server.world, 0)
        report["fixture_sha256"] = runner.write_timing_functions(server)
        server.start()
        server.wait_for_log(r"Loading Minecraft 26\.3 with Fabric Loader 0\.20\.1", 30)
        server.rcon("whitelist off")
        world = runner.configure_benchmark_world(server)
        bot = server.bot("FurnaceAA")
        bot.assert_connected()
        server.rcon("setblock 0 200 0 minecraft:stone")
        server.rcon(f"tp {bot.name} 0.5 201 0.5")
        runner.protect_benchmark_player(server, bot)
        server.rcon("forceload add 0 0")
        server.rcon("scoreboard objectives add fr_furnaces dummy")
        server.rcon("tick freeze")
        player = runner.benchmark_player_state(bot)

        def sprint_checked(ticks, name):
            start = runner.game_time(server)
            log = runner.sprint(server, ticks, timeout=900)
            elapsed = runner.game_time(server) - start
            require(elapsed in (ticks, ticks + 1), "Unexpected smoke elapsed ticks")
            return {"requested_ticks": ticks, "elapsed_ticks": elapsed, "sprint_log": log,
                    "check": runner.verify_furnaces(server, name)}

        runner.function(server, "place")
        runner.function(server, "load_preheat")
        report["preheat"] = sprint_checked(runner.PREHEAT_TICKS, "check_preheat")
        runner.function(server, "load_invalid")
        for i in range(SMOKE_CYCLES):
            cycle = {"index": i, "warmup": sprint_checked(WARMUP_TICKS, "check_invalid"),
                     "measurement_length": sprint_checked(TICKS, "check_invalid")}
            if i < SMOKE_CYCLES - 1:
                runner.function(server, "recharge")
                cycle["recharge"] = sprint_checked(RECHARGE_TICKS, "check_recharge")
                runner.function(server, "load_invalid")
            report["cycles"].append(cycle)
            save(out / "smoke.json", report)
            print(f"Fuel smoke cycle {i + 1}/{SMOKE_CYCLES} passed", flush=True)
        check_fuel_audit(read(runner.fuel_audit_path), 96, SMOKE_CYCLES - 1)
        runner.function(server, "remove")
        require(world == runner.verify_benchmark_world(server)
                and player == runner.benchmark_player_state(bot), "Smoke world/player state changed")
        require(not server.suspicious_lines(), "Unexpected smoke server diagnostics")
        report["passed"] = True
        save(out / "smoke.json", report)
    finally:
        try:
            server.stop()
        finally:
            if server.running:
                server.kill()
            console = server.directory / "console.log"
            if console.is_file():
                shutil.copy2(console, out / "console.log")


def check_smoke(root, hashes):
    out = root / "fixture-smoke"
    smoke = read(out / "smoke.json")
    require(smoke["protocol"] == PROTOCOL and smoke["passed"] is True
            and smoke["diagnostic_timing"] is False and smoke["population"] == 96
            and smoke["fixture_sha256"] == hashes["96"]
            and len(smoke["cycles"]) == SMOKE_CYCLES, "Incomplete live fixture smoke")
    check_fuel_audit(read(out / "fuel-audit.json"), 96, SMOKE_CYCLES - 1)
    def check_sprint(item, ticks, name):
        require(item["requested_ticks"] == ticks and item["elapsed_ticks"] in (ticks, ticks + 1)
                and item["check"]["function"] == name and item["check"]["verified_furnaces"] == 96
                and item["check"]["verified_fuel_slot_count"] == 1, "Invalid live smoke sprint")
    check_sprint(smoke["preheat"], RECHARGE_TICKS, "check_preheat")
    for i, cycle in enumerate(smoke["cycles"]):
        require(cycle["index"] == i, "Wrong live smoke order")
        check_sprint(cycle["warmup"], WARMUP_TICKS, "check_invalid")
        check_sprint(cycle["measurement_length"], TICKS, "check_invalid")
        if i < SMOKE_CYCLES - 1:
            check_sprint(cycle["recharge"], RECHARGE_TICKS, "check_recharge")
        else:
            require("recharge" not in cycle, "Unexpected final smoke recharge")
    require("Loading Minecraft 26.3 with Fabric Loader 0.20.1" in
            (out / "console.log").read_text(errors="replace"), "Wrong smoke server/loader")
    return smoke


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
    hashes = generated_fixture_hashes()
    plan = {"fuel_policy": FUEL_POLICY, "fixture_hashes": hashes, "protocol": PROTOCOL, "diagnostic_only": True, "treatment_authorized": False,
            "schedule": schedule(), "inputs": inputs, "mc_tooling_sha": SOURCE["tooling_sha"],
            "runner": runner.runner_identity(), "cpu": args.cpu, "physical": sorted(physical),
            "workers": sorted(workers), "segments": SEGMENTS, "ticks_per_segment": TICKS,
            "configuration": runner.contract.CONFIGURATION, "lab_config_audit": lab_audit}
    save(root / "plan.json", plan)
    print("Starting live maximum-cycle fixture smoke (not measured)", flush=True)
    fixture_smoke(runner, args, options, packets, root / "fixture-smoke")
    smoke = check_smoke(root, hashes)
    for cell in schedule():
        n, block, pair = cell["population"], cell["block"], cell["pair"]
        out = directory(root, cell)
        out.mkdir()
        runner.fuel_audit_path = out / "fuel-audit.json"
        configure(runner, n)
        configure(runner.contract, n)
        runner.fixture.POSITIONS = positions(n)
        save(out / "cell.json", {**cell, "positions": list(runner.fixture.POSITIONS)})
        print(f"Starting {n} furnaces, block {block}", flush=True)
        try:
            result = runner.run_one(args, options, lab_audit, packets, pair, block,
                                    args.cpu, physical, workers, out)
            runner.contract.check_run(result, pair, block)
            require(result["jvm_args"] == smoke["jvm_args"], "Smoke and measured JVM flags differ")
            require(result["fixture_sha256"] == hashes[str(n)], "Runtime fixture differs from generated fixture")
            check_fuel_audit(read(runner.fuel_audit_path), n, len(result["stability"]["probes"]) + SEGMENTS - 1)
            for window in [p["measurement"] for p in result["stability"]["probes"]] + result["measurement"]["segments"]:
                recovery.audit_window(result, window)
        except Exception as error:
            status = gate_rejection(error)
            if status is not None:
                try:
                    probes = read(out / f"stability-progress-{block}.json")["probes"]
                    resets = len(probes) + (SEGMENTS - 1 if status == "stationarity-rejected" else 0)
                    check_fuel_audit(read(runner.fuel_audit_path), n, resets)
                except Exception as evidence_error:
                    save(out / "outcome.json", {"status": "infrastructure-failed",
                                               "error": repr(evidence_error), "original_error": repr(error)})
                    raise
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
        hashes = generated_fixture_hashes()
        require(plan["fuel_policy"] == FUEL_POLICY and plan["fixture_hashes"] == hashes
                and plan["protocol"] == PROTOCOL and plan["schedule"] == schedule()
                and plan["diagnostic_only"] is True and plan["treatment_authorized"] is False
                and plan["segments"] == SEGMENTS and plan["ticks_per_segment"] == TICKS
                and plan["inputs"] == SOURCE["inputs"] and plan["mc_tooling_sha"] == SOURCE["tooling_sha"]
                and plan["configuration"] == spec.CONFIGURATION, "Wrong feasibility plan")
        smoke = check_smoke(root, hashes)
        report["fixture_smoke"] = {"passed": True, "cycles": SMOKE_CYCLES, "session": smoke["session"],
                                   "fixture_sha256": smoke["fixture_sha256"]}
        report["runner"] = plan["runner"]
        require(plan["runner"]["machine"]["boot_id"], "Missing boot identity")
        require(plan["cpu"] in plan["physical"] and len(plan["physical"]) == 2
                and len(plan["workers"]) >= 2 and not set(plan["physical"]) & set(plan["workers"]),
                "Wrong core topology")
        sessions = {smoke["session"]}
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
                    check_fuel_audit(read(out / "fuel-audit.json"), n, len(probes))
                    require(len(probes) == 8 and progress["accepted"] is False
                            and row["last_probe_range_percent"] > 3
                            and not (out / f"run-{block}.json").exists()
                            and not (out / f"measurement-progress-{block}.json").exists(),
                            "Misclassified stability rejection")
                    continue
                require(status in ("accepted", "stationarity-rejected")
                        and progress["accepted"] is True and row["last_probe_range_percent"] <= 3,
                        "Unexpected cell status or stability result")
                check_fuel_audit(read(out / "fuel-audit.json"), n, len(probes) + SEGMENTS - 1)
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
                require(run["jvm_args"] == smoke["jvm_args"], "Smoke and measured JVM flags differ")
                require(run["fixture_sha256"] == hashes[str(n)], "Runtime fixture differs from generated fixture")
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

    def test_fuel_budget_and_max_cycles(self):
        self.assertGreater(READY_MIN, FUEL_POLICY["max_window_ticks"])
        self.assertLessEqual(RECHARGE_TICKS + 1, FUEL_CAPACITY - READY_MIN)
        self.assertEqual(SMOKE_CYCLES, 8 + SEGMENTS)
        records = []
        tick = 100
        for i in range(2 * SMOKE_CYCLES - 1):
            name, slot = ("check_reset", 2) if i % 2 else ("check_ready", 1)
            records.append({"game_tick": tick, "check": {"function": name,
                            "verified_furnaces": 96, "verified_fuel_slot_count": slot,
                            "reply": "verified has 96 [fr_furnaces]"}})
            tick += RECHARGE_TICKS + 1 if i % 2 else WARMUP_TICKS + TICKS + 2
        check_fuel_audit(records, 96, SMOKE_CYCLES - 1)
        with self.assertRaises(ValueError):
            check_fuel_audit(records[:-1], 96, SMOKE_CYCLES - 1)
        records[1]["game_tick"] += 1
        with self.assertRaises(ValueError):
            check_fuel_audit(records, 96, SMOKE_CYCLES - 1)

    def test_frozen_module_isolation(self):
        v3 = load("test_frozen_v3", "furnace-aa-calibration-spec.py")
        study = load("test_intensity_spec", "furnace-aa-calibration-spec.py")
        configure(study, 768)
        self.assertEqual((v3.PROTOCOL, v3.POPULATION, v3.MEASURE_TICKS), ("r008-furnace-aa-v3", 96, 40500))
        self.assertEqual((study.PROTOCOL, study.POPULATION, study.MEASURE_TICKS), (PROTOCOL, 768, 81000))
        self.assertEqual((v3.RECHARGE_TICKS, study.RECHARGE_TICKS), (2000, RECHARGE_TICKS))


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

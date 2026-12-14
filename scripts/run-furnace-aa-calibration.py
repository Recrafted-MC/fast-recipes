#!/usr/bin/env python3
"""Uninstrumented R-008 lit-invalid CPU A/A calibration; no cache treatment."""
import argparse
import hashlib
import importlib.util
import inspect
import json
import os
import platform
import re
import shutil
import socket
import sys
import threading
import time
from pathlib import Path
from statistics import median
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fixture = load_module("furnace_fixture", ROOT / "scripts" / "run-furnace-study.py")
contract = load_module("furnace_aa_spec", ROOT / "scripts" / "furnace-aa-calibration-spec.py")
from server_baseline import (
    configure_benchmark_world,
    verify_benchmark_world,
    protect_benchmark_player,
    benchmark_player_state,
)
from focused_environment import task_snapshot, audit
from furnace_aa_affinity import normalize_workers
from mc_lab.host import cpu_thread_siblings, wait_for_quiet_cpu_core, snapshot_host

PROTOCOL = "r008-furnace-aa-v3"
POPULATION = 96
PREHEAT_TICKS = 20
WARMUP_TICKS = 4050
MEASUREMENT_SEGMENTS = 4
MEASURE_SEGMENT_TICKS = 10125
MEASURE_TICKS = MEASUREMENT_SEGMENTS * MEASURE_SEGMENT_TICKS
RECHARGE_TICKS = 2000
STABILITY_PROBE_MAX = 8
STABILITY_CONSECUTIVE = 3
STABILITY_RANGE_LIMIT_PERCENT = 3.0
MEASUREMENT_STATIONARITY_LIMIT_PERCENT = 5.0
MAX_WAIT_FRACTION = 0.25
FUEL_SLOT_COUNTS = {"check_preheat": 1, "check_invalid": 1, "check_recharge": 1}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def save(path, value):
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_digest(pack):
    digest = hashlib.sha256()
    for path in sorted(p for p in pack.rglob("*") if p.is_file()):
        digest.update(path.relative_to(pack).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def write_timing_functions(server):
    pack = server.world / "datapacks" / fixture.NAMESPACE
    functions = pack / "data" / fixture.NAMESPACE / "function"
    functions.mkdir(parents=True, exist_ok=True)

    preheat = []
    check_preheat = []
    load_invalid = []
    check_invalid = []
    recharge = []
    check_recharge = []
    for pos in fixture.POSITIONS:
        preheat.extend((
            f"item replace block {pos} container.0 with minecraft:raw_iron 64",
            f"item replace block {pos} container.1 with minecraft:coal_block 2",
            f"item replace block {pos} container.2 with minecraft:air",
        ))
        check_preheat.extend((
            "scoreboard players set #progress fr_furnaces 0",
            f"execute if block {pos} minecraft:furnace[lit=true] "
            f"if data block {pos} Items[{{Slot:0b,id:\"minecraft:raw_iron\",count:64}}] "
            f"if data block {pos} Items[{{Slot:1b,id:\"minecraft:coal_block\",count:1}}] "
            f"unless data block {pos} Items[{{Slot:2b}}] "
            f"store result score #progress fr_furnaces run data get block {pos} cooking_time_spent",
            "execute if score #progress fr_furnaces matches 1.. run scoreboard players add verified fr_furnaces 1",
        ))
        load_invalid.extend((
            f"item replace block {pos} container.0 with minecraft:bedrock 2",
            f"item replace block {pos} container.2 with minecraft:air",
        ))
        check_invalid.extend((
            "scoreboard players set #burn fr_furnaces 0",
            f"execute if block {pos} minecraft:furnace[lit=true] "
            f"if data block {pos} Items[{{Slot:0b,id:\"minecraft:bedrock\",count:2}}] "
            f"if data block {pos} Items[{{Slot:1b,id:\"minecraft:coal_block\",count:1}}] "
            f"unless data block {pos} Items[{{Slot:2b}}] "
            f"if data block {pos} {{cooking_time_spent:0,cooking_total_time:200}} "
            f"store result score #burn fr_furnaces run data get block {pos} lit_time_remaining",
            "execute if score #burn fr_furnaces matches 1.. run scoreboard players add verified fr_furnaces 1",
        ))
        recharge.extend((
            f"item replace block {pos} container.0 with minecraft:raw_iron 64",
            f"item replace block {pos} container.1 with minecraft:coal_block 2",
            f"item replace block {pos} container.2 with minecraft:air",
        ))
        check_recharge.extend((
            "scoreboard players set #burn fr_furnaces 0",
            f"execute if block {pos} minecraft:furnace[lit=true] "
            f"if data block {pos} Items[{{Slot:0b,id:\"minecraft:raw_iron\"}}] "
            f"if data block {pos} Items[{{Slot:1b,id:\"minecraft:coal_block\",count:1}}] "
            f"store result score #burn fr_furnaces run data get block {pos} lit_time_remaining",
            "execute if score #burn fr_furnaces matches 1.. run scoreboard players add verified fr_furnaces 1",
        ))

    for name, commands in (
        ("load_preheat", preheat),
        ("check_preheat", check_preheat),
        ("load_invalid", load_invalid),
        ("check_invalid", check_invalid),
        ("recharge", recharge),
        ("check_recharge", check_recharge),
    ):
        (functions / f"{name}.mcfunction").write_text("\n".join(commands) + "\n", encoding="utf-8")
    return fixture_digest(pack)


def function(server, name):
    reply = server.rcon(f"function {fixture.NAMESPACE}:{name}")
    if reply != f"Running function {fixture.NAMESPACE}:{name}":
        raise RuntimeError(f"Fixture function {name} failed: {reply}")


def verify_furnaces(server, name):
    server.rcon("scoreboard players set verified fr_furnaces 0")
    function(server, name)
    reply = server.rcon("scoreboard players get verified fr_furnaces")
    expected = f"verified has {POPULATION} [fr_furnaces]"
    if reply != expected:
        samples = {pos: server.rcon(f"data get block {pos}") for pos in fixture.POSITIONS[:2]}
        raise ValueError(f"{name}: expected {expected!r}, received {reply!r}; sample block NBT={samples!r}")
    return {
        "function": name,
        "verified_furnaces": POPULATION,
        "verified_fuel_slot_count": FUEL_SLOT_COUNTS[name],
        "reply": reply,
    }


def game_time(server):
    return contract.parse_game_time(server.rcon("time query gametime"))


def sprint(server, ticks, timeout=240):
    start = len(server.lines)
    server.rcon(f"tick sprint {ticks}t")
    server.wait_for_log("Sprint completed", timeout, start=start)
    lines = [line for line in server.lines[start:] if "Sprint completed" in line]
    require(bool(lines), f"Missing completion log for {ticks}-tick sprint")
    return lines[-1]


def read_host_text(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None


def cpu_model_name():
    text = read_host_text("/proc/cpuinfo") or ""
    for line in text.splitlines():
        if line.lower().startswith(("model name", "hardware")):
            return line.split(":", 1)[-1].strip()
    return platform.processor() or None


def machine_identity():
    machine_id = read_host_text("/etc/machine-id")
    product_uuid = read_host_text("/sys/class/dmi/id/product_uuid")
    try:
        cgroup_namespace = os.readlink("/proc/self/ns/cgroup")
    except OSError:
        cgroup_namespace = None
    return {
        "hostname": socket.gethostname(),
        "boot_id": read_host_text("/proc/sys/kernel/random/boot_id"),
        "machine_id_sha256": hashlib.sha256(machine_id.encode()).hexdigest() if machine_id else None,
        "product_uuid_sha256": hashlib.sha256(product_uuid.encode()).hexdigest() if product_uuid else None,
        "sys_vendor": read_host_text("/sys/class/dmi/id/sys_vendor"),
        "product_name": read_host_text("/sys/class/dmi/id/product_name"),
        "kernel_release": platform.release(),
        "cpu_model": cpu_model_name(),
        "cgroup_namespace": cgroup_namespace,
        "self_cgroup": read_host_text("/proc/self/cgroup"),
        "pid1_cgroup": read_host_text("/proc/1/cgroup"),
    }


def runner_identity():
    names = (
        "RUNNER_NAME", "RUNNER_OS", "ImageOS", "ImageVersion",
        "GITHUB_RUN_ID", "GITHUB_JOB", "GITHUB_WORKFLOW", "GITHUB_RUN_ATTEMPT",
    )
    machine = machine_identity()
    return {"hostname": machine["hostname"], "machine": machine,
            **{name.lower(): os.environ.get(name) for name in names}}


def cpu_frequency_observation(cpu):
    base = Path(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq")
    sysfs_khz = {}
    for key in (
        "scaling_cur_freq", "cpuinfo_cur_freq", "scaling_min_freq",
        "scaling_max_freq", "cpuinfo_min_freq", "cpuinfo_max_freq",
    ):
        value = read_host_text(base / key)
        if value and value.isdigit() and int(value) > 0:
            sysfs_khz[key] = int(value)
    proc_cpu_mhz = None
    for block in (read_host_text("/proc/cpuinfo") or "").split("\n\n"):
        fields = {key.strip(): value.strip()
                  for key, value in (line.split(":", 1) for line in block.splitlines() if ":" in line)}
        try:
            if int(fields.get("processor", "-1")) == cpu and "cpu MHz" in fields:
                proc_cpu_mhz = float(fields["cpu MHz"])
                break
        except ValueError:
            continue
    if "scaling_cur_freq" in sysfs_khz:
        frequency_khz, source = sysfs_khz["scaling_cur_freq"], "scaling_cur_freq"
    elif "cpuinfo_cur_freq" in sysfs_khz:
        frequency_khz, source = sysfs_khz["cpuinfo_cur_freq"], "cpuinfo_cur_freq"
    elif proc_cpu_mhz is not None:
        frequency_khz, source = round(proc_cpu_mhz * 1000), "proc_cpuinfo_mhz"
    else:
        frequency_khz, source = None, None
    return {
        "cpu": cpu,
        "monotonic_ns": time.monotonic_ns(),
        "sysfs_khz": sysfs_khz,
        "scaling_governor": read_host_text(base / "scaling_governor"),
        "scaling_driver": read_host_text(base / "scaling_driver"),
        "proc_cpu_mhz": proc_cpu_mhz,
        "frequency_khz": frequency_khz,
        "frequency_source": source,
    }


def sample_cpu_frequency(cpu, stop, samples):
    while not stop.wait(1.0):
        samples.append(cpu_frequency_observation(cpu))


def summarize_cpu_frequency(samples):
    values = [sample["frequency_khz"] for sample in samples if sample["frequency_khz"] is not None]
    sources = sorted({sample["frequency_source"] for sample in samples if sample["frequency_source"]})
    return {
        "sample_count": len(samples),
        "frequency_observation_count": len(values),
        "sources": sources,
        "min_khz": min(values) if values else None,
        "median_khz": median(values) if values else None,
        "max_khz": max(values) if values else None,
    }


def audited_lab_options(lab):
    options = lab.server_options()
    source_path = inspect.getsourcefile(fixture.LabConfig)
    require(source_path is not None and Path(source_path).is_file(),
            "Cannot locate the shared mc_lab LabConfig source")
    source_file = Path(source_path)
    source_text = source_file.read_text(encoding="utf-8")
    from_env_source = inspect.getsource(fixture.LabConfig.from_env)
    server_options_source = inspect.getsource(fixture.LabConfig.server_options)
    source_matches = []
    for label, text in (
        ("module", source_text),
        ("from_env", from_env_source),
        ("server_options", server_options_source),
    ):
        source_matches.extend(
            {"source": label, "line": number, "text": line.strip()}
            for number, line in enumerate(text.splitlines(), 1)
            if any(token in line.lower() for token in ("terrarasa", "faultinjection", "fault_injection"))
        )
    audit = {
        "source_path": str(source_file),
        "source_sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
        "source_matches": source_matches,
        "from_env_source": from_env_source,
        "server_options_source": server_options_source,
        "server_options_jvm_args": list(options.get("jvm_args", [])),
    }
    return options, audit


def server_process_audit(server):
    cls = fixture.ServerProcess
    source_path = inspect.getsourcefile(cls)
    require(source_path is not None and Path(source_path).is_file(),
            "Cannot locate the shared mc_testkit ServerProcess source")
    source_file = Path(source_path)
    source_text = source_file.read_text(encoding="utf-8")
    init_source = inspect.getsource(cls.__init__)
    jvm_options_source = inspect.getsource(cls.jvmOptions)
    start_source = inspect.getsource(cls.start)
    source_matches = []
    for label, text in (
        ("module", source_text),
        ("constructor", init_source),
        ("jvmOptions", jvm_options_source),
        ("start", start_source),
    ):
        source_matches.extend(
            {"source": label, "line": number, "text": line.strip()}
            for number, line in enumerate(text.splitlines(), 1)
            if any(token in line.lower() for token in ("terrarasa", "faultinjection", "fault_injection"))
        )
    java_option_environment = {
        key: os.environ.get(key)
        for key in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "_JAVA_OPTIONS")
    }
    return {
        "source_path": str(source_file),
        "source_sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
        "source_matches": source_matches,
        "constructor_source": init_source,
        "jvm_options_source": jvm_options_source,
        "start_source": start_source,
        "java_option_environment": java_option_environment,
        "instance_jvm_args": getattr(server, "jvm_args", None),
        "actual_jvm_args": list(server.jvmOptions()),
    }


def run_one(args, lab_options, lab_audit, packets, pair, replicate, cpu, physical, workers, output):
    quiet = wait_for_quiet_cpu_core(
        cpu, max_busy_percent=10, max_cpu_pressure_some_avg10=5,
        stable_samples=10, timeout_seconds=600,
    )
    require(quiet.quiet, "Quiet-core gate failed")

    session = f"furnace-aa-{pair}-{replicate}-{uuid4().hex[:10]}"
    mods = args.install / "test-mods" / session
    mods.mkdir(parents=True)
    for jar in (args.mod, args.lithium):
        shutil.copy2(jar, mods)

    options = lab_options
    jvm_args = [
        *options["jvm_args"],
        "-Dfastrecipes.furnaceHits=false",
        "-Dfastrecipes.furnaceMisses=false",
        "-Dfastrecipes.lookup=off",
        "-Dfastrecipes.batchCrafting=false",
    ]
    server = fixture.ServerProcess(
        args.install, session, "java", packets, loader="fabric", mods=mods,
        command_prefix=options["command_prefix"], jvm_args=jvm_args,
    )
    runtime_audit = server_process_audit(server)
    raw_jvm_args = runtime_audit["actual_jvm_args"]
    fault_flags = [arg for arg in raw_jvm_args if arg == "-Dterrarasa.faultInjection=true"]
    require(len(fault_flags) == 1, "Expected exactly one ServerProcess TerraRasa fault-injection default")
    require(any("FAULT_INJECTION_PROPERTY" in item["text"] and "self.jvm_args" in item["text"]
                for item in runtime_audit["source_matches"]),
            "ServerProcess source does not explain the observed fault-injection default")
    filtered_jvm_args = [arg for arg in raw_jvm_args if arg not in fault_flags]
    runtime_audit["jvm_args_before_filter"] = raw_jvm_args
    runtime_audit["removed_unloaded_mod_flags"] = fault_flags
    runtime_audit["jvm_args_after_filter"] = filtered_jvm_args
    runtime_audit["actual_jvm_args"] = filtered_jvm_args
    runtime_audit["filter_scope"] = "R-008 per-instance ServerProcess.jvmOptions override only"
    server.jvmOptions = lambda: filtered_jvm_args
    require(server.jvmOptions() == filtered_jvm_args, "Per-instance JVM option filter did not take effect")
    save(output / f"runtime-audit-{replicate}.json", runtime_audit)
    unexpected_environment = [
        key for key, value in runtime_audit["java_option_environment"].items()
        if value and "terrarasa.faultinjection" in value.lower()
    ]
    require(not unexpected_environment,
            "Unexpected TerraRasa fault-injection option in Java option environment")
    require(len(list(mods.glob("*.jar"))) == 2, "Timed JVM must contain only Fast Recipes and Lithium")
    fixture_hash = fixture.install_fixture(server.world, 0)
    fixture_hash = write_timing_functions(server)
    actual_fixture_hash = fixture_hash

    result = {
        "protocol": PROTOCOL,
        "pair": pair,
        "replicate": replicate,
        "session": session,
        "configuration": {
            "lithium": True, "furnace_hits": False, "furnace_misses": False,
            "lookup": "off", "batch_crafting": False, "probe": False,
        },
        "inputs": {"fast-recipes.jar": sha256(args.mod), "lithium.jar": sha256(args.lithium)},
        "fixture_sha256": actual_fixture_hash,
        "runner": runner_identity(),
        "lab_config_audit": lab_audit,
        "server_process_audit": runtime_audit,
        "cpu": cpu,
        "physical": sorted(physical),
        "workers": sorted(workers),
        "quiet": quiet.as_dict(),
        "host_before": snapshot_host(),
        "jvm_args": runtime_audit["actual_jvm_args"],
        "max_wait_fraction": MAX_WAIT_FRACTION,
    }

    try:
        server.start()
        process_cmdline = [
            item.decode("utf-8", errors="replace")
            for item in Path(f"/proc/{server.pid}/cmdline").read_bytes().split(b"\0")
            if item
        ]
        runtime_audit["process_cmdline"] = process_cmdline
        require(not any("terrarasa.faultinjection" in item.lower() for item in process_cmdline),
                "TerraRasa fault-injection property still present in launched process command line")
        save(output / f"runtime-audit-{replicate}.json", runtime_audit)
        result["server_process_audit"] = runtime_audit
        server.wait_for_log(r"Loading Minecraft 26\.3 with Fabric Loader 0\.20\.1", 30)
        thread = fixture.ServerThread.of(server.pid)
        require(set(os.sched_getaffinity(thread.pid)) == workers, "JVM worker affinity changed")
        if not args.recover_affinity:
            os.sched_setaffinity(thread.tid, {cpu})
            require(set(os.sched_getaffinity(thread.tid)) == {cpu}, "Server-thread pinning failed")
        else:
            require(set(os.sched_getaffinity(thread.tid)) <= workers,
                    "Server thread was not on worker CPUs during initialization")
        result.update(pid=thread.pid, tid=thread.tid,
                      affinity={"server_thread": [cpu], "jvm_leader": sorted(workers)})

        server.rcon("whitelist off")
        world = configure_benchmark_world(server)
        bot = server.bot("FurnaceAA")
        bot.assert_connected()
        server.rcon("setblock 0 200 0 minecraft:stone")
        server.rcon(f"tp {bot.name} 0.5 201 0.5")
        protect_benchmark_player(server, bot)
        server.rcon("forceload add 0 0")
        server.rcon("scoreboard objectives add fr_furnaces dummy")
        server.rcon("tick freeze")
        result["world_before"] = {"world": world, "player": benchmark_player_state(bot)}

        function(server, "place")
        function(server, "load_preheat")
        preheat_start = game_time(server)
        preheat_log = sprint(server, PREHEAT_TICKS)
        preheat_end = game_time(server)
        preheat_elapsed = preheat_end - preheat_start
        require(preheat_elapsed in (PREHEAT_TICKS, PREHEAT_TICKS + 1),
                f"Unexpected preheat elapsed ticks: {preheat_elapsed}")
        preheat_check = verify_furnaces(server, "check_preheat")
        function(server, "load_invalid")
        invalid_before_warmup = verify_furnaces(server, "check_invalid")

        recovery_records = []
        if args.recover_affinity:
            # World, client, chunks and preheat are initialized before isolating
            # the server thread. No timed probe has started.
            os.sched_setaffinity(thread.tid, {cpu})
            require(set(os.sched_getaffinity(thread.tid)) == {cpu}, "Server-thread pinning failed")
            result["affinity_recovery"] = recovery_records

        def audit_tasks(phase=None, index=None, repair=False):
            controller = task_snapshot(os.getpid())
            if args.recover_affinity and repair:
                record = normalize_workers(thread.pid, thread.tid, workers, task_snapshot)
                record.update(phase=phase, index=index)
                recovery_records.append(record)
                save(output / f"affinity-recovery-{replicate}.json", recovery_records)
                jvm = record["after"]
            else:
                jvm = task_snapshot(thread.pid)
            errors = audit(controller, jvm, thread.tid, cpu, physical, workers)
            if errors:
                save(output / f"affinity-failure-{replicate}.json", {
                    "phase": phase, "index": index, "repair": repair,
                    "controller": controller, "jvm": jvm, "violations": errors,
                })
            require(not errors, "Affinity violations: " + json.dumps(errors))
            return {"controller": controller, "jvm": jvm, "violations": errors}

        if args.recover_affinity:
            audit_tasks("initialization", -1, repair=True)

        def relative_range_percent(values):
            center = median(values)
            require(center > 0, "Cannot calculate stationarity around a zero CPU rate")
            return 100.0 * (max(values) - min(values)) / center

        def warmup_window(index, phase):
            start = game_time(server)
            log = sprint(server, WARMUP_TICKS)
            end = game_time(server)
            elapsed_ticks = end - start
            require(elapsed_ticks in (WARMUP_TICKS, WARMUP_TICKS + 1),
                    f"Unexpected {phase} warmup elapsed ticks at {index}: {elapsed_ticks}")
            check = verify_furnaces(server, "check_invalid")
            return {
                "index": index, "phase": phase, "requested_ticks": WARMUP_TICKS,
                "elapsed_ticks": elapsed_ticks, "sprint_log": log, "check": check,
            }

        def cpu_window(index, phase):
            measured_start = game_time(server)
            tasks_before = audit_tasks(phase, index, repair=args.recover_affinity)
            frequency_samples = [cpu_frequency_observation(cpu)]
            frequency_stop = threading.Event()
            frequency_thread = threading.Thread(
                target=sample_cpu_frequency, args=(cpu, frequency_stop, frequency_samples), daemon=True
            )
            frequency_thread.start()
            try:
                with thread.window(MAX_WAIT_FRACTION) as window:
                    measured_log = sprint(server, MEASURE_SEGMENT_TICKS, timeout=900)
            finally:
                frequency_stop.set()
                frequency_thread.join(timeout=5)
                frequency_samples.append(cpu_frequency_observation(cpu))
            require(not frequency_thread.is_alive(), "CPU-frequency sampler did not stop")
            require(any(sample["frequency_khz"] is not None for sample in frequency_samples),
                    f"No CPU-frequency telemetry available in {phase} window {index}")
            # Never repair a completed timed window. Fail if a worker escaped.
            tasks_after = audit_tasks(phase, index)
            measured_end = game_time(server)
            elapsed_ticks = measured_end - measured_start
            require(elapsed_ticks in (MEASURE_SEGMENT_TICKS, MEASURE_SEGMENT_TICKS + 1),
                    f"Unexpected measured elapsed ticks in {phase} window {index}: {elapsed_ticks}")
            furnace_after = verify_furnaces(server, "check_invalid")
            window_metrics = dict(window.result)
            require(window_metrics.get("quality_pass") is True,
                    f"Timed CPU window failed host-quality gate in {phase} window {index}")
            cpu_value = window_metrics.get("cpu_ns")
            wall_value = window_metrics.get("wall_ns")
            require(type(cpu_value) is int and cpu_value > 0,
                    f"Invalid CPU counter in {phase} window {index}")
            require(type(wall_value) is int and wall_value > 0,
                    f"Invalid wall counter in {phase} window {index}")
            if "clock" in window_metrics:
                require(window_metrics["clock"] == "linux_schedstat_ns", "Unexpected CPU clock")
            if "cgroup_throttled" in window_metrics:
                require(window_metrics["cgroup_throttled"] == 0, "Cgroup throttling observed")
            if "runqueue_wait_fraction" in window_metrics:
                require(window_metrics["runqueue_wait_fraction"] <= MAX_WAIT_FRACTION,
                        "Server-thread runqueue wait exceeded limit")
            return {
                "index": index, "phase": phase, "requested_ticks": MEASURE_SEGMENT_TICKS,
                "elapsed_ticks": elapsed_ticks, "cpu_ns": cpu_value, "wall_ns": wall_value,
                "cpu_ns_per_game_tick": cpu_value / elapsed_ticks,
                "window": window_metrics, "sprint_log": measured_log,
                "furnace_after": furnace_after, "tasks_before": tasks_before,
                "tasks_after": tasks_after,
                "cpu_frequency": {
                    "cpu": cpu, "before": frequency_samples[0],
                    "samples": frequency_samples[1:-1], "after": frequency_samples[-1],
                    "summary": summarize_cpu_frequency(frequency_samples),
                },
            }

        def recharge_window(index, phase):
            function(server, "recharge")
            start = game_time(server)
            log = sprint(server, RECHARGE_TICKS)
            end = game_time(server)
            elapsed_ticks = end - start
            require(elapsed_ticks in (RECHARGE_TICKS, RECHARGE_TICKS + 1),
                    f"Unexpected {phase} recharge elapsed ticks after {index}: {elapsed_ticks}")
            check = verify_furnaces(server, "check_recharge")
            function(server, "load_invalid")
            invalid_check = verify_furnaces(server, "check_invalid")
            return {
                "after_index": index, "phase": phase, "requested_ticks": RECHARGE_TICKS,
                "elapsed_ticks": elapsed_ticks, "sprint_log": log,
                "check": check, "invalid_check": invalid_check,
            }

        stability_probes = []
        stability_accepted = False
        stability_range = None
        accepted_indices = []
        for probe_index in range(STABILITY_PROBE_MAX):
            probe_warmup = warmup_window(probe_index, "stability")
            probe_measurement = cpu_window(probe_index, "stability")
            probe_recharge = recharge_window(probe_index, "stability")
            stability_probes.append({
                "probe": probe_index, "warmup": probe_warmup,
                "measurement": probe_measurement, "recharge": probe_recharge,
            })
            if len(stability_probes) >= STABILITY_CONSECUTIVE:
                accepted_indices = list(range(len(stability_probes) - STABILITY_CONSECUTIVE,
                                               len(stability_probes)))
                accepted_rates = [
                    stability_probes[index]["measurement"]["cpu_ns_per_game_tick"]
                    for index in accepted_indices
                ]
                stability_range = relative_range_percent(accepted_rates)
                if stability_range <= STABILITY_RANGE_LIMIT_PERCENT:
                    stability_accepted = True
                    break
            save(output / f"stability-progress-{replicate}.json", {
                "protocol": PROTOCOL, "pair": pair, "replicate": replicate,
                "probes": stability_probes, "accepted": stability_accepted,
                "accepted_window_indices": accepted_indices,
                "latest_range_percent": stability_range,
            })
        require(stability_accepted,
                f"JVM did not reach {STABILITY_RANGE_LIMIT_PERCENT}% stability within "
                f"{STABILITY_PROBE_MAX} probes")
        stability_record = {
            "accepted": True, "max_probe_windows": STABILITY_PROBE_MAX,
            "required_consecutive_windows": STABILITY_CONSECUTIVE,
            "range_limit_percent": STABILITY_RANGE_LIMIT_PERCENT,
            "accepted_window_indices": accepted_indices,
            "accepted_range_percent": stability_range, "probes": stability_probes,
        }
        save(output / f"stability-progress-{replicate}.json", {
            "protocol": PROTOCOL, "pair": pair, "replicate": replicate,
            "probes": stability_probes, "accepted": True,
            "accepted_window_indices": accepted_indices,
            "accepted_range_percent": stability_range,
        })

        warmup_segments = []
        recharge_segments = []
        measurement_segments = []
        furnace_check = None
        for segment_index in range(MEASUREMENT_SEGMENTS):
            warmup_segments.append(warmup_window(segment_index, "measurement"))
            segment = cpu_window(segment_index, "measurement")
            measurement_segments.append(segment)
            furnace_check = segment["furnace_after"]
            save(output / f"measurement-progress-{replicate}.json", {
                "protocol": PROTOCOL, "pair": pair, "replicate": replicate,
                "stability": stability_record, "segments": measurement_segments,
            })
            if segment_index < MEASUREMENT_SEGMENTS - 1:
                recharge_segments.append(recharge_window(segment_index, "measurement"))

        elapsed = sum(segment["elapsed_ticks"] for segment in measurement_segments)
        require(MEASURE_TICKS <= elapsed <= MEASURE_TICKS + MEASUREMENT_SEGMENTS,
                f"Unexpected aggregate measured elapsed ticks: {elapsed}")
        cpu_ns = sum(segment["cpu_ns"] for segment in measurement_segments)
        wall_ns = sum(segment["wall_ns"] for segment in measurement_segments)
        raw_windows = [segment["window"] for segment in measurement_segments]
        runqueue_waits = [window["runqueue_wait_fraction"] for window in raw_windows
                          if "runqueue_wait_fraction" in window]
        metrics = {
            "quality_pass": all(window.get("quality_pass") is True for window in raw_windows),
            "clock": "linux_schedstat_ns", "cpu_ns": cpu_ns, "wall_ns": wall_ns,
            "max_wait_fraction": MAX_WAIT_FRACTION,
            "runqueue_wait_fraction": max(runqueue_waits) if runqueue_waits else None,
            "cgroup_throttled": sum(window.get("cgroup_throttled", 0) for window in raw_windows),
            "segments": raw_windows,
        }
        require(metrics["quality_pass"], "At least one measured CPU segment failed quality")
        require(metrics["cgroup_throttled"] == 0, "Cgroup throttling observed across measurement segments")
        require(metrics["runqueue_wait_fraction"] is not None
                and metrics["runqueue_wait_fraction"] <= MAX_WAIT_FRACTION,
                "Missing or excessive runqueue wait across measurement segments")
        require(furnace_check is not None, "No final furnace-state verification")

        measurement_rates = [segment["cpu_ns_per_game_tick"] for segment in measurement_segments]
        stationarity_range = relative_range_percent(measurement_rates)
        stationarity = {
            "relative_range_percent": stationarity_range,
            "limit_percent": MEASUREMENT_STATIONARITY_LIMIT_PERCENT,
            "segment_cpu_ns_per_game_tick": measurement_rates,
        }
        save(output / f"measurement-progress-{replicate}.json", {
            "protocol": PROTOCOL, "pair": pair, "replicate": replicate,
            "stability": stability_record, "segments": measurement_segments,
            "stationarity": stationarity,
        })
        require(stationarity_range <= MEASUREMENT_STATIONARITY_LIMIT_PERCENT,
                f"Primary measurement windows are non-stationary: {stationarity_range:.3f}%")

        all_frequency_samples = []
        frequency_segments = []
        for index, segment in enumerate(measurement_segments):
            frequency = segment["cpu_frequency"]
            frequency_segments.append({
                "segment": index, "before": frequency["before"],
                "samples": frequency["samples"], "after": frequency["after"],
            })
            all_frequency_samples.extend([frequency["before"], *frequency["samples"], frequency["after"]])
        tasks_before_segments = [segment["tasks_before"] for segment in measurement_segments]
        tasks_after_segments = [segment["tasks_after"] for segment in measurement_segments]

        function(server, "remove")
        world_after = verify_benchmark_world(server)
        player_final = benchmark_player_state(bot)
        result["world_after"] = {"world": world_after, "player": player_final}
        require(result["world_before"] == result["world_after"], "World/player state changed")
        suspicious = server.suspicious_lines()
        require(not suspicious, "Unexpected server diagnostics: " + str(suspicious))

        result.update({
            "preheat": {"requested_ticks": PREHEAT_TICKS, "elapsed_ticks": preheat_elapsed,
                        "sprint_log": preheat_log, "check": preheat_check},
            "invalid_before_warmup": invalid_before_warmup,
            "stability": stability_record,
            "warmup": {
                "requested_ticks_per_segment": WARMUP_TICKS,
                "total_requested_ticks": WARMUP_TICKS * MEASUREMENT_SEGMENTS,
                "total_elapsed_ticks": sum(item["elapsed_ticks"] for item in warmup_segments),
                "segments": warmup_segments,
            },
            "recharges": recharge_segments,
            "furnace_before": {"stage": "before-measurement", **warmup_segments[0]["check"]},
            "measurement": {
                "requested_ticks": MEASURE_TICKS,
                "elapsed_ticks": elapsed,
                "furnaces": POPULATION,
                "furnace_ticks": POPULATION * elapsed,
                "cpu_ns": cpu_ns,
                "wall_ns": wall_ns,
                "cpu_ns_per_game_tick": cpu_ns / elapsed,
                "cpu_ns_per_furnace_tick": cpu_ns / (POPULATION * elapsed),
                "window": metrics,
                "segments": measurement_segments,
                "stationarity": stationarity,
                "cpu_frequency": {
                    "cpu": cpu,
                    "before": all_frequency_samples[0],
                    "samples": all_frequency_samples[1:-1],
                    "after": all_frequency_samples[-1],
                    "segments": frequency_segments,
                    "summary": summarize_cpu_frequency(all_frequency_samples),
                },
                "sprint_log": [segment["sprint_log"] for segment in measurement_segments],
                "tasks_before": tasks_before_segments,
                "tasks_after": tasks_after_segments,
            },
            "furnace_after": {"stage": "after-measurement", **furnace_check},
            "host_after": snapshot_host(),
            "suspicious_lines": suspicious,
        })
    finally:
        try:
            server.stop()
        finally:
            if server.running:
                server.kill()
            console = server.directory / "console.log"
            if console.is_file():
                shutil.copy2(console, output / f"console-{replicate}.log")

    console_path = output / f"console-{replicate}.log"
    require(console_path.is_file(), "Missing server console archive")
    result["console_sha256"] = sha256(console_path)
    save(output / f"run-{replicate}.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("install", "packets", "mod", "lithium", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pair", type=int, choices=range(4), required=True)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--accept-eula", action="store_true", required=True)
    parser.add_argument("--recover-affinity", action="store_true",
                        help="Authorized pair-2-only recovery; no timed-window repairs")
    args = parser.parse_args()
    require(not args.recover_affinity or args.pair == 2, "Recovery is restricted to pair 2")

    args.install = args.install.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    os.environ["MC_TEST_PROTOCOL_VERSION"] = "777"

    physical = set(cpu_thread_siblings(args.cpu))
    workers = set(os.sched_getaffinity(0))
    require(len(physical) == 2 and len(workers) >= 2 and not workers & physical,
            "Controller/measurement affinity overlap")
    lab = fixture.LabConfig.from_env()
    lab_options, lab_audit = audited_lab_options(lab)
    packets = fixture.PacketIds.load(args.packets)
    inputs = {
        "fast-recipes.jar": sha256(args.mod),
        "lithium.jar": sha256(args.lithium),
        "minecraft-server.jar": sha256(args.install / "minecraft-server.jar"),
        "fabric-server-launch.jar": sha256(args.install / "fabric-server-launch.jar"),
        "packets.json": sha256(args.packets),
    }
    manifest = {
        "protocol": PROTOCOL,
        "diagnostic_only": True,
        "pair": args.pair,
        "runs": 2,
        "population": POPULATION,
        "preheat_ticks": PREHEAT_TICKS,
        "warmup_ticks": WARMUP_TICKS,
        "measured_ticks": MEASURE_TICKS,
        "measurement_segments": MEASUREMENT_SEGMENTS,
        "measure_segment_ticks": MEASURE_SEGMENT_TICKS,
        "recharge_ticks": RECHARGE_TICKS,
        "stability_probe_max": STABILITY_PROBE_MAX,
        "stability_consecutive": STABILITY_CONSECUTIVE,
        "stability_range_limit_percent": STABILITY_RANGE_LIMIT_PERCENT,
        "measurement_stationarity_limit_percent": MEASUREMENT_STATIONARITY_LIMIT_PERCENT,
        "configuration": {
            "lithium": True, "furnace_hits": False, "furnace_misses": False,
            "lookup": "off", "batch_crafting": False, "probe": False,
        },
        "inputs": inputs,
        "runner": runner_identity(),
        "cpu": args.cpu,
        "physical": sorted(physical),
        "workers": sorted(workers),
        "mc_tooling_sha": os.environ.get("MC_TOOLING_SHA"),
        "lab": lab.as_dict(),
        "lab_config_audit": lab_audit,
        "max_wait_fraction": MAX_WAIT_FRACTION,
    }
    if args.recover_affinity:
        manifest["affinity_recovery"] = "r008-v3-pair2-untimed-worker-normalization-v1"
    save(args.output / "manifest.json", manifest)

    runs = []
    try:
        for replicate in range(2):
            result = run_one(args, lab_options, lab_audit, packets, args.pair, replicate,
                             args.cpu, physical, workers, args.output)
            runs.append(result)
        save(args.output / "completed.json", {
            "protocol": PROTOCOL,
            "pair": args.pair,
            "sessions": [run["session"] for run in runs],
            "runs": len(runs),
        })
    except Exception as error:
        save(args.output / "failure.json", {
            "protocol": PROTOCOL, "pair": args.pair,
            "completed_runs": len(runs), "error": repr(error),
        })
        raise


if __name__ == "__main__":
    main()

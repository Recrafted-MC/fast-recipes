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
from mc_lab.host import cpu_thread_siblings, wait_for_quiet_cpu_core, snapshot_host

PROTOCOL = "r008-furnace-aa-v2"
POPULATION = 96
PREHEAT_TICKS = 20
WARMUP_TICKS = 4050
MEASURE_TICKS = 40500
MAX_WAIT_FRACTION = 0.25
FUEL_SLOT_COUNTS = {"check_preheat": 5, "check_invalid": 5, "check_invalid_after": 3}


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
    check_invalid = []
    check_invalid_after = []
    for pos in fixture.POSITIONS:
        preheat.extend((
            f"item replace block {pos} container.0 with minecraft:raw_iron 2",
            f"item replace block {pos} container.1 with minecraft:coal_block 6",
            f"item replace block {pos} container.2 with minecraft:air",
        ))
        check_preheat.extend((
            "scoreboard players set #progress fr_furnaces 0",
            f"execute if block {pos} minecraft:furnace[lit=true] "
            f"if data block {pos} Items[{{Slot:0b,id:\"minecraft:raw_iron\",count:2}}] "
            f"if data block {pos} Items[{{Slot:1b,id:\"minecraft:coal_block\",count:5}}] "
            f"unless data block {pos} Items[{{Slot:2b}}] "
            f"store result score #progress fr_furnaces run data get block {pos} cooking_time_spent",
            "execute if score #progress fr_furnaces matches 1.. run scoreboard players add verified fr_furnaces 1",
        ))
        check_invalid.extend((
            "scoreboard players set #burn fr_furnaces 0",
            f"execute if block {pos} minecraft:furnace[lit=true] "
            f"if data block {pos} Items[{{Slot:0b,id:\"minecraft:bedrock\",count:2}}] "
            f"if data block {pos} Items[{{Slot:1b,id:\"minecraft:coal_block\",count:5}}] "
            f"unless data block {pos} Items[{{Slot:2b}}] "
            f"if data block {pos} {{cooking_time_spent:0,cooking_total_time:200}} "
            f"store result score #burn fr_furnaces run data get block {pos} lit_time_remaining",
            "execute if score #burn fr_furnaces matches 1.. run scoreboard players add verified fr_furnaces 1",
        ))
        check_invalid_after.extend((
            "scoreboard players set #burn fr_furnaces 0",
            f"execute if block {pos} minecraft:furnace[lit=true] "
            f"if data block {pos} Items[{{Slot:0b,id:\"minecraft:bedrock\",count:2}}] "
            f"if data block {pos} Items[{{Slot:1b,id:\"minecraft:coal_block\",count:3}}] "
            f"unless data block {pos} Items[{{Slot:2b}}] "
            f"if data block {pos} {{cooking_time_spent:0,cooking_total_time:200}} "
            f"store result score #burn fr_furnaces run data get block {pos} lit_time_remaining",
            "execute if score #burn fr_furnaces matches 1.. run scoreboard players add verified fr_furnaces 1",
        ))

    for name, commands in (
        ("load_preheat", preheat),
        ("check_preheat", check_preheat),
        ("check_invalid", check_invalid),
        ("check_invalid_after", check_invalid_after),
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
    raw_jvm_args = list(options.get("jvm_args", []))
    removed_flags = [
        arg for arg in raw_jvm_args
        if arg.lower().startswith("-dterrarasa.faultinjection=")
    ]
    filtered_jvm_args = [arg for arg in raw_jvm_args if arg not in removed_flags]
    audit = {
        "source_path": str(source_file),
        "source_sha256": hashlib.sha256(source_file.read_bytes()).hexdigest(),
        "source_matches": source_matches,
        "from_env_source": from_env_source,
        "server_options_source": server_options_source,
        "server_options_jvm_args_before_filter": raw_jvm_args,
        "removed_unloaded_mod_flags": removed_flags,
        "server_options_jvm_args_after_filter": filtered_jvm_args,
    }
    options = dict(options)
    options["jvm_args"] = filtered_jvm_args
    return options, audit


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
        "cpu": cpu,
        "physical": sorted(physical),
        "workers": sorted(workers),
        "quiet": quiet.as_dict(),
        "host_before": snapshot_host(),
        "jvm_args": server.jvmOptions(),
        "max_wait_fraction": MAX_WAIT_FRACTION,
    }

    try:
        server.start()
        server.wait_for_log(r"Loading Minecraft 26\.3 with Fabric Loader 0\.20\.1", 30)
        thread = fixture.ServerThread.of(server.pid)
        require(set(os.sched_getaffinity(thread.pid)) == workers, "JVM worker affinity changed")
        os.sched_setaffinity(thread.tid, {cpu})
        require(set(os.sched_getaffinity(thread.tid)) == {cpu}, "Server-thread pinning failed")
        result.update(pid=thread.pid, tid=thread.tid,
                      affinity={"server_thread": [cpu], "jvm_leader": sorted(workers)})

        def audit_tasks():
            controller = task_snapshot(os.getpid())
            jvm = task_snapshot(thread.pid)
            errors = audit(controller, jvm, thread.tid, cpu, physical, workers)
            require(not errors, "Affinity violations: " + json.dumps(errors))
            return {"controller": controller, "jvm": jvm, "violations": errors}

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
        result["world_before"] = {
            "world": world,
            "player": benchmark_player_state(bot),
        }

        function(server, "place")
        function(server, "load_preheat")
        preheat_start = game_time(server)
        preheat_log = sprint(server, PREHEAT_TICKS)
        preheat_end = game_time(server)
        preheat_elapsed = preheat_end - preheat_start
        require(preheat_elapsed in (PREHEAT_TICKS, PREHEAT_TICKS + 1),
                f"Unexpected preheat elapsed ticks: {preheat_elapsed}")
        preheat_check = verify_furnaces(server, "check_preheat")

        for pos in fixture.POSITIONS:
            reply = server.rcon(f"item replace block {pos} container.0 with minecraft:bedrock 2")
            require("replaced" in reply.lower(), f"Bedrock input transition failed at {pos}: {reply}")
        invalid_before_warmup = verify_furnaces(server, "check_invalid")

        warmup_start = game_time(server)
        warmup_log = sprint(server, WARMUP_TICKS)
        warmup_end = game_time(server)
        warmup_elapsed = warmup_end - warmup_start
        require(warmup_elapsed in (WARMUP_TICKS, WARMUP_TICKS + 1),
                f"Unexpected warmup elapsed ticks: {warmup_elapsed}")
        warmup_check = verify_furnaces(server, "check_invalid")

        measured_start = game_time(server)
        tasks_before = audit_tasks()
        frequency_samples = [cpu_frequency_observation(cpu)]
        frequency_stop = threading.Event()
        frequency_thread = threading.Thread(
            target=sample_cpu_frequency, args=(cpu, frequency_stop, frequency_samples), daemon=True
        )
        frequency_thread.start()
        try:
            with thread.window(MAX_WAIT_FRACTION) as window:
                measured_log = sprint(server, MEASURE_TICKS, timeout=900)
        finally:
            frequency_stop.set()
            frequency_thread.join(timeout=5)
            frequency_samples.append(cpu_frequency_observation(cpu))
        require(not frequency_thread.is_alive(), "CPU-frequency sampler did not stop")
        require(any(sample["frequency_khz"] is not None for sample in frequency_samples),
                "No CPU-frequency telemetry available on the measured core")
        tasks_after = audit_tasks()
        measured_end = game_time(server)
        elapsed = measured_end - measured_start
        require(elapsed in (MEASURE_TICKS, MEASURE_TICKS + 1),
                f"Unexpected measured elapsed ticks: {elapsed}")
        furnace_check = verify_furnaces(server, "check_invalid_after")
        bot.assert_connected()
        player_after = benchmark_player_state(bot)
        require(player_after == {"health": 20.0, "respawns": 0}, "Player survival changed")

        metrics = dict(window.result)
        require(metrics.get("quality_pass") is True, "Timed CPU window failed host-quality gate")
        cpu_ns = metrics.get("cpu_ns")
        wall_ns = metrics.get("wall_ns")
        require(type(cpu_ns) is int and cpu_ns > 0, "Invalid server-thread CPU counter")
        require(type(wall_ns) is int and wall_ns > 0, "Invalid wall-time counter")
        if "clock" in metrics:
            require(metrics["clock"] == "linux_schedstat_ns", "Unexpected CPU clock")
        if "cgroup_throttled" in metrics:
            require(metrics["cgroup_throttled"] == 0, "Cgroup throttling observed")
        if "runqueue_wait_fraction" in metrics:
            require(metrics["runqueue_wait_fraction"] <= MAX_WAIT_FRACTION,
                    "Server-thread runqueue wait exceeded limit")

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
            "warmup": {"requested_ticks": WARMUP_TICKS, "elapsed_ticks": warmup_elapsed,
                       "sprint_log": warmup_log, "check": warmup_check},
            "furnace_before": {"stage": "before-measurement", **warmup_check},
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
                "cpu_frequency": {
                    "cpu": cpu,
                    "before": frequency_samples[0],
                    "samples": frequency_samples[1:-1],
                    "after": frequency_samples[-1],
                    "summary": summarize_cpu_frequency(frequency_samples),
                },
                "sprint_log": measured_log,
                "tasks_before": tasks_before,
                "tasks_after": tasks_after,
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
    args = parser.parse_args()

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

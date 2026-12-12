"""Frozen contracts and offline verifier for the R-008 furnace A/A calibration."""
import json
import re
from math import isfinite
from pathlib import Path
from statistics import median

PROTOCOL = "r008-furnace-aa-v2"
PAIRS = (0, 1, 2, 3)
RUNS = (0, 1)
POPULATION = 96
PREHEAT_TICKS = 20
WARMUP_TICKS = 4050
MEASURE_TICKS = 40500
MAX_WAIT_FRACTION = 0.25
MARGIN_PERCENT = 5.0  # Exploratory resolution target, not a treatment or release threshold.
CONFIGURATION = {
    "lithium": True,
    "furnace_hits": False,
    "furnace_misses": False,
    "lookup": "off",
    "batch_crafting": False,
    "probe": False,
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))


def parse_game_time(reply):
    match = re.search(r"(-?\d+)\s+tick(?:\(s\))?\s*$", reply)
    require(match is not None, f"Cannot parse game time: {reply!r}")
    return int(match.group(1))


def valid_hash(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def check_run(run, pair, replicate):
    require(run["protocol"] == PROTOCOL and run["pair"] == pair and run["replicate"] == replicate,
            "Wrong run identity/protocol")
    require(run["configuration"] == CONFIGURATION, "Wrong timed configuration")
    require(run["configuration"]["probe"] is False, "Companion instrumentation present")
    require(valid_hash(run["inputs"]["fast-recipes.jar"]) and valid_hash(run["inputs"]["lithium.jar"]),
            "Invalid pinned mod hashes")
    require(valid_hash(run["fixture_sha256"]) and valid_hash(run["console_sha256"]), "Invalid evidence hash")
    require(isinstance(run["session"], str) and run["session"], "Missing fresh session")
    machine = run["runner"]["machine"]
    require(isinstance(machine["boot_id"], str) and machine["boot_id"], "Missing Linux boot identity")
    if machine["machine_id_sha256"] is not None:
        require(valid_hash(machine["machine_id_sha256"]), "Invalid machine-id digest")
    audit = run["lab_config_audit"]
    require(isinstance(audit["source_path"], str) and audit["source_path"], "Missing shared LabConfig source path")
    require(valid_hash(audit["source_sha256"]), "Invalid shared LabConfig source digest")
    require(audit["from_env_source"] and audit["server_options_source"], "Missing LabConfig source audit")
    raw_lab_args = audit["server_options_jvm_args_before_filter"]
    removed_flags = audit["removed_unloaded_mod_flags"]
    expected_removed = [arg for arg in raw_lab_args
                        if arg.lower().startswith("-dterrarasa.faultinjection=")]
    require(removed_flags == expected_removed, "LabConfig fault-injection audit mismatch")
    require(audit["server_options_jvm_args_after_filter"] ==
            [arg for arg in raw_lab_args if arg not in removed_flags], "LabConfig JVM-argument filter mismatch")
    if removed_flags:
        source_matches = audit["source_matches"]
        require(any("terrarasa" in item["text"].lower() or "faultinjection" in item["text"].lower()
                    for item in source_matches), "Removed LabConfig flag has no source-line attribution")
    require(type(run["pid"]) is int and run["pid"] > 0 and type(run["tid"]) is int and run["tid"] > 0,
            "Missing JVM/server-thread identity")
    require(run["cpu"] in run["physical"] and len(run["physical"]) == 2, "Invalid measured physical core")
    require(len(run["workers"]) >= 2 and not set(run["workers"]) & set(run["physical"]),
            "Controller/JVM workers overlap measured core")
    require(run["affinity"]["server_thread"] == [run["cpu"]]
            and run["affinity"]["jvm_leader"] == run["workers"], "Wrong thread affinity")
    quiet = run["quiet"]
    require(quiet["quiet"] is True and quiet["consecutive_quiet_samples"] >= 10
            and quiet["max_busy_percent"] == 10
            and quiet["max_cpu_pressure_some_avg10"] == 5
            and quiet["cpu"] == run["cpu"]
            and set(quiet["siblings"]) == set(run["physical"]), "Quiet-core gate failed")
    args = run["jvm_args"]
    for expected in (
        "-Dfastrecipes.furnaceHits=false",
        "-Dfastrecipes.furnaceMisses=false",
        "-Dfastrecipes.lookup=off",
        "-Dfastrecipes.batchCrafting=false",
    ):
        require(args.count(expected) == 1, "Missing/duplicate JVM flag " + expected)
    require(not any("furnace-probe" in x.lower() or "furnaceprobe" in x.lower() for x in args),
            "Probe present in timed JVM arguments")
    require(not any("terrarasa.faultinjection" in x.lower() for x in args),
            "Unloaded TerraRasa fault-injection property leaked into timed JVM")
    require(run["preheat"]["requested_ticks"] == PREHEAT_TICKS
            and run["preheat"]["elapsed_ticks"] in (PREHEAT_TICKS, PREHEAT_TICKS + 1)
            and run["preheat"]["check"]["verified_furnaces"] == POPULATION
            and run["preheat"]["check"]["verified_fuel_slot_count"] == 5, "Preheat fixture invalid")
    require(run["invalid_before_warmup"]["verified_furnaces"] == POPULATION
            and run["invalid_before_warmup"]["verified_fuel_slot_count"] == 5, "Invalid input setup invalid")
    require(run["warmup"]["requested_ticks"] == WARMUP_TICKS
            and run["warmup"]["elapsed_ticks"] in (WARMUP_TICKS, WARMUP_TICKS + 1)
            and run["warmup"]["check"]["verified_furnaces"] == POPULATION
            and run["warmup"]["check"]["verified_fuel_slot_count"] == 5, "Warmup fixture invalid")
    require(run["furnace_before"]["verified_furnaces"] == POPULATION
            and run["furnace_after"]["verified_furnaces"] == POPULATION
            and run["furnace_after"]["verified_fuel_slot_count"] == 3, "Furnace state verification failed")
    require(run["furnace_before"]["stage"] == "before-measurement"
            and run["furnace_after"]["stage"] == "after-measurement", "Wrong furnace verification boundary")
    m = run["measurement"]
    require(m["requested_ticks"] == MEASURE_TICKS and m["elapsed_ticks"] in (MEASURE_TICKS, MEASURE_TICKS + 1),
            "Wrong measured tick interval")
    require(m["furnaces"] == POPULATION and m["furnace_ticks"] == POPULATION * m["elapsed_ticks"],
            "Wrong furnace-tick denominator")
    frequency = m["cpu_frequency"]
    observations = [frequency["before"], *frequency["samples"], frequency["after"]]
    require(frequency["cpu"] == run["cpu"] and len(observations) >= 2,
            "Missing measured-core CPU-frequency observations")
    require(all(item["cpu"] == run["cpu"] and type(item["monotonic_ns"]) is int
                and item["monotonic_ns"] > 0 for item in observations),
            "Invalid CPU-frequency sample identity")
    values = [item["frequency_khz"] for item in observations if item["frequency_khz"] is not None]
    require(values, "No numeric CPU-frequency observations")
    require(frequency["summary"]["sample_count"] == len(observations)
            and frequency["summary"]["frequency_observation_count"] == len(values)
            and frequency["summary"]["min_khz"] == min(values)
            and frequency["summary"]["max_khz"] == max(values),
            "CPU-frequency summary mismatch")
    require(type(m["cpu_ns"]) is int and m["cpu_ns"] > 0
            and type(m["wall_ns"]) is int and m["wall_ns"] > 0, "Invalid CPU/wall counters")
    require(isinstance(m["cpu_ns_per_game_tick"], (int, float)) and isfinite(m["cpu_ns_per_game_tick"])
            and abs(m["cpu_ns_per_game_tick"] - m["cpu_ns"] / m["elapsed_ticks"]) < 0.01,
            "Wrong CPU/game-tick normalization")
    require(isinstance(m["cpu_ns_per_furnace_tick"], (int, float))
            and abs(m["cpu_ns_per_furnace_tick"] - m["cpu_ns"] / m["furnace_ticks"]) < 0.01,
            "Wrong CPU/furnace-tick normalization")
    require(run["max_wait_fraction"] == MAX_WAIT_FRACTION, "Wrong runqueue wait threshold")
    window = m["window"]
    require(window.get("quality_pass") is True, "Timed window failed host-quality gate")
    require(window.get("max_wait_fraction") == MAX_WAIT_FRACTION, "Wrong measured runqueue threshold")
    require(window.get("cpu_ns") == m["cpu_ns"] and window.get("wall_ns") == m["wall_ns"],
            "Raw timing counters disagree")
    if "clock" in window:
        require(window["clock"] == "linux_schedstat_ns", "Unexpected CPU clock")
    if "cgroup_throttled" in window:
        require(window["cgroup_throttled"] == 0, "Cgroup throttling")
    if "runqueue_wait_fraction" in window:
        require(window["runqueue_wait_fraction"] <= run["max_wait_fraction"], "Runqueue wait exceeded limit")
    require(run["world_before"] == run["world_after"], "World/player state changed")
    require(run["world_before"]["player"] == {"health": 20.0, "respawns": 0}, "Invalid initial player state")
    require(run["world_after"]["player"] == {"health": 20.0, "respawns": 0}, "Invalid final player state")
    require(run["suspicious_lines"] == [], "Unexpected server diagnostics")
    for boundary in ("tasks_before", "tasks_after"):
        require(m[boundary]["violations"] == [], "Affinity audit failed")
    return run


def check_pair(root, pair):
    manifest = read(root, "manifest.json")
    require(manifest["protocol"] == PROTOCOL and manifest["diagnostic_only"] is True
            and manifest["pair"] == pair and manifest["runs"] == 2, "Wrong pair manifest")
    require((manifest["population"], manifest["preheat_ticks"], manifest["warmup_ticks"],
             manifest["measured_ticks"]) == (POPULATION, PREHEAT_TICKS, WARMUP_TICKS, MEASURE_TICKS),
            "Wrong frozen schedule")
    require(manifest["configuration"] == CONFIGURATION, "Wrong pair configuration")
    require(manifest["max_wait_fraction"] == MAX_WAIT_FRACTION, "Wrong pair runqueue wait threshold")
    require(valid_hash(manifest["inputs"]["fast-recipes.jar"])
            and valid_hash(manifest["inputs"]["lithium.jar"]), "Invalid shared inputs")
    require(manifest["runner"]["hostname"] and manifest["cpu"] in manifest["physical"]
            and len(manifest["physical"]) == 2 and len(manifest["workers"]) >= 2
            and not set(manifest["workers"]) & set(manifest["physical"]), "Invalid pair host")
    runs = [check_run(read(root, f"run-{replicate}.json"), pair, replicate) for replicate in RUNS]
    completed = read(root, "completed.json")
    require(completed == {
        "protocol": PROTOCOL, "pair": pair,
        "sessions": [run["session"] for run in runs], "runs": 2,
    }, "Incomplete pair completion record")
    require(runs[0]["session"] != runs[1]["session"] and runs[0]["pid"] != runs[1]["pid"],
            "Pair did not use two fresh JVMs")
    shared = ("runner", "cpu", "physical", "workers", "inputs", "fixture_sha256", "jvm_args",
              "affinity", "max_wait_fraction", "lab_config_audit")
    for key in shared:
        require(runs[0][key] == runs[1][key], "Pair mismatch: " + key)
    require(runs[0]["runner"] == manifest["runner"] and runs[0]["cpu"] == manifest["cpu"]
            and runs[0]["physical"] == manifest["physical"] and runs[0]["workers"] == manifest["workers"],
            "Run escaped its same-runner pair")
    require(manifest["lab_config_audit"] == runs[0]["lab_config_audit"],
            "Manifest LabConfig audit differs from run evidence")
    for replicate in RUNS:
        log = (root / f"console-{replicate}.log").read_text(encoding="utf-8", errors="replace")
        require("Loading Minecraft 26.3 with Fabric Loader 0.20.1" in log, "Wrong server/loader")
        require("Sprint completed" in log, "Missing sprint completion log")
        require(hash_file(root / f"console-{replicate}.log") == runs[replicate]["console_sha256"],
                "Console digest mismatch")
    first = runs[0]["measurement"]["cpu_ns_per_game_tick"]
    second = runs[1]["measurement"]["cpu_ns_per_game_tick"]
    delta = 100.0 * (second / first - 1.0)
    return {
        "pair": pair,
        "runner": manifest["runner"],
        "cpu": manifest["cpu"],
        "runs": runs,
        "first_cpu_ns_per_game_tick": first,
        "second_cpu_ns_per_game_tick": second,
        "second_vs_first_percent": delta,
        "absolute_pair_delta_percent": abs(delta),
    }


def hash_file(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(pairs):
    deltas = [pair["second_vs_first_percent"] for pair in pairs]
    absolute = [abs(value) for value in deltas]
    measurements = [run["measurement"] for pair in pairs for run in pair["runs"]]
    frequency_observations = []
    for measurement in measurements:
        frequency = measurement["cpu_frequency"]
        frequency_observations.extend([frequency["before"], *frequency["samples"], frequency["after"]])
    frequency_values = [item["frequency_khz"] for item in frequency_observations
                        if item["frequency_khz"] is not None]
    boot_ids = sorted({pair["runner"]["machine"]["boot_id"] for pair in pairs})
    machine_ids = sorted({pair["runner"]["machine"]["machine_id_sha256"] for pair in pairs
                          if pair["runner"]["machine"]["machine_id_sha256"]})
    return {
        "host_identity": {
            "unique_boot_ids": boot_ids,
            "unique_machine_id_sha256": machine_ids,
            "unique_hostnames": sorted({pair["runner"]["hostname"] for pair in pairs}),
        },
        "cpu_frequency_khz": {
            "observation_count": len(frequency_observations),
            "numeric_observation_count": len(frequency_values),
            "min": min(frequency_values) if frequency_values else None,
            "median": median(frequency_values) if frequency_values else None,
            "max": max(frequency_values) if frequency_values else None,
        },
        "pairs": len(pairs),
        "fresh_jvms": len(measurements),
        "configuration": CONFIGURATION,
        "measured_ticks_requested": MEASURE_TICKS,
        "furnaces": POPULATION,
        "median_cpu_ns_per_game_tick": median(m["cpu_ns_per_game_tick"] for m in measurements),
        "median_cpu_ns_per_furnace_tick": median(m["cpu_ns_per_furnace_tick"] for m in measurements),
        "pair_deltas_percent": deltas,
        "median_signed_pair_delta_percent": median(deltas),
        "median_absolute_pair_delta_percent": median(absolute),
        "maximum_absolute_pair_delta_percent": max(absolute),
        "exploratory_margin_percent": MARGIN_PERCENT,
        "resolution_screen": median(absolute) <= MARGIN_PERCENT,
        "interpretation": "A/A calibration only; does not authorize treatment or release changes.",
    }

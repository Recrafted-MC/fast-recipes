"""Frozen contracts and offline verifier for the R-008 furnace A/A calibration."""
import json
import re
from math import isfinite
from pathlib import Path
from statistics import median

PROTOCOL = "r008-furnace-aa-v3"
PAIRS = (0, 1, 2, 3)
RUNS = (0, 1)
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


def relative_range_percent(values):
    center = median(values)
    require(center > 0, "Cannot calculate stationarity around a zero CPU rate")
    return 100.0 * (max(values) - min(values)) / center


def check_run(run, pair, replicate):
    require(run["protocol"] == PROTOCOL and run["pair"] == pair and run["replicate"] == replicate,
            "Wrong run identity/protocol")
    require(run["configuration"] == CONFIGURATION, "Wrong timed configuration")
    require(run["configuration"]["probe"] is False, "Companion instrumentation present")
    require(valid_hash(run["inputs"]["fast-recipes.jar"]) and valid_hash(run["inputs"]["lithium.jar"]),
            "Invalid pinned mod hashes")
    require(valid_hash(run["fixture_sha256"]) and valid_hash(run["console_sha256"]), "Invalid evidence hash")
    require(isinstance(run["session"], str) and run["session"], "Missing fresh session")
    require(type(run["pid"]) is int and run["pid"] > 0 and type(run["tid"]) is int and run["tid"] > 0,
            "Missing JVM/server-thread identity")
    machine = run["runner"]["machine"]
    require(isinstance(machine["boot_id"], str) and machine["boot_id"], "Missing Linux boot identity")
    if machine["machine_id_sha256"] is not None:
        require(valid_hash(machine["machine_id_sha256"]), "Invalid machine-id digest")

    lab_audit = run["lab_config_audit"]
    require(isinstance(lab_audit["source_path"], str) and lab_audit["source_path"],
            "Missing shared LabConfig source path")
    require(valid_hash(lab_audit["source_sha256"]), "Invalid shared LabConfig source digest")
    require(lab_audit["from_env_source"] and lab_audit["server_options_source"],
            "Missing LabConfig source audit")
    require(isinstance(lab_audit["server_options_jvm_args"], list),
            "Missing LabConfig server JVM arguments")

    process_audit = run["server_process_audit"]
    require(isinstance(process_audit["source_path"], str) and process_audit["source_path"],
            "Missing shared ServerProcess source path")
    require(valid_hash(process_audit["source_sha256"]), "Invalid ServerProcess source digest")
    require(process_audit["constructor_source"] and process_audit["jvm_options_source"]
            and process_audit["start_source"], "Missing ServerProcess source audit")
    require(process_audit["actual_jvm_args"] == run["jvm_args"]
            and process_audit["jvm_args_after_filter"] == run["jvm_args"],
            "ServerProcess JVM argument audit mismatch")
    require(process_audit["jvm_args_before_filter"].count("-Dterrarasa.faultInjection=true") == 1
            and process_audit["removed_unloaded_mod_flags"] == ["-Dterrarasa.faultInjection=true"],
            "Unexpected ServerProcess fault-injection filter record")
    require(process_audit["filter_scope"] == "R-008 per-instance ServerProcess.jvmOptions override only",
            "Unexpected scope for JVM option filter")
    require(any("FAULT_INJECTION_PROPERTY" in item["text"] and "self.jvm_args" in item["text"]
                for item in process_audit["source_matches"]),
            "ServerProcess source does not ground the removed flag")
    require(isinstance(process_audit["process_cmdline"], list)
            and not any("terrarasa.faultinjection" in item.lower()
                        for item in process_audit["process_cmdline"]),
            "Launched process command line contains TerraRasa fault-injection property")
    java_env = process_audit["java_option_environment"]
    require(not any(value and "terrarasa.faultinjection" in value.lower() for value in java_env.values()),
            "Unloaded TerraRasa fault-injection property leaked through Java option environment")

    require(run["cpu"] in run["physical"] and len(run["physical"]) == 2, "Invalid measured physical core")
    require(len(run["workers"]) >= 2 and not set(run["workers"]) & set(run["physical"]),
            "Controller/measurement affinity overlap")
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
            "Probe present in timed JVM")

    require(run["preheat"]["requested_ticks"] == PREHEAT_TICKS
            and run["preheat"]["elapsed_ticks"] in (PREHEAT_TICKS, PREHEAT_TICKS + 1)
            and run["preheat"]["check"]["verified_furnaces"] == POPULATION
            and run["preheat"]["check"]["verified_fuel_slot_count"] == 1,
            "Preheat fixture invalid")
    require(run["invalid_before_warmup"]["verified_furnaces"] == POPULATION
            and run["invalid_before_warmup"]["verified_fuel_slot_count"] == 1,
            "Invalid input setup invalid")

    stability = run["stability"]
    probes = stability["probes"]
    require(stability["accepted"] is True
            and stability["max_probe_windows"] == STABILITY_PROBE_MAX
            and stability["required_consecutive_windows"] == STABILITY_CONSECUTIVE
            and stability["range_limit_percent"] == STABILITY_RANGE_LIMIT_PERCENT,
            "Wrong stability-gate configuration")
    require(STABILITY_CONSECUTIVE <= len(probes) <= STABILITY_PROBE_MAX,
            "Wrong number of stability probes")
    for probe_index, probe in enumerate(probes):
        require(probe["probe"] == probe_index, "Wrong stability-probe index")
        warm = probe["warmup"]
        require(warm["index"] == probe_index and warm["phase"] == "stability"
                and warm["requested_ticks"] == WARMUP_TICKS
                and warm["elapsed_ticks"] in (WARMUP_TICKS, WARMUP_TICKS + 1)
                and warm["check"]["verified_furnaces"] == POPULATION
                and warm["check"]["verified_fuel_slot_count"] == 1,
                "Stability-probe warmup failed")
        measurement = probe["measurement"]
        require(measurement["index"] == probe_index and measurement["phase"] == "stability"
                and measurement["requested_ticks"] == MEASURE_SEGMENT_TICKS
                and measurement["elapsed_ticks"] in (MEASURE_SEGMENT_TICKS, MEASURE_SEGMENT_TICKS + 1)
                and type(measurement["cpu_ns"]) is int and measurement["cpu_ns"] > 0
                and type(measurement["wall_ns"]) is int and measurement["wall_ns"] > 0,
                "Invalid stability-probe measurement")
        require(abs(measurement["cpu_ns_per_game_tick"]
                    - measurement["cpu_ns"] / measurement["elapsed_ticks"]) < 0.01,
                "Wrong stability-probe CPU normalization")
        window = measurement["window"]
        require(window.get("quality_pass") is True
                and window.get("clock") == "linux_schedstat_ns"
                and window.get("cpu_ns") == measurement["cpu_ns"]
                and window.get("wall_ns") == measurement["wall_ns"]
                and window.get("cgroup_throttled") == 0
                and window.get("runqueue_wait_fraction") is not None
                and window["runqueue_wait_fraction"] <= MAX_WAIT_FRACTION,
                "Stability-probe CPU host-quality validation failed")
        require(measurement["furnace_after"]["verified_furnaces"] == POPULATION
                and measurement["furnace_after"]["verified_fuel_slot_count"] == 1,
                "Stability-probe furnace validation failed")
        frequency = measurement["cpu_frequency"]
        observations = [frequency["before"], *frequency["samples"], frequency["after"]]
        require(frequency["cpu"] == run["cpu"] and len(observations) >= 2
                and all(item["cpu"] == run["cpu"] and type(item["monotonic_ns"]) is int
                        and item["monotonic_ns"] > 0 for item in observations),
                "Invalid stability-probe CPU-frequency identity")
        frequency_values = [item["frequency_khz"] for item in observations
                            if item["frequency_khz"] is not None]
        require(frequency_values
                and frequency["summary"]["sample_count"] == len(observations)
                and frequency["summary"]["frequency_observation_count"] == len(frequency_values)
                and frequency["summary"]["min_khz"] == min(frequency_values)
                and frequency["summary"]["max_khz"] == max(frequency_values),
                "Stability-probe CPU-frequency summary mismatch")
        for boundary in ("tasks_before", "tasks_after"):
            require(measurement[boundary]["violations"] == [],
                    "Stability-probe affinity audit failed")
        recharge = probe["recharge"]
        require(recharge["after_index"] == probe_index and recharge["phase"] == "stability"
                and recharge["requested_ticks"] == RECHARGE_TICKS
                and recharge["elapsed_ticks"] in (RECHARGE_TICKS, RECHARGE_TICKS + 1)
                and recharge["check"]["verified_furnaces"] == POPULATION
                and recharge["check"]["verified_fuel_slot_count"] == 1
                and recharge["invalid_check"]["verified_furnaces"] == POPULATION
                and recharge["invalid_check"]["verified_fuel_slot_count"] == 1,
                "Stability-probe fuel recharge failed")
    accepted_indices = list(range(len(probes) - STABILITY_CONSECUTIVE, len(probes)))
    require(stability["accepted_window_indices"] == accepted_indices,
            "Stability gate accepted the wrong consecutive windows")
    accepted_rates = [probes[index]["measurement"]["cpu_ns_per_game_tick"] for index in accepted_indices]
    accepted_range = relative_range_percent(accepted_rates)
    require(accepted_range <= STABILITY_RANGE_LIMIT_PERCENT
            and abs(stability["accepted_range_percent"] - accepted_range) < 0.01,
            "Stability gate did not meet its declared CPU-rate range")

    warmup = run["warmup"]
    warmups = warmup["segments"]
    require(len(warmups) == MEASUREMENT_SEGMENTS
            and warmup["requested_ticks_per_segment"] == WARMUP_TICKS
            and warmup["total_requested_ticks"] == WARMUP_TICKS * MEASUREMENT_SEGMENTS
            and warmup["total_elapsed_ticks"] == sum(item["elapsed_ticks"] for item in warmups),
            "Wrong primary measurement warmup schedule")
    for item in warmups:
        require(item["requested_ticks"] == WARMUP_TICKS
                and item["elapsed_ticks"] in (WARMUP_TICKS, WARMUP_TICKS + 1)
                and item["check"]["verified_furnaces"] == POPULATION
                and item["check"]["verified_fuel_slot_count"] == 1,
                "Primary measurement warmup failed")

    recharges = run["recharges"]
    require(len(recharges) == MEASUREMENT_SEGMENTS - 1, "Wrong number of primary fuel recharges")
    for item in recharges:
        require(item["requested_ticks"] == RECHARGE_TICKS
                and item["elapsed_ticks"] in (RECHARGE_TICKS, RECHARGE_TICKS + 1)
                and item["check"]["verified_furnaces"] == POPULATION
                and item["check"]["verified_fuel_slot_count"] == 1
                and item["invalid_check"]["verified_furnaces"] == POPULATION
                and item["invalid_check"]["verified_fuel_slot_count"] == 1,
                "Primary fuel recharge failed")

    require(run["furnace_before"]["verified_furnaces"] == POPULATION
            and run["furnace_before"]["verified_fuel_slot_count"] == 1
            and run["furnace_after"]["verified_furnaces"] == POPULATION
            and run["furnace_after"]["verified_fuel_slot_count"] == 1,
            "Furnace state verification failed")
    require(run["furnace_before"]["stage"] == "before-measurement"
            and run["furnace_after"]["stage"] == "after-measurement",
            "Wrong furnace verification boundary")

    m = run["measurement"]
    require(m["requested_ticks"] == MEASURE_TICKS
            and MEASURE_TICKS <= m["elapsed_ticks"] <= MEASURE_TICKS + MEASUREMENT_SEGMENTS,
            "Wrong aggregate measured tick interval")
    segments = m["segments"]
    require(len(segments) == MEASUREMENT_SEGMENTS, "Wrong number of measured segments")
    for item in segments:
        require(item["requested_ticks"] == MEASURE_SEGMENT_TICKS
                and item["elapsed_ticks"] in (MEASURE_SEGMENT_TICKS, MEASURE_SEGMENT_TICKS + 1),
                "Wrong measured segment tick interval")
        require(type(item["cpu_ns"]) is int and item["cpu_ns"] > 0
                and type(item["wall_ns"]) is int and item["wall_ns"] > 0,
                "Invalid per-segment CPU/wall counters")
        require(abs(item["cpu_ns_per_game_tick"] - item["cpu_ns"] / item["elapsed_ticks"]) < 0.01,
                "Wrong per-segment CPU normalization")
        require(item["window"].get("quality_pass") is True,
                "A measured CPU segment failed host-quality gate")
        if "runqueue_wait_fraction" in item["window"]:
            require(item["window"]["runqueue_wait_fraction"] <= MAX_WAIT_FRACTION,
                    "Per-segment runqueue wait exceeded limit")
        require(item["furnace_after"]["verified_furnaces"] == POPULATION
                and item["furnace_after"]["verified_fuel_slot_count"] == 1,
                "A measured segment ended without all furnaces lit")
    require(m["elapsed_ticks"] == sum(item["elapsed_ticks"] for item in segments),
            "Aggregate measured tick count disagrees with segments")
    require(m["cpu_ns"] == sum(item["cpu_ns"] for item in segments)
            and m["wall_ns"] == sum(item["wall_ns"] for item in segments),
            "Aggregate CPU/wall counters disagree with segments")
    require(m["furnaces"] == POPULATION and m["furnace_ticks"] == POPULATION * m["elapsed_ticks"],
            "Wrong furnace-tick denominator")
    require(isinstance(m["cpu_ns_per_game_tick"], (int, float)) and isfinite(m["cpu_ns_per_game_tick"])
            and abs(m["cpu_ns_per_game_tick"] - m["cpu_ns"] / m["elapsed_ticks"]) < 0.01,
            "Wrong CPU/game-tick normalization")
    require(isinstance(m["cpu_ns_per_furnace_tick"], (int, float))
            and abs(m["cpu_ns_per_furnace_tick"] - m["cpu_ns"] / m["furnace_ticks"]) < 0.01,
            "Wrong CPU/furnace-tick normalization")
    rates = [item["cpu_ns_per_game_tick"] for item in segments]
    stationarity_range = relative_range_percent(rates)
    require(stationarity_range <= MEASUREMENT_STATIONARITY_LIMIT_PERCENT
            and m["stationarity"]["limit_percent"] == MEASUREMENT_STATIONARITY_LIMIT_PERCENT
            and abs(m["stationarity"]["relative_range_percent"] - stationarity_range) < 0.01,
            "Primary measurement windows are non-stationary")

    window = m["window"]
    require(window.get("quality_pass") is True, "Aggregate timed CPU window failed host-quality gate")
    require(window.get("max_wait_fraction") == MAX_WAIT_FRACTION, "Wrong measured runqueue threshold")
    require(window.get("cpu_ns") == m["cpu_ns"] and window.get("wall_ns") == m["wall_ns"],
            "Aggregate raw timing counters disagree")
    require(len(window["segments"]) == MEASUREMENT_SEGMENTS
            and all(item.get("quality_pass") is True for item in window["segments"]),
            "Aggregate CPU window omitted a segment")
    require(window.get("cgroup_throttled") == 0, "Cgroup throttling")
    require(window.get("runqueue_wait_fraction") is not None
            and window["runqueue_wait_fraction"] <= MAX_WAIT_FRACTION,
            "Aggregate runqueue wait exceeded limit")
    require(window.get("clock") == "linux_schedstat_ns", "Unexpected CPU clock")

    frequency = m["cpu_frequency"]
    observations = [frequency["before"], *frequency["samples"], frequency["after"]]
    require(frequency["cpu"] == run["cpu"] and len(observations) >= 2,
            "Missing measured-core CPU-frequency observations")
    require(len(frequency["segments"]) == MEASUREMENT_SEGMENTS,
            "Missing per-segment CPU-frequency observations")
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

    for boundary in ("tasks_before", "tasks_after"):
        require(len(m[boundary]) == MEASUREMENT_SEGMENTS
                and all(item["violations"] == [] for item in m[boundary]),
                "Affinity audit failed")
    require(run["world_before"] == run["world_after"], "World/player state changed")
    require(run["world_before"]["player"] == {"health": 20.0, "respawns": 0},
            "Invalid initial player state")
    require(run["world_after"]["player"] == {"health": 20.0, "respawns": 0},
            "Invalid final player state")
    require(run["suspicious_lines"] == [], "Unexpected server diagnostics")
    return run


def check_pair(root, pair):
    manifest = read(root, "manifest.json")
    require(manifest["protocol"] == PROTOCOL and manifest["diagnostic_only"] is True
            and manifest["pair"] == pair and manifest["runs"] == 2, "Wrong pair manifest")
    require((manifest["population"], manifest["preheat_ticks"], manifest["warmup_ticks"],
             manifest["measured_ticks"], manifest["measurement_segments"],
             manifest["measure_segment_ticks"], manifest["recharge_ticks"],
             manifest["stability_probe_max"], manifest["stability_consecutive"],
             manifest["stability_range_limit_percent"], manifest["measurement_stationarity_limit_percent"]) ==
            (POPULATION, PREHEAT_TICKS, WARMUP_TICKS, MEASURE_TICKS, MEASUREMENT_SEGMENTS,
             MEASURE_SEGMENT_TICKS, RECHARGE_TICKS, STABILITY_PROBE_MAX, STABILITY_CONSECUTIVE,
             STABILITY_RANGE_LIMIT_PERCENT, MEASUREMENT_STATIONARITY_LIMIT_PERCENT), "Wrong frozen schedule")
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
    shared = ("runner", "cpu", "physical", "workers", "inputs", "fixture_sha256",
              "affinity", "max_wait_fraction", "lab_config_audit")
    for key in shared:
        require(runs[0][key] == runs[1][key], "Pair mismatch: " + key)
    require(runs[0]["runner"] == manifest["runner"] and runs[0]["cpu"] == manifest["cpu"]
            and runs[0]["physical"] == manifest["physical"] and runs[0]["workers"] == manifest["workers"],
            "Run escaped its same-runner pair")
    require(manifest["lab_config_audit"] == runs[0]["lab_config_audit"],
            "Manifest LabConfig audit differs from run evidence")
    for replicate in RUNS:
        require(read(root, f"runtime-audit-{replicate}.json") == runs[replicate]["server_process_audit"],
                "Runtime ServerProcess audit artifact mismatch")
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
        "stability_probe_counts": [len(run["stability"]["probes"]) for pair in pairs for run in pair["runs"]],
        "measurement_stationarity_ranges_percent": [run["measurement"]["stationarity"]["relative_range_percent"] for pair in pairs for run in pair["runs"]],
        "exploratory_margin_percent": MARGIN_PERCENT,
        "resolution_screen": median(absolute) <= MARGIN_PERCENT,
        "interpretation": "A/A calibration only; does not authorize treatment or release changes.",
    }

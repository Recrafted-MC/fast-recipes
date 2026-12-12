import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).with_name("furnace-aa-calibration-spec.py")
loader = importlib.util.spec_from_file_location("spec", path)
spec = importlib.util.module_from_spec(loader)
loader.loader.exec_module(spec)


def sample_run(pair=0, replicate=0, hostname="runner-a"):
    physical = [2, 3]
    workers = [0, 1]
    args = ["-Xms1G", "-Xmx4G", "-XX:+UseZGC",
            "-Dfastrecipes.furnaceHits=false", "-Dfastrecipes.furnaceMisses=false",
            "-Dfastrecipes.lookup=off", "-Dfastrecipes.batchCrafting=false"]
    def raw_window(cpu_value, wall_value=2000000000):
        return {"clock": "linux_schedstat_ns", "cpu_ns": cpu_value, "wall_ns": wall_value,
                "quality_pass": True, "max_wait_fraction": 0.25,
                "cgroup_throttled": 0, "runqueue_wait_fraction": 0.01}
    def freq(n):
        return {"cpu": 2, "monotonic_ns": n, "frequency_khz": 2500000,
                "frequency_source": "proc_cpuinfo_mhz"}
    frequency_observations = [freq(n) for n in range(1, 9)]
    frequency_segments = [
        {"segment": i, "before": freq(10+i*2), "samples": [], "after": freq(11+i*2)}
        for i in range(4)
    ]
    frequency = {
        "cpu": 2, "before": frequency_observations[0],
        "samples": frequency_observations[1:-1], "after": frequency_observations[-1],
        "segments": frequency_segments,
        "summary": {"sample_count": 8, "frequency_observation_count": 8,
                    "sources": ["proc_cpuinfo_mhz"], "min_khz": 2500000,
                    "median_khz": 2500000, "max_khz": 2500000},
    }
    probe_rates = [280000.0, 281000.0, 282000.0]
    probes = []
    for i, rate in enumerate(probe_rates):
        cpu_value = int(rate * 10126)
        probes.append({
            "probe": i,
            "warmup": {"index": i, "phase": "stability", "requested_ticks": 4050, "elapsed_ticks": 4051,
                       "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1}},
            "measurement": {
                "index": i, "phase": "stability", "requested_ticks": 10125, "elapsed_ticks": 10126,
                "cpu_ns": cpu_value, "wall_ns": 2000000000,
                "cpu_ns_per_game_tick": cpu_value / 10126,
                "window": raw_window(cpu_value),
                "furnace_after": {"verified_furnaces": 96, "verified_fuel_slot_count": 1},
                "tasks_before": {"violations": []}, "tasks_after": {"violations": []},
                "cpu_frequency": {
                    "cpu": 2, "before": freq(30+i*2), "samples": [], "after": freq(31+i*2),
                    "summary": {"sample_count": 2, "frequency_observation_count": 2,
                                "sources": ["proc_cpuinfo_mhz"], "min_khz": 2500000,
                                "median_khz": 2500000, "max_khz": 2500000},
                },
            },
            "recharge": {"after_index": i, "phase": "stability", "requested_ticks": 2000,
                         "elapsed_ticks": 2001,
                         "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1},
                         "invalid_check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1}},
        })
    accepted_rates = [item["measurement"]["cpu_ns_per_game_tick"] for item in probes]
    accepted_range = spec.relative_range_percent(accepted_rates)

    segment_cpu = [3000000000, 3010000000, 2990000000, 3000000000]
    measurement_segments = []
    for i, cpu_value in enumerate(segment_cpu):
        measurement_segments.append({
            "index": i, "phase": "measurement", "requested_ticks": 10125, "elapsed_ticks": 10126,
            "cpu_ns": cpu_value, "wall_ns": 2000000000,
            "cpu_ns_per_game_tick": cpu_value / 10126,
            "window": raw_window(cpu_value), "sprint_log": "Sprint completed",
            "furnace_after": {"verified_furnaces": 96, "verified_fuel_slot_count": 1},
            "tasks_before": {"violations": []}, "tasks_after": {"violations": []},
            "cpu_frequency": {
                "cpu": 2, "before": freq(10+i*2), "samples": [], "after": freq(11+i*2),
                "summary": {"sample_count": 2, "frequency_observation_count": 2,
                            "sources": ["proc_cpuinfo_mhz"], "min_khz": 2500000,
                            "median_khz": 2500000, "max_khz": 2500000},
            },
        })
    total_cpu = sum(segment_cpu)
    total_wall = 8000000000
    rates = [item["cpu_ns_per_game_tick"] for item in measurement_segments]
    stationarity_range = spec.relative_range_percent(rates)
    aggregate_window = {
        "clock": "linux_schedstat_ns", "cpu_ns": total_cpu, "wall_ns": total_wall,
        "quality_pass": True, "max_wait_fraction": 0.25, "cgroup_throttled": 0,
        "runqueue_wait_fraction": 0.01,
        "segments": [item["window"] for item in measurement_segments],
    }
    measurement = {
        "requested_ticks": 40500, "elapsed_ticks": 40504, "furnaces": 96,
        "furnace_ticks": 96 * 40504, "cpu_ns": total_cpu, "wall_ns": total_wall,
        "cpu_ns_per_game_tick": total_cpu / 40504,
        "cpu_ns_per_furnace_tick": total_cpu / (96 * 40504),
        "window": aggregate_window, "segments": measurement_segments,
        "stationarity": {"relative_range_percent": stationarity_range, "limit_percent": 5.0,
                         "segment_cpu_ns_per_game_tick": rates},
        "cpu_frequency": frequency, "sprint_log": ["Sprint completed"] * 4,
        "tasks_before": [{"violations": []} for _ in range(4)],
        "tasks_after": [{"violations": []} for _ in range(4)],
    }
    lab_audit = {
        "source_path": "/workspace/mc-tooling/mc-lab/mc_lab/profile.py",
        "source_sha256": "d" * 64, "source_matches": [],
        "from_env_source": "def from_env(cls): ...",
        "server_options_source": "def server_options(self): ...",
        "server_options_jvm_args": [],
    }
    server_audit = {
        "source_path": "/workspace/mc-tooling/mc-testkit/mc_testkit/server.py",
        "source_sha256": "f" * 64,
        "source_matches": [{"source": "jvmOptions", "line": 6,
                            "text": 'f"-D{FAULT_INJECTION_PROPERTY}=true", *self.jvm_args]' }],
        "constructor_source": "def __init__(self): ...",
        "jvm_options_source": "def jvmOptions(self): ...",
        "start_source": "def start(self): self.jvmOptions()",
        "java_option_environment": {"JAVA_TOOL_OPTIONS": None, "JDK_JAVA_OPTIONS": None, "_JAVA_OPTIONS": None},
        "instance_jvm_args": args[3:],
        "jvm_args_before_filter": args[:3] + ["-Dterrarasa.faultInjection=true"] + args[3:],
        "removed_unloaded_mod_flags": ["-Dterrarasa.faultInjection=true"],
        "jvm_args_after_filter": args,
        "filter_scope": "R-008 per-instance ServerProcess.jvmOptions override only",
        "actual_jvm_args": args, "process_cmdline": ["/usr/bin/java", *args],
    }
    return {
        "protocol": spec.PROTOCOL, "pair": pair, "replicate": replicate,
        "session": f"session-{pair}-{replicate}", "pid": 1000 + pair * 2 + replicate,
        "tid": 1001 + pair * 2 + replicate, "configuration": dict(spec.CONFIGURATION),
        "inputs": {"fast-recipes.jar": "a" * 64, "lithium.jar": "b" * 64},
        "fixture_sha256": "c" * 64, "console_sha256": "e" * 64,
        "runner": {"hostname": hostname,
                   "machine": {"hostname": hostname, "boot_id": "boot-123", "machine_id_sha256": "a" * 64},
                   "runner_name": "GitHub Actions", "runner_os": "Linux"},
        "lab_config_audit": lab_audit, "server_process_audit": server_audit,
        "cpu": 2, "physical": physical, "workers": workers,
        "quiet": {"quiet": True, "consecutive_quiet_samples": 10,
                  "max_busy_percent": 10, "max_cpu_pressure_some_avg10": 5,
                  "cpu": 2, "siblings": physical},
        "affinity": {"server_thread": [2], "jvm_leader": workers},
        "jvm_args": args, "max_wait_fraction": 0.25,
        "preheat": {"requested_ticks": 20, "elapsed_ticks": 21,
                    "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1}},
        "invalid_before_warmup": {"verified_furnaces": 96, "verified_fuel_slot_count": 1},
        "stability": {
            "accepted": True, "max_probe_windows": 8, "required_consecutive_windows": 3,
            "range_limit_percent": 3.0, "accepted_window_indices": [0, 1, 2],
            "accepted_range_percent": accepted_range, "probes": probes,
        },
        "warmup": {
            "requested_ticks_per_segment": 4050, "total_requested_ticks": 16200,
            "total_elapsed_ticks": 16204,
            "segments": [
                {"index": i, "phase": "measurement", "requested_ticks": 4050, "elapsed_ticks": 4051,
                 "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1}}
                for i in range(4)
            ],
        },
        "recharges": [
            {"after_index": i, "phase": "measurement", "requested_ticks": 2000, "elapsed_ticks": 2001,
             "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1},
             "invalid_check": {"verified_furnaces": 96, "verified_fuel_slot_count": 1}}
            for i in range(3)
        ],
        "furnace_before": {"stage": "before-measurement", "verified_furnaces": 96, "verified_fuel_slot_count": 1},
        "furnace_after": {"stage": "after-measurement", "verified_furnaces": 96, "verified_fuel_slot_count": 1},
        "measurement": measurement,
        "world_before": {"world": {"stable": True}, "player": {"health": 20.0, "respawns": 0}},
        "world_after": {"world": {"stable": True}, "player": {"health": 20.0, "respawns": 0}},
        "suspicious_lines": [],
    }


class Tests(unittest.TestCase):
    def test_run_valid(self):
        self.assertIsNotNone(spec.check_run(sample_run(), 0, 0))

    def test_game_time_command_reply(self):
        self.assertEqual(spec.parse_game_time("The game time is 112 tick(s)"), 112)
        self.assertEqual(spec.parse_game_time("The game time is 4051 tick(s)"), 4051)
        with self.assertRaises(ValueError):
            spec.parse_game_time("The game time is unknown")

    def test_reject_wrong_treatment(self):
        run = sample_run()
        run["configuration"]["furnace_misses"] = True
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_probe(self):
        run = sample_run()
        run["configuration"]["probe"] = True
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_unloaded_mod_fault_flag_in_timed_jvm(self):
        run = sample_run()
        run["jvm_args"].append("-Dterrarasa.faultInjection=true")
        run["server_process_audit"]["actual_jvm_args"].append("-Dterrarasa.faultInjection=true")
        run["server_process_audit"]["jvm_args_after_filter"].append("-Dterrarasa.faultInjection=true")
        run["server_process_audit"]["process_cmdline"].append("-Dterrarasa.faultInjection=true")
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_fault_flag_in_java_option_environment(self):
        run = sample_run()
        run["server_process_audit"]["java_option_environment"]["JAVA_TOOL_OPTIONS"] = (
            "-Dterrarasa.faultInjection=true"
        )
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_unstable_stability_probes(self):
        run = sample_run()
        last = run["stability"]["probes"][-1]["measurement"]
        last["cpu_ns"] = 4000000000
        last["cpu_ns_per_game_tick"] = last["cpu_ns"] / last["elapsed_ticks"]
        last["window"]["cpu_ns"] = last["cpu_ns"]
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_nonstationary_primary_windows(self):
        run = sample_run()
        run["measurement"]["stationarity"]["relative_range_percent"] = 99.0
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_elapsed_tick_drift(self):
        run = sample_run()
        run["measurement"]["elapsed_ticks"] = 40505
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_missing_cpu_frequency(self):
        run = sample_run()
        run["measurement"]["cpu_frequency"]["samples"] = []
        run["measurement"]["cpu_frequency"]["before"]["frequency_khz"] = None
        run["measurement"]["cpu_frequency"]["after"]["frequency_khz"] = None
        run["measurement"]["cpu_frequency"]["summary"] = {
            "sample_count": 2, "frequency_observation_count": 0,
            "min_khz": None, "max_khz": None,
        }
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_reject_failed_quality(self):
        run = sample_run()
        run["measurement"]["window"]["quality_pass"] = False
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_pair_requires_same_runner(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / "furnace-aa-v3-pair-0"
            folder.mkdir()
            runs = [sample_run(0, 0), sample_run(0, 1, hostname="runner-b")]
            manifest = {
                "protocol": spec.PROTOCOL, "diagnostic_only": True, "pair": 0, "runs": 2,
                "population": 96, "preheat_ticks": 20, "warmup_ticks": 4050, "measured_ticks": 40500,
                "measurement_segments": 4, "measure_segment_ticks": 10125, "recharge_ticks": 2000,
                "stability_probe_max": 8, "stability_consecutive": 3,
                "stability_range_limit_percent": 3.0, "measurement_stationarity_limit_percent": 5.0,
                "configuration": dict(spec.CONFIGURATION),
                "lab_config_audit": runs[0]["lab_config_audit"],
                "inputs": {"fast-recipes.jar": "a" * 64, "lithium.jar": "b" * 64},
                "runner": runs[0]["runner"], "cpu": 2, "physical": [2, 3], "workers": [0, 1],
                "max_wait_fraction": 0.25,
            }
            (folder / "manifest.json").write_text(json.dumps(manifest))
            for i, run in enumerate(runs):
                (folder / f"run-{i}.json").write_text(json.dumps(run))
                (folder / f"runtime-audit-{i}.json").write_text(json.dumps(run["server_process_audit"]))
                (folder / f"console-{i}.log").write_text("Loading Minecraft 26.3 with Fabric Loader 0.20.1\nSprint completed\n")
            (folder / "completed.json").write_text(json.dumps({
                "protocol": spec.PROTOCOL, "pair": 0,
                "sessions": [r["session"] for r in runs], "runs": 2,
            }))
            with self.assertRaises(ValueError):
                spec.check_pair(folder, 0)

    def test_summary_reports_resolution_without_authorizing_treatment(self):
        runs = [sample_run(0, 0), sample_run(0, 1)]
        pair = {
            "runner": runs[0]["runner"],
            "second_vs_first_percent": 100 * (
                runs[1]["measurement"]["cpu_ns_per_game_tick"] /
                runs[0]["measurement"]["cpu_ns_per_game_tick"] - 1
            ),
            "runs": runs,
        }
        summary = spec.summarize([pair])
        self.assertIn("resolution_screen", summary)
        self.assertIn("does not authorize treatment", summary["interpretation"])


if __name__ == "__main__":
    unittest.main()

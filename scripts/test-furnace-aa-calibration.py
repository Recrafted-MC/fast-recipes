import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

path = Path(__file__).with_name("furnace-aa-calibration-spec.py")
loader = importlib.util.spec_from_file_location("spec", path)
spec = importlib.util.module_from_spec(loader)
loader.loader.exec_module(spec)


def sample_run(pair=0, replicate=0, hostname="runner-a", cpu_ns=4050000000):
    physical = [2, 3]
    workers = [0, 1]
    window = {
        "clock": "linux_schedstat_ns",
        "cpu_ns": cpu_ns,
        "wall_ns": 8000000000,
        "quality_pass": True,
        "max_wait_fraction": 0.25,
        "cgroup_throttled": 0,
        "runqueue_wait_fraction": 0.01,
    }
    m = {
        "requested_ticks": 40500, "elapsed_ticks": 40501, "furnaces": 96,
        "furnace_ticks": 96 * 40501, "cpu_ns": cpu_ns, "wall_ns": 8000000000,
        "cpu_ns_per_game_tick": cpu_ns / 40501,
        "cpu_ns_per_furnace_tick": cpu_ns / (96 * 40501), "window": window,
        "cpu_frequency": {
            "cpu": 2,
            "before": {"cpu": 2, "monotonic_ns": 1, "frequency_khz": 2500000, "frequency_source": "proc_cpuinfo_mhz"},
            "samples": [{"cpu": 2, "monotonic_ns": 2, "frequency_khz": 2500000, "frequency_source": "proc_cpuinfo_mhz"}],
            "after": {"cpu": 2, "monotonic_ns": 3, "frequency_khz": 2500000, "frequency_source": "proc_cpuinfo_mhz"},
            "summary": {"sample_count": 3, "frequency_observation_count": 3,
                        "sources": ["proc_cpuinfo_mhz"], "min_khz": 2500000,
                        "median_khz": 2500000, "max_khz": 2500000},
        },
        "tasks_before": {"violations": []}, "tasks_after": {"violations": []},
    }
    return {
        "protocol": spec.PROTOCOL, "pair": pair, "replicate": replicate,
        "session": f"session-{pair}-{replicate}", "pid": 1000 + pair * 2 + replicate,
        "tid": 1001 + pair * 2 + replicate, "configuration": dict(spec.CONFIGURATION),
        "inputs": {"fast-recipes.jar": "a" * 64, "lithium.jar": "b" * 64},
        "fixture_sha256": "c" * 64, "console_sha256": "d" * 64,
        "runner": {"hostname": hostname, "machine": {"hostname": hostname, "boot_id": "boot-123", "machine_id_sha256": "e" * 64}, "runner_name": "GitHub Actions", "runner_os": "Linux"},
        "cpu": 2, "physical": physical, "workers": workers,
        "quiet": {"quiet": True, "consecutive_quiet_samples": 10,
                  "max_busy_percent": 10, "max_cpu_pressure_some_avg10": 5,
                  "cpu": 2, "siblings": physical},
        "affinity": {"server_thread": [2], "jvm_leader": workers},
        "jvm_args": ["-Xms2G", "-Xmx2G", "-Dfastrecipes.furnaceHits=false",
                     "-Dfastrecipes.furnaceMisses=false", "-Dfastrecipes.lookup=off",
                     "-Dfastrecipes.batchCrafting=false"],
        "max_wait_fraction": 0.25,
        "lab_config_audit": {
            "source_path": "/workspace/mc-tooling/mc-lab/mc_lab/profile.py",
            "source_sha256": "f" * 64,
            "source_matches": [{"source": "server_options", "line": 42, "text": "jvm_args.append('-Dterrarasa.faultInjection=true')"}],
            "from_env_source": "def from_env(cls): ...",
            "server_options_source": "def server_options(self): ...",
            "server_options_jvm_args_before_filter": ["-Xms2G", "-Xmx2G", "-Dterrarasa.faultInjection=true"],
            "removed_unloaded_mod_flags": ["-Dterrarasa.faultInjection=true"],
            "server_options_jvm_args_after_filter": ["-Xms2G", "-Xmx2G"],
        },
        "preheat": {"requested_ticks": 20, "elapsed_ticks": 21,
                    "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 5}},
        "invalid_before_warmup": {"verified_furnaces": 96, "verified_fuel_slot_count": 5},
        "warmup": {"requested_ticks": 4050, "elapsed_ticks": 4051,
                   "check": {"verified_furnaces": 96, "verified_fuel_slot_count": 5}},
        "furnace_before": {"stage": "before-measurement", "verified_furnaces": 96, "verified_fuel_slot_count": 5},
        "furnace_after": {"stage": "after-measurement", "verified_furnaces": 96, "verified_fuel_slot_count": 3},
        "measurement": m,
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
        with self.assertRaises(ValueError):
            spec.check_run(run, 0, 0)

    def test_lab_config_audit_records_removed_flag_source(self):
        run = sample_run()
        self.assertEqual(run["lab_config_audit"]["removed_unloaded_mod_flags"],
                         ["-Dterrarasa.faultInjection=true"])
        self.assertTrue(any("terrarasa" in item["text"].lower()
                            for item in run["lab_config_audit"]["source_matches"]))

    def test_reject_elapsed_tick_drift(self):
        run = sample_run()
        run["measurement"]["elapsed_ticks"] = 40502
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
            folder = root / "furnace-aa-v2-pair-0"
            folder.mkdir()
            runs = [sample_run(0, 0), sample_run(0, 1, hostname="runner-b")]
            manifest = {
                "protocol": spec.PROTOCOL, "diagnostic_only": True, "pair": 0, "runs": 2,
                "population": 96, "preheat_ticks": 20, "warmup_ticks": 4050, "measured_ticks": 40500,
                "configuration": dict(spec.CONFIGURATION),
                "lab_config_audit": runs[0]["lab_config_audit"],
                "inputs": {"fast-recipes.jar": "a" * 64, "lithium.jar": "b" * 64},
                "runner": runs[0]["runner"], "cpu": 2, "physical": [2, 3], "workers": [0, 1],
                "max_wait_fraction": 0.25,
            }
            (folder / "manifest.json").write_text(json.dumps(manifest))
            for i, run in enumerate(runs):
                (folder / f"run-{i}.json").write_text(json.dumps(run))
                (folder / f"console-{i}.log").write_text("Loading Minecraft 26.3 with Fabric Loader 0.20.1\nSprint completed\n")
            (folder / "completed.json").write_text(json.dumps({
                "protocol": spec.PROTOCOL, "pair": 0,
                "sessions": [r["session"] for r in runs], "runs": 2,
            }))
            with self.assertRaises(ValueError):
                spec.check_pair(folder, 0)

    def test_summary_reports_resolution_without_authorizing_treatment(self):
        runs = [sample_run(0, 0), sample_run(0, 1, cpu_ns=4100000000)]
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

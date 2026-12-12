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
        "requested_ticks": 4050, "elapsed_ticks": 4051, "furnaces": 96,
        "furnace_ticks": 96 * 4051, "cpu_ns": cpu_ns, "wall_ns": 8000000000,
        "cpu_ns_per_game_tick": cpu_ns / 4051,
        "cpu_ns_per_furnace_tick": cpu_ns / (96 * 4051), "window": window,
        "tasks_before": {"violations": []}, "tasks_after": {"violations": []},
    }
    return {
        "protocol": spec.PROTOCOL, "pair": pair, "replicate": replicate,
        "session": f"session-{pair}-{replicate}", "pid": 1000 + pair * 2 + replicate,
        "tid": 1001 + pair * 2 + replicate, "configuration": dict(spec.CONFIGURATION),
        "inputs": {"fast-recipes.jar": "a" * 64, "lithium.jar": "b" * 64},
        "fixture_sha256": "c" * 64, "console_sha256": "d" * 64,
        "runner": {"hostname": hostname, "runner_name": "GitHub Actions", "runner_os": "Linux"},
        "cpu": 2, "physical": physical, "workers": workers,
        "quiet": {"quiet": True, "consecutive_quiet_samples": 10,
                  "max_busy_percent": 10, "max_cpu_pressure_some_avg10": 5,
                  "cpu": 2, "siblings": physical},
        "affinity": {"server_thread": [2], "jvm_leader": workers},
        "jvm_args": ["-Xms2G", "-Xmx2G", "-Dfastrecipes.furnaceHits=false",
                     "-Dfastrecipes.furnaceMisses=false", "-Dfastrecipes.lookup=off",
                     "-Dfastrecipes.batchCrafting=false"],
        "max_wait_fraction": 0.25,
        "preheat": {"requested_ticks": 20, "elapsed_ticks": 21,
                    "check": {"verified_furnaces": 96}},
        "invalid_before_warmup": {"verified_furnaces": 96},
        "warmup": {"requested_ticks": 405, "elapsed_ticks": 406,
                   "check": {"verified_furnaces": 96}},
        "furnace_before": {"stage": "before-measurement", "verified_furnaces": 96},
        "furnace_after": {"stage": "after-measurement", "verified_furnaces": 96},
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

    def test_reject_elapsed_tick_drift(self):
        run = sample_run()
        run["measurement"]["elapsed_ticks"] = 4052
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
            folder = root / "furnace-aa-pair-0"
            folder.mkdir()
            runs = [sample_run(0, 0), sample_run(0, 1, hostname="runner-b")]
            manifest = {
                "protocol": spec.PROTOCOL, "diagnostic_only": True, "pair": 0, "runs": 2,
                "population": 96, "preheat_ticks": 20, "warmup_ticks": 405, "measured_ticks": 4050,
                "configuration": dict(spec.CONFIGURATION),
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

#!/usr/bin/env python3
"""Check offline CPU decomposition without changing the A/A gate."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location(
    "calibration", Path(__file__).with_name("summarize-batching-calibration.py"))
calibration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(calibration)


def row(batch, a, b, good=True, first=False, menu_a=10, menu_b=10):
    def sample(cpu, menu):
        return {"cpu_ns": cpu, "menu_cpu_ns": menu, "wall_ns": 200,
                "menu_allocated_bytes": 100}
    return {"batch": batch, "quality_pass": good, "candidate_first": first,
            "baseline": sample(a, menu_a), "candidate": sample(b, menu_b)}


class Tests(unittest.TestCase):
    def test_phases_and_normalization(self):
        rows = [row(-2, 400, 400), row(-1, 200, 200),
                row(0, 100, 110), row(1, 100, 100, first=True),
                row(2, 1, 999, good=False)]
        result = calibration.describe_cpu(rows, 4)
        self.assertEqual(result["phases"]["early_warmup"]["cpu_ns_per_transaction"], 100)
        self.assertEqual(result["phases"]["late_warmup"]["cpu_ns_per_transaction"], 50)
        self.assertEqual(result["phases"]["measured"]["accepted"], 2)
        self.assertEqual(result["phases"]["measured"]["cpu_ns_per_transaction"], 25)
        self.assertAlmostEqual(result["metrics"]["broad_cpu"]["median_percent"], 5)
        self.assertEqual(result["metrics"]["menu_cpu"]["median_percent"], 0)
        self.assertAlmostEqual(result["metrics"]["approximate_non_menu_cpu"]["median_percent"], 100 / 18)
        self.assertEqual(result["median_menu_cpu_share_percent"], 10)

    def test_nonpositive_residual_explicit(self):
        result = calibration.describe_cpu([row(0, 10, 20, menu_a=12)], 1)
        self.assertFalse(result["metrics"]["approximate_non_menu_cpu"]["defined"])
        self.assertIsNone(result["metrics"]["approximate_non_menu_cpu"]["median_percent"])
        self.assertTrue(result["metrics"]["broad_cpu"]["defined"])
        self.assertIsNone(result["phases"]["early_warmup"]["cpu_ns_per_transaction"])

    def test_pilot_protocols(self):
        for workload, sizes in (("ordinary", (8, 16)), ("mixed", (4,)),
                                ("remainders", (1, 4)), ("table9", (8, 16))):
            self.assertEqual(calibration.protocol_settings(workload, 1), ((1, 4), 16))
            self.assertEqual(calibration.protocol_settings(workload, 2), (sizes, 64))
        with self.assertRaises(ValueError):
            calibration.protocol_settings("ordinary", 3)

    def test_targeted_plan_is_balanced(self):
        plans = [calibration.targeted_plan(i) for i in range(4)]
        for warmup in (64, 128):
            self.assertEqual(sum(p[0][0] == warmup for p in plans), 2)
            self.assertEqual(sum(first for p in plans for n, first in p if n == warmup), 2)
        self.assertEqual(len(set(plans)), 4)

    def test_targeted_summary_and_missing_block(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for block in range(4):
                for warmup, first in calibration.targeted_plan(block):
                    folder = root / f"batching-calibration-iii-block-{block}-test" / f"session-{block}-{warmup}"
                    folder.mkdir(parents=True)
                    meta = {"paired_workload": "table9", "packet_only_batching": False,
                            "paired_batching": "off", "trace_workload": False,
                            "paired_inventory_tracking": True, "dataset": "vanilla",
                            "paired_window_transactions": 8, "warmup": warmup // 8, "trials": 8}
                    (folder / "run.json").write_text(json.dumps(meta))
                    state = {"production_lookup_absent": True}
                    (folder / "arm-audit.json").write_text(json.dumps(
                        {"after_warmup": state, "after_measurement": state}))
                    rows = []
                    for batch in range(-(warmup // 8), 8):
                        r = row(batch, 100, 101, first=(batch % 2 == 0) == first)
                        for arm in ("baseline", "candidate"):
                            r[arm].update(transactions=8, crafts=512, menu_clicks=80,
                                          batching=False, mode="adaptive-hashed", capacity=16,
                                          lookup_calls=5200, result_updates=4680)
                        rows.append(r)
                    (folder / "windows.jsonl").write_text("\n".join(map(json.dumps, rows)))
            result = calibration.summarize_targeted(root)
            for setting in result["settings"].values():
                self.assertEqual(setting["accepted"], 32)
                self.assertTrue(setting["screen_within_3_percent"])
            self.assertEqual(len(result["matched_host_contrasts"]), 4)
            (root / "batching-calibration-iii-block-0-test").rename(root / "missing")
            with self.assertRaisesRegex(ValueError, "Missing or duplicate artifact"):
                calibration.summarize_targeted(root)

    def test_equal_exposure_quarters_and_drift(self):
        rows = [row(-4, 640, 640), row(-3, 480, 480),
                row(-2, 320, 640), row(-1, 160, 320)]
        rows += [row(i, 160 if i < 4 else 80, 320) for i in range(8)]
        result = calibration.describe_warmup_stability(rows, 16)
        self.assertEqual([q["scheduled_transactions_per_arm"] for q in result["quarters"]],
                         [16, 16, 16, 16])
        self.assertEqual(result["quarters"][3]["cpu_ns_per_transaction"],
                         {"baseline": 10, "candidate": 20})
        self.assertEqual(result["changes_percent"]["warmup_q3_to_q4"]["cpu_ns_per_transaction"],
                         {"baseline": -50, "candidate": -50})
        self.assertEqual(result["changes_percent"]["early_to_late_measurement"]["cpu_ns_per_transaction"],
                         {"baseline": -50, "candidate": 0})

    def test_rejected_quarter_is_not_replaced(self):
        rows = [row(-4, 640, 640), row(-3, 480, 480),
                row(-2, 320, 320, good=False), row(-1, 160, 160)]
        result = calibration.describe_warmup_stability(rows, 16)
        self.assertEqual(result["quarters"][2]["scheduled_transactions_per_arm"], 16)
        self.assertEqual(result["quarters"][2]["accepted_transactions_per_arm"], 0)
        self.assertIsNone(result["changes_percent"]["warmup_q3_to_q4"]["cpu_ns_per_transaction"]["baseline"])
        self.assertIsNone(result["changes_percent"]["warmup_q4_to_early_measurement"]["cpu_ns_per_transaction"]["candidate"])

    def test_no_accepted_pairs(self):
        result = calibration.describe_cpu([row(0, 100, 100, good=False)], 1)
        self.assertIsNone(result["median_menu_cpu_share_percent"])
        self.assertFalse(result["metrics"]["broad_cpu"]["defined"])


if __name__ == "__main__":
    unittest.main()

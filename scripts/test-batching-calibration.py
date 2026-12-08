#!/usr/bin/env python3
"""Check offline CPU decomposition without changing the A/A gate."""
import importlib.util
from pathlib import Path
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

    def test_no_accepted_pairs(self):
        result = calibration.describe_cpu([row(0, 100, 100, good=False)], 1)
        self.assertIsNone(result["median_menu_cpu_share_percent"])
        self.assertFalse(result["metrics"]["broad_cpu"]["defined"])


if __name__ == "__main__":
    unittest.main()

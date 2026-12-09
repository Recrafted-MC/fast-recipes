#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("overhead", Path(__file__).with_name("analyze-batching-overhead.py"))
o = importlib.util.module_from_spec(spec)
spec.loader.exec_module(o)


def row(candidate_first=False):
    a = {"cpu_ns": 100000, "menu_cpu_ns": 20000, "transactions": 2, "menu_clicks": 4,
         "wall_ns": 200000, "full_content_updates": 2, "result_updates": 16, "lookup_calls": 32,
         "menu_allocated_bytes": 100}
    b = {**a, "cpu_ns": 99000, "menu_cpu_ns": 22000, "result_updates": 4, "wall_ns": 198000}
    return {"baseline": a, "candidate": b, "candidate_first": candidate_first,
            "quality_pass": True, "batch": 0}


class Tests(unittest.TestCase):
    def test_decomposition(self):
        m = o.pair_metrics(row())
        self.assertEqual(m["broad_percent"], -1)
        self.assertEqual(m["menu_contribution_pp"], 2)
        self.assertEqual(m["residual_contribution_pp"], -3)
        self.assertAlmostEqual(m["menu_contribution_pp"] + m["residual_contribution_pp"],
                               m["broad_percent"])
        self.assertEqual(m["menu_delta_us_per_click"], .5)
        self.assertEqual(m["direct_result_packet_delta_per_transaction"], -6)

    def test_invalid_clock_or_work(self):
        for key, value in (("menu_cpu_ns", 200000), ("menu_clicks", 8)):
            r = row()
            r["candidate"][key] = value
            with self.assertRaises(ValueError):
                o.pair_metrics(r)

    def test_order_contrast_and_intervals(self):
        a, b = row(), row(True)
        b["candidate"]["cpu_ns"] += 4000
        m = o.by_order([a, b])
        self.assertEqual(m["broad_percent"]["order_contrast"], 4)
        s = o.summarize_diagnostics([{"selected_metrics": m}] * 12)
        self.assertEqual(s["broad_percent"]["overall"]["median"], 1)
        self.assertEqual(s["broad_percent"]["order_contrast"]["median"], 4)
        self.assertAlmostEqual(s["broad_percent"]["overall"]["confidence_achieved"], .96142578125)

    def test_fixed_matrix(self):
        self.assertEqual(len(o.CASES), 7)
        self.assertEqual(len(set(o.CASES)), 7)
        self.assertNotIn(("vanilla-ordinary-packet-only", "ab"), o.CASES)


if __name__ == "__main__":
    unittest.main()

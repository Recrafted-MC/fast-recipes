#!/usr/bin/env python3
"""Synthetic gate regression checks, independent of Minecraft or mc-lab."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("gate", Path(__file__).with_name("check-crossover-release.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def phase(self, phase, dataset="vanilla", lo=-1, hi=1, order=0, change=None):
        p = self.root / phase
        p.mkdir(exist_ok=True)
        runs = [{"id": str(i), "candidate_first": i % 2 == 0} for i in range(12)]
        plan = dict(protocol="crossover-v2-isolation-order", dataset=dataset,
                    candidate_mode="off" if phase == "aa" else "adaptive-hashed", capacity=1 if phase == "aa" else 16,
                    warmup_pairs=30, scheduled_pairs=32, selected_pairs=16, crafts_per_arm=72, runs=runs)
        if change:
            plan.update(change)
        interval = dict(ci_low_percent=lo, ci_high_percent=hi, confidence_achieved=.961)
        metric = dict(interval=interval, precision={"margin_decisions": {"3": "within_margin"}},
                      order_intervals={}, order_difference_interval={})
        summary = dict(complete=True, independent_jvms=12, arm_isolation_verified=True, metrics={"cpu_ns": metric},
                       runs=[dict(id=r["id"], accepted_batches=list(range(16)), datapack_sha256="fixture",
                                  arm_audit={"after_warmup": {}, "after_measurement": {}},
                                  metrics={"cpu_ns": {"changes_percent": [order]*16,
                                      "order_medians_percent": {"baseline_first": order, "candidate_first": order}}}) for r in runs])
        (p / "plan.json").write_text(json.dumps(plan))
        (p / "summary.json").write_text(json.dumps(summary))

    def test_pass(self):
        self.phase("aa")
        self.phase("ab", lo=-8, hi=-4, order=-6)
        self.assertEqual(gate.evaluate(self.root)["decision"], "passes")

    def test_aa_broad_fail(self):
        self.phase("aa", lo=-4)
        self.assertEqual(gate.evaluate(self.root, True)["decision"], "calibration_failed")

    def test_order_fail(self):
        self.phase("aa", order=4)
        self.assertEqual(gate.evaluate(self.root, True)["decision"], "calibration_failed")

    def test_heavy_bound_fail(self):
        self.phase("aa", dataset="same-slots")
        self.phase("ab", dataset="same-slots", lo=-8, hi=-4, order=-6)
        self.assertEqual(gate.evaluate(self.root)["decision"], "not_qualified")

    def test_treatment_order_fail(self):
        self.phase("aa")
        self.phase("ab", lo=-8, hi=-4, order=4)
        self.assertEqual(gate.evaluate(self.root)["decision"], "not_qualified")

    def test_manifest_fail(self):
        self.phase("aa")
        self.phase("ab", change={"unexpected": True})
        with self.assertRaises(ValueError):
            gate.evaluate(self.root)


if __name__ == "__main__":
    unittest.main()

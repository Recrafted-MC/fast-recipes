#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
from copy import deepcopy

spec = importlib.util.spec_from_file_location("confirm", Path(__file__).with_name("batching-confirmatory.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def sample_row(batch=0, phase="aa", workload="mixed", registry="stock"):
    spec = c.settings(f"vanilla-{workload}-{registry}")
    def arm(i):
        enabled = phase == "ab" and i == 1
        reduce = enabled and workload != "ordinary"
        return {"arm": i, "mode": "adaptive-hashed", "capacity": 16, "batching": enabled,
                "recomputations": reduce and registry == "stock", "transactions": spec["transactions"],
                "crafts": spec["crafts"], "menu_clicks": spec["clicks"], "max_wait_fraction": .25,
                "clock": "linux_schedstat_ns", "cgroup_throttled": 0, "cpu_ns": 100, "wall_ns": 200,
                "menu_cpu_ns": 10, "lookup_calls": 40 if reduce and registry == "stock" else 100,
                "result_updates": 40 if reduce else 100, "menu_allocated_bytes": 100, "full_content_updates": 0,
                "smt_sibling_cpu_busy_percent": 0, "quality_pass": True, "runqueue_wait_fraction": .01,
                "throttling_observed": True, "pid": 100, "tid": 101,
                "survival_before": dict(c.SURVIVAL), "survival_after": dict(c.SURVIVAL)}
    return {"batch": batch, "candidate_first": (batch % 2 == 0) == c.INITIAL[0],
            "baseline": arm(0), "candidate": arm(1), "quality_pass": True}


class Tests(unittest.TestCase):
    def test_matrix_and_balance(self):
        self.assertEqual(len(c.CELLS), 12)
        self.assertEqual(len(c.matrix()["include"]), 144)
        self.assertEqual(sum(c.INITIAL), 6)
        self.assertEqual(c.settings("same-slots-ordinary-stock")["crafts"], 256)
        self.assertEqual(c.settings("vanilla-remainders-stock")["warmup_pairs"], 64)
        self.assertEqual(len(c.matrix([], {})["include"]), 0)
        self.assertEqual(len(c.validation_matrix()["include"]), 7)

    def test_exact_interval(self):
        result = c.interval(list(range(1, 13)))
        self.assertEqual((result["ci_low_percent"], result["ci_high_percent"]), (3, 10))
        self.assertAlmostEqual(result["confidence_achieved"], 1 - 158 / 4096)
        self.assertEqual(result["median_percent"], 6.5)
        with self.assertRaises(ValueError):
            c.interval([0] * 11)

    def test_balanced_selection(self):
        rows = [sample_row(i) for i in range(32)]
        rows[0]["quality_pass"] = False
        selected = c.selected_rows(rows)
        self.assertEqual(len(selected), 16)
        self.assertNotIn(0, [r["batch"] for r in selected])
        self.assertEqual(sum(r["candidate_first"] for r in selected), 8)
        self.assertEqual(max(r["batch"] for r in selected), 16)
        with self.assertRaises(ValueError):
            c.selected_rows(rows[:16])

    def test_functional_counts(self):
        for workload in c.SPECS:
            for registry in ("stock", "packet-only"):
                for phase in ("aa", "ab"):
                    r = sample_row(phase=phase, workload=workload, registry=registry)
                    c.check_row(r, c.settings(f"vanilla-{workload}-{registry}"), phase, 0)
        r = sample_row(phase="ab")
        r["candidate"]["result_updates"] = 51
        with self.assertRaisesRegex(ValueError, "below 50"):
            c.check_row(r, c.settings("vanilla-mixed-stock"), "ab", 0)
        r = sample_row()
        r["candidate"]["lookup_calls"] += 1
        with self.assertRaisesRegex(ValueError, "Identical operation"):
            c.check_row(r, c.settings("vanilla-mixed-stock"), "aa", 0)
        r = sample_row()
        r["candidate"]["smt_sibling_cpu_busy_percent"] = 20
        with self.assertRaisesRegex(ValueError, "quality threshold"):
            c.check_row(r, c.settings("vanilla-mixed-stock"), "aa", 0)

    def test_cached_registry_capability_is_not_active_batching(self):
        for workload in ("mixed", "remainders", "table9"):
            r = sample_row(batch=1, phase="ab", workload=workload)
            r["baseline"]["recomputations"] = True
            c.check_row(r, c.settings(f"vanilla-{workload}-stock"), "ab", 0)
            r["baseline"]["batching"] = True
            with self.assertRaisesRegex(ValueError, "Invalid arm measurement"):
                c.check_row(r, c.settings(f"vanilla-{workload}-stock"), "ab", 0)
        for phase, registry in (("aa", "stock"), ("ab", "packet-only")):
            r = sample_row(phase=phase, registry=registry)
            r["baseline"]["recomputations"] = True
            with self.assertRaisesRegex(ValueError, "Unexpected cached registry"):
                c.check_row(r, c.settings(f"vanilla-mixed-{registry}"), phase, 0)

    def test_survival_gate(self):
        for key in ("survival_before", "survival_after"):
            r = sample_row()
            del r["candidate"][key]
            with self.assertRaisesRegex(ValueError, "survival evidence"):
                c.check_row(r, c.settings("vanilla-mixed-stock"), "aa", 0)
            r = sample_row()
            r["candidate"][key]["health"] = 0
            with self.assertRaisesRegex(ValueError, "survival evidence"):
                c.check_row(r, c.settings("vanilla-mixed-stock"), "aa", 0)

    def test_phase_decision(self):
        def runs(effect):
            return [{"manifest": {"session": str(i), "input_sha256": "same", "fixture": {}},
                     "accepted_pairs": 32, "metrics": {m: {"median_percent": effect,
                      "order_medians_percent": {k: effect for k in c.ORDERS},
                      "baseline_median": 100, "candidate_median": 100+effect} for m in c.METRICS}}
                    for i in range(12)]
        self.assertTrue(c.summarize_runs(runs(2), "aa")["pass"])
        self.assertFalse(c.summarize_runs(runs(-4), "aa")["pass"])
        self.assertTrue(c.summarize_runs(runs(-4), "ab")["pass"])
        self.assertFalse(c.summarize_runs(runs(4), "ab")["pass"])
        changed = runs(1)
        changed[0]["metrics"]["cpu_ns"]["order_medians_percent"]["baseline_first"] = 99
        self.assertTrue(c.summarize_runs(changed, "aa")["pass"])
        for r in changed:
            r["metrics"]["cpu_ns"]["order_medians_percent"]["baseline_first"] = 4
        self.assertFalse(c.summarize_runs(changed, "aa")["pass"])
        changed[0]["manifest"]["input_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Mixed artifacts"):
            c.summarize_runs(changed, "aa")

    def test_shared_arm_rejected(self):
        arms = [{"arm": i, "mode": "adaptive-hashed", "capacity": 16, "lookup_present": True,
                 "hashed_storage": True, "lookup_identity": i+10} for i in range(2)]
        state = {"production_lookup_absent": True, "arms": arms}
        a = {"after_warmup": state, "after_measurement": deepcopy(state)}
        c.audit_valid(a)
        for state in a.values():
            state["arms"][1]["lookup_identity"] = state["arms"][0]["lookup_identity"]
        with self.assertRaisesRegex(ValueError, "Shared lookup"):
            c.audit_valid(a)


if __name__ == "__main__":
    unittest.main()

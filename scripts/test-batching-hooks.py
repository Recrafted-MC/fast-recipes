#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("hooks", Path(__file__).with_name("summarize-batching-hooks.py"))
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


def sample(active=False, stock=False, mode="counts"):
    n = dict.fromkeys(h.HOOKS, 0)
    n.update(take=64, vanilla_take=64, defer=576, preview=576, direct_send=576)
    if active:
        n.update(supports=64, flush=64, flush_preview=64)
        if stock:
            n.update(preview=64, direct_send=64)
        else:
            n.update(direct_send=0, flush_send=64)
    return {"batching": active, "batch_hooks": {
        "mode": mode, "scopes": 64 if active else 0,
        "deferred": 576 if active and stock else 0, "max_depth": 3,
        "hooks": {k: {"calls": v, "inclusive_cpu_ns": v * 20 if mode == "timed" else 0,
                      "exclusive_cpu_ns": v * 10 if mode == "timed" else 0}
                  for k, v in n.items()}}}


class Tests(unittest.TestCase):
    def test_paths_and_conservation(self):
        for mode in ("counts", "timed"):
            packet = h.c.settings("vanilla-table9-packet-only")
            stock = h.c.settings("vanilla-table9-stock")
            self.assertEqual(h.check_hooks(sample(mode=mode), mode, packet)["hook_sends"], 576)
            self.assertEqual(h.check_hooks(sample(True, mode=mode), mode, packet)["buffered"], 576)
            self.assertEqual(h.check_hooks(sample(True, True, mode), mode, stock)["deferred"], 576)
            r = sample(True, mode=mode)
            r["batch_hooks"]["hooks"]["flush_send"]["calls"] = 577
            with self.assertRaises(ValueError):
                h.check_hooks(r, mode, packet)

    def test_inactive_and_mode_guards(self):
        with self.assertRaisesRegex(ValueError, "Inactive"):
            h.check_hooks(sample(True), "counts", h.c.settings("same-slots-ordinary-packet-only"))
        with self.assertRaisesRegex(ValueError, "diagnostic mode"):
            h.check_hooks(sample(), "timed", h.c.settings("vanilla-table9-packet-only"))
        with self.assertRaisesRegex(ValueError, "Instrumented hook sample"):
            h.c.check_row({"batch": 0, "candidate_first": False, "baseline": sample(), "candidate": sample(True)},
                          h.c.settings("vanilla-table9-packet-only"), "ab", 0)


if __name__ == "__main__":
    unittest.main()

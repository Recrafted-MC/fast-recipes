"""Regression tests for affinity inherited by a thread created after pinning."""
import os
import threading
import unittest
from furnace_aa_affinity import normalize_workers


class Tests(unittest.TestCase):
    def test_only_nonserver_worker_repaired(self):
        masks = {10: [0, 1], 11: [3], 12: [3], 13: [1]}
        def snap(pid):
            return {"pid": pid, "tasks": {str(tid): {"name": str(tid), "affinity": list(mask)}
                                           for tid, mask in masks.items()}}
        calls = []
        def pin(tid, cpus):
            calls.append(tid)
            masks[tid] = sorted(cpus)
        result = normalize_workers(10, 11, {0, 1}, snap, pin)
        self.assertEqual(calls, [12])
        self.assertEqual(result["after"]["tasks"]["11"]["affinity"], [3])
        self.assertEqual(result["after"]["tasks"]["12"]["affinity"], [0, 1])
        self.assertEqual(result["passes"][0]["corrections"][0]["before"], [3])

    @unittest.skipUnless(hasattr(os, "sched_getaffinity"), "Linux affinity required")
    def test_live_thread_inheritance(self):
        allowed = os.sched_getaffinity(0)
        if len(allowed) < 2:
            self.skipTest("Need two CPUs")
        measured = max(allowed)
        workers = allowed - {measured}
        ready = threading.Event()
        stop = threading.Event()
        ids = {}
        errors = []
        def child():
            ids["child"] = threading.get_native_id()
            ready.set()
            stop.wait(10)
        def server():
            try:
                ids["server"] = threading.get_native_id()
                os.sched_setaffinity(0, {measured})
                t = threading.Thread(target=child)
                t.start()
                t.join(12)
            except Exception as error:
                errors.append(error)
                ready.set()
        thread = threading.Thread(target=server)
        thread.start()
        try:
            self.assertTrue(ready.wait(5))
            self.assertFalse(errors)
            self.assertEqual(os.sched_getaffinity(ids["child"]), {measured})
            def snapshot(pid):
                return {"pid": pid, "tasks": {
                    str(tid): {"name": name, "affinity": sorted(os.sched_getaffinity(tid))}
                    for name, tid in ids.items()}}
            result = normalize_workers(os.getpid(), ids["server"], workers, snapshot)
            self.assertEqual(os.sched_getaffinity(ids["server"]), {measured})
            self.assertEqual(os.sched_getaffinity(ids["child"]), workers)
            self.assertEqual(len(result["passes"][0]["corrections"]), 1)
        finally:
            stop.set()
            thread.join(15)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()

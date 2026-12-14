"""Bounded, untimed affinity repair for the R-008 pair-2 recovery only."""
import os


def normalize_workers(pid, server_tid, workers, snapshot, set_affinity=os.sched_setaffinity):
    """Preserve the server pin; repair only live non-server JVM threads.

    Return every observed snapshot and requested correction. The caller must
    independently audit the final snapshot. Never use this during a timed window.
    """
    workers = set(workers)
    if not workers or server_tid == pid:
        raise ValueError("Invalid affinity recovery topology")
    passes = []
    for _ in range(4):
        before = snapshot(pid)
        corrections = []
        for key, task in before["tasks"].items():
            tid = int(key)
            affinity = set(task["affinity"])
            if tid == server_tid or (affinity and affinity <= workers):
                continue
            change = {"tid": tid, "name": task["name"], "before": sorted(affinity),
                      "requested": sorted(workers), "vanished": False}
            try:
                set_affinity(tid, workers)
            except ProcessLookupError:
                change["vanished"] = True
            corrections.append(change)
        passes.append({"before": before, "corrections": corrections})
        if not corrections:
            break
    return {"passes": passes, "after": snapshot(pid)}

#!/usr/bin/env python3
"""Targeted Lithium CPU qualification using the unchanged R-007 v2 statistics.

The imported confirmatory module is a private instance. Historical campaigns,
protocol IDs, screen settings and selection rules are not changed.
"""
import importlib.util
import json
from hashlib import sha256
from pathlib import Path

spec = importlib.util.spec_from_file_location("screen", Path(__file__).with_name("batching-lithium-screen.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
c = s.c
TARGETS = ("vanilla-remainders-stock", "same-slots-mixed-stock")
PROTOCOL = "r007-lithium-confirmatory-v1-isolated-world"
v2_collect = c.collect


def collect(root, cell, phase, block, gate, require_marker=True):
    c.require(cell in TARGETS, "Not a targeted Lithium stock cell")
    # Preserve all original v2 checks, including balanced selection, capability
    # history, host, world and isolation. Bind additional Lithium evidence
    # before accepting or writing the protocol-specific completion marker.
    result = v2_collect(root, cell, phase, block, gate, require_marker=False)
    raw, = root.rglob("windows.jsonl")
    meta = json.loads(raw.with_name("run.json").read_text())
    console = s.session_console(root, raw.parent.name)
    s.check_mods(meta, console.read_text(errors="replace"))
    for line in raw.read_text().splitlines():
        s.validate_row(json.loads(line), cell, phase, block)
    result["manifest"]["console_sha256"] = sha256(console.read_bytes()).hexdigest()
    if require_marker:
        markers = list(root.rglob("confirmatory-complete.json"))
        c.require(len(markers) == 1 and json.loads(markers[0].read_text()) == result["manifest"],
                  "Missing or mismatched Lithium completion marker")
    return result


def configure():
    c.PROTOCOL = PROTOCOL
    c.CELLS = {cell: c.CELLS[cell] for cell in TARGETS}
    c.VALIDATION = ((TARGETS[0], 0), (TARGETS[1], 1))
    c.collect = collect


if __name__ == "__main__":
    configure()
    c.main()

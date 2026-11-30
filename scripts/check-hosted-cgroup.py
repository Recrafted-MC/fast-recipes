#!/usr/bin/env python3
"""Conservative cgroup v2 throttle qualification for a hosted campaign phase."""
import argparse
import json
from pathlib import Path

ROOT = Path("/sys/fs/cgroup")


def snapshot():
    entries = Path("/proc/self/cgroup").read_text().splitlines()
    unified = [line.split(":", 2)[2] for line in entries if line.startswith("0::")]
    if len(unified) != 1:
        raise RuntimeError("Expected one unified cgroup v2 entry")
    relative = Path(unified[0])
    if not relative.is_absolute() or ".." in relative.parts:
        raise RuntimeError(f"Invalid cgroup path: {relative}")
    current = ROOT / relative.relative_to("/")
    if not current.is_dir():
        raise RuntimeError(f"Cannot resolve runner cgroup: {current}")
    counters = {}
    for path in (current, *current.parents):
        if path == ROOT:
            break
        fields = dict(line.split() for line in (path / "cpu.stat").read_text().splitlines())
        counters[str(path)] = int(fields["nr_throttled"])
    if not counters:
        raise RuntimeError("No non-root runner cgroup available to qualify")
    return {"cgroup": unified[0], "nr_throttled": counters}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    current = snapshot()
    args.output.write_text(json.dumps(current, indent=2) + "\n")
    print(json.dumps(current), flush=True)
    if args.compare is not None:
        previous = json.loads(args.compare.read_text())
        if current["cgroup"] != previous["cgroup"] or current["nr_throttled"] != previous["nr_throttled"]:
            raise SystemExit("Runner cgroup hierarchy or throttle counters changed; phase not qualified")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Recover the one infrastructure-rejected R-008 v3 pair, never replace valid data."""
import argparse
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SOURCE = json.loads((HERE.parent / "docs/research/evidence/r008-furnace-aa-v3-recovery-source.json").read_text())
loader = importlib.util.spec_from_file_location("v3", HERE / "furnace-aa-calibration-spec.py")
v3 = importlib.util.module_from_spec(loader)
loader.loader.exec_module(v3)
require = v3.require
read = v3.read


def audit_snapshot(snapshot, tid, cpu, workers, is_jvm):
    tasks = snapshot["tasks"]
    if is_jvm:
        require(str(tid) in tasks, "Missing server thread in raw audit")
    for key, value in tasks.items():
        permitted = {cpu} if is_jvm and int(key) == tid else set(workers)
        affinity = set(value["affinity"])
        require(affinity and affinity <= permitted, "Raw affinity violation")
        if is_jvm and int(key) == tid:
            require(affinity == {cpu}, "Wrong server pin")


def audit_window(run, window):
    for boundary in ("tasks_before", "tasks_after"):
        entry = window[boundary]
        require(entry["violations"] == [], "Recorded affinity violation")
        audit_snapshot(entry["controller"], run["tid"], run["cpu"], run["workers"], False)
        audit_snapshot(entry["jvm"], run["tid"], run["cpu"], run["workers"], True)


def validate_pair(root, pair, recovered=False):
    result = v3.check_pair(root, pair)
    manifest = read(root, "manifest.json")
    require(manifest["inputs"] == SOURCE["inputs"] and manifest["mc_tooling_sha"] == SOURCE["tooling_sha"],
            "Original build/tooling identity differs")
    before = read(root, "cgroup-before.json")
    after = read(root, "cgroup-after.json")
    require(before == after and bool(before["nr_throttled"]), "Cgroup counters changed")
    if recovered:
        require(manifest["affinity_recovery"] == SOURCE["policy"], "Wrong recovery policy")
    for run in result["runs"]:
        require(run["fixture_sha256"] == SOURCE["fixture_sha256"]
                and run["inputs"] == {k: SOURCE["inputs"][k] for k in ("fast-recipes.jar", "lithium.jar")},
                "Original fixture/mod identity differs")
        windows = [p["measurement"] for p in run["stability"]["probes"]] + run["measurement"]["segments"]
        for window in windows:
            audit_window(run, window)
        if recovered:
            records = read(root, f"affinity-recovery-{run['replicate']}.json")
            require(records == run["affinity_recovery"], "Recovery archive mismatch")
            require(len(records) == len(windows) + 1
                    and (records[0]["phase"], records[0]["index"]) == ("initialization", -1),
                    "Wrong recovery boundaries")
            audit_snapshot(records[0]["after"], run["tid"], run["cpu"], run["workers"], True)
            for record, window in zip(records[1:], windows):
                require((record["phase"], record["index"]) == (window["phase"], window["index"])
                        and record["after"] == window["tasks_before"]["jvm"], "Wrong pre-window recovery audit")
            for record in records:
                require(1 <= len(record["passes"]) <= 4, "Unbounded affinity repair")
                for sweep in record["passes"]:
                    for change in sweep["corrections"]:
                        require(change["tid"] != run["tid"]
                                and change["requested"] == run["workers"]
                                and not set(change["before"]) <= set(run["workers"]),
                                "Repair touched an ineligible thread")
    return result


def load_source(root):
    for name, info in SOURCE["archives"].items():
        archive = root / (name + ".zip")
        require(v3.hash_file(archive) == info["sha256"], "Source archive digest mismatch: " + name)
        if name != "furnace-aa-v3-build":
            with ZipFile(archive) as z:
                z.extractall(root / name)
    summary = read(root / "furnace-aa-v3-calibration-summary", "calibration.json")
    require(summary["valid"] is False and set(summary["errors"]) == {"2"}
            and summary["summary"] is None and set(summary["pairs"]) == {"0", "1", "3"},
            "Source run did not have exactly the authorized missing pair")
    failed = root / "furnace-aa-v3-pair-2"
    failure = read(failed, "failure.json")
    require(failure["completed_runs"] == 0 and "Affinity violations" in failure["error"]
            and "IO-Worker-8" in failure["error"]
            and not (failed / "completed.json").exists(), "Wrong original rejection")
    pairs = {}
    for pair in (0, 1, 3):
        item = validate_pair(root / f"furnace-aa-v3-pair-{pair}", pair)
        require(item == summary["pairs"][str(pair)], "Revalidated source differs from archived summary")
        pairs[pair] = item
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replacement", type=Path)
    args = parser.parse_args()
    report = {"protocol": v3.PROTOCOL, "recovery_policy": SOURCE["policy"],
              "source_run_id": SOURCE["run_id"], "valid": False,
              "pairs": {}, "summary": None, "errors": {}}
    try:
        pairs = load_source(args.source)
        report["pairs"] = {str(k): v for k, v in pairs.items()}
        report["source_valid"] = True
        if args.replacement is not None:
            pairs[2] = validate_pair(args.replacement, 2, recovered=True)
            sessions = [r["session"] for pair in pairs.values() for r in pair["runs"]]
            boots = {p["runner"]["machine"]["boot_id"] for p in pairs.values()}
            require(len(set(sessions)) == 8 and len(boots) == 4, "Non-independent session/host identity")
            args_lists = [r["jvm_args"] for pair in pairs.values() for r in pair["runs"]]
            require(all(a == args_lists[0] for a in args_lists), "JVM argument mismatch across pairs")
            report["pairs"] = {str(k): pairs[k] for k in v3.PAIRS}
            report["summary"] = v3.summarize([pairs[k] for k in v3.PAIRS])
            report["valid"] = True
    except (ValueError, TypeError, KeyError, OSError) as error:
        report["errors"]["recovery"] = str(error)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report.get(k) for k in ("valid", "source_valid", "errors", "summary")}), flush=True)
    if report["errors"] or (args.replacement is not None and not report["valid"]):
        raise SystemExit("Incomplete or invalid recovery evidence; treatment remains blocked")


if __name__ == "__main__":
    main()

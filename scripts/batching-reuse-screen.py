#!/usr/bin/env python3
"""Screen detached reusable batch storage; not a release qualification protocol."""
import argparse
import importlib.util
import json
from hashlib import sha256
from pathlib import Path
from statistics import median

spec = importlib.util.spec_from_file_location("confirm", Path(__file__).with_name("batching-confirmatory.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
# 4 independent runner blocks per cell, each with fresh AA and AB JVMs.
CELLS = ("vanilla-table9-packet-only", "vanilla-table9-stock",
         "vanilla-mixed-packet-only", "same-slots-ordinary-packet-only")
COUNTS = {"vanilla-table9-packet-only": (650, 73), "vanilla-table9-stock": (138, 73),
          "vanilla-mixed-packet-only": (343, 79), "same-slots-ordinary-packet-only": (34, 18)}
BLOCKS = 4
TRIALS = 8
PER_ORDER = 3
PROTOCOL = "r007-reuse-screen-v1"


def matrix():
    return {"include": [{"cell": cell, "block": block} for cell in CELLS for block in range(BLOCKS)]}


def select(rows):
    out = []
    for order in (False, True):
        eligible = [r for r in rows if r["batch"] >= 0 and r["quality_pass"] and r["candidate_first"] is order]
        c.require(len(eligible) >= PER_ORDER, "Insufficient balanced quality-passing pairs")
        out.extend(eligible[:PER_ORDER])
    return out


def validate_row(row, cell, phase, block):
    spec = c.settings(cell)
    c.check_row(row, spec, phase, block, reuse=True)
    lookups, packets = COUNTS[cell]
    for arm in ("baseline", "candidate"):
        s = row[arm]
        c.require(s["lookup_calls"] == lookups * spec["transactions"] and
                  s["result_updates"] == packets * spec["transactions"], "Unexpected previously established operation counts")


def collect(root, cell, block, phase):
    folders = list(root.rglob("windows.jsonl"))
    candidates = [(p,json.loads(p.with_name("run.json").read_text())) for p in folders]
    matches = [(p,m) for p,m in candidates if m.get("batch_reuse_experiment") == phase]
    c.require(len(matches) == 1, "Missing/duplicate reuse session")
    p, m = matches[0]
    spec = c.settings(cell)
    expected = {"dataset":spec["dataset"], "paired_workload":spec["workload"],
                "packet_only_batching":spec["registry"]=="packet-only", "paired_batching":"on",
                "paired_transactions":"adaptive-hashed", "lookup":"off", "cache_entries":16,
                "paired_window_transactions":spec["transactions"], "warmup":spec["warmup_pairs"],
                "trials":TRIALS, "isolated_benchmark_world":True, "paired_inventory_tracking":True,
                "trace_workload":False, "profiled":False, "natural_gc":False,
                "batch_crafting":False, "batch_hook_diagnostic":None, "batch_lifecycle_experiment":None, "mixed_shift_count":64,
                "table_menu":spec["workload"]=="table9", "isolated_transactions":False}
    c.require(all(m.get(k)==v for k,v in expected.items()), "Wrong reuse manifest")
    c.require((m["datapack_sha256"] is not None)==(spec["dataset"]=="same-slots") and
              (m["fabric_fixture_recipe_sha256"] is not None)==(spec["registry"]=="packet-only"), "Wrong fixture")
    q, affinity = m["quiet_core_gate"], m["observed_transaction_affinity"]
    c.require(q["quiet"] and q["consecutive_quiet_samples"]>=10 and q["max_busy_percent"]==10
              and q["max_cpu_pressure_some_avg10"]==5 and len(q["siblings"])==2
              and q["cpu"]==m["transaction_quality_cpu"] and affinity["server_thread"]==[q["cpu"]]
              and len(affinity["jvm_leader"])>=2 and not set(affinity["jvm_leader"]) & set(q["siblings"]),
              "Host topology/quiet gate mismatch")
    rows = [json.loads(l) for l in p.read_text().splitlines()]
    c.require([r["batch"] for r in rows]==list(range(-spec["warmup_pairs"],TRIALS)), "Incomplete schedule")
    for row in rows: validate_row(row,cell,phase,block)
    c.require(len({(r[a]["pid"],r[a]["tid"]) for r in rows for a in ("baseline","candidate")})==1,"JVM/thread changed")
    c.audit_valid(json.loads(p.with_name("arm-audit.json").read_text()))
    world={"world":c.WORLD,"player":c.SURVIVAL}
    c.require(json.loads(p.with_name("world-isolation.json").read_text())=={"before":world,"after":world},"World changed")
    for name in ("before","after"):
        files=list(root.rglob(f"cgroup-{phase}-{name}.json"))
        c.require(len(files)==1,"Missing cgroup evidence")
        if name=="before": before=json.loads(files[0].read_text())
        else: after=json.loads(files[0].read_text())
    c.require(before["cgroup"]==after["cgroup"] and before["nr_throttled"]==after["nr_throttled"],"Cgroup changed")
    inputs=list(root.rglob("reuse-inputs.txt"))
    c.require(len(inputs)==1,"Missing shared input fingerprint")
    chosen=select(rows)
    metrics={}
    for metric in c.METRICS:
        effects=[100*(r["candidate"][metric]/r["baseline"][metric]-1) if r["baseline"][metric]>0 else None for r in chosen]
        if None in effects: continue
        metrics[metric]={"median":median(effects),"baseline_first":median(effects[:PER_ORDER]),
                         "candidate_first":median(effects[PER_ORDER:])}
    allocation_delta = median([(r["candidate"]["menu_allocated_bytes"]-r["baseline"]["menu_allocated_bytes"])/spec["transactions"] for r in chosen])
    return {"allocation_delta_bytes_per_transaction":allocation_delta,"session":p.parent.name,"input_sha256":sha256(inputs[0].read_bytes()).hexdigest(),
            "raw_sha256":sha256(p.read_bytes()).hexdigest(),
            "fixture":{k:m[k] for k in ("datapack_sha256","fabric_fixture_recipe_sha256","jar_sha256","extra_mods","jvm_args","mc_lab","seed")},
            "selected_batches":[r["batch"] for r in chosen],
            "accepted":sum(r["quality_pass"] for r in rows if r["batch"]>=0),"metrics":metrics}


def block_result(root, cell, block):
    runs={phase:collect(root,cell,block,phase) for phase in ("aa","ab")}
    a,b=runs.values()
    c.require(a["session"]!=b["session"] and a["input_sha256"]==b["input_sha256"] and a["fixture"]==b["fixture"],
              "Control and candidate inputs differ")
    return {"protocol":PROTOCOL,"cell":cell,"block":block,"runs":runs}


def aggregate(root):
    results={}
    all_runs=[]
    for cell in CELLS:
        blocks=[]
        for block in range(BLOCKS):
            folder=root/f"batching-reuse-{cell}-{block}"
            record=block_result(folder,cell,block)
            markers=list(folder.rglob("reuse-complete.json"))
            c.require(len(markers)==1 and json.loads(markers[0].read_text())==record,"Missing block completion evidence")
            blocks.append(record)
        all_runs.extend(r for b in blocks for r in b["runs"].values())
        summary={}
        for phase in ("aa","ab"):
            metrics={}
            for key in ("cpu_ns","menu_cpu_ns","menu_allocated_bytes","wall_ns"):
                items=[b["runs"][phase]["metrics"][key] for b in blocks]
                metrics[key]={"median":median([v["median"] for v in items]),
                              "jvm_medians":[v["median"] for v in items],
                              "baseline_first":median([v["baseline_first"] for v in items]),
                              "candidate_first":median([v["candidate_first"] for v in items])}
            summary[phase]={"accepted":sum(b["runs"][phase]["accepted"] for b in blocks),"metrics":metrics,
                            "allocation_delta_bytes_per_transaction":median([b["runs"][phase]["allocation_delta_bytes_per_transaction"] for b in blocks])}
        summary["matched_ab_minus_aa"] = {key: {"block_differences_pp":[b["runs"]["ab"]["metrics"][key]["median"]-b["runs"]["aa"]["metrics"][key]["median"] for b in blocks],
              "median_pp":median([b["runs"]["ab"]["metrics"][key]["median"]-b["runs"]["aa"]["metrics"][key]["median"] for b in blocks])}
              for key in ("cpu_ns","menu_cpu_ns","menu_allocated_bytes","wall_ns")}
        results[cell]={"summary":summary,"blocks":blocks}
        print(json.dumps({"cell":cell,**summary}),flush=True)
    c.require(len({r["session"] for r in all_runs})==len(all_runs),"Duplicate sessions")
    c.require(len({r["input_sha256"] for r in all_runs})==1,"Mixed shared input fingerprints")
    return {"protocol":PROTOCOL,"diagnostic_only":True,"release_promoted":False,"cells":results}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("matrix")
    b=sub.add_parser("record");b.add_argument("root",type=Path);b.add_argument("cell",choices=CELLS);b.add_argument("block",type=int,choices=range(BLOCKS));b.add_argument("output",type=Path)
    a=sub.add_parser("aggregate");a.add_argument("root",type=Path);a.add_argument("output",type=Path)
    args=p.parse_args()
    if args.command=="matrix": print(json.dumps(matrix(),separators=(",",":")))
    elif args.command=="record": c.save(args.output,block_result(args.root,args.cell,args.block))
    else: c.save(args.output,aggregate(args.root))

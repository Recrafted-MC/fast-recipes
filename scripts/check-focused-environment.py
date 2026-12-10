#!/usr/bin/env python3
"""Review a single isolated-controller environment diagnostic; never promote."""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median

spec=importlib.util.spec_from_file_location("calibration",Path(__file__).with_name("check-focused-calibration.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
PROTOCOL="r007m-focused-environment-v1"
WARMUP=32
TRIALS=12

def require(ok,message): v.require(ok,message)

def cpu_ticks(before,after,key):
    a,b=(x["ticks"][key] for x in (before,after))
    require(len(a)==len(b) and len(a)>=8,"Missing CPU tick fields")
    # Guest time is already included in user/nice; do not double count it.
    delta=[y-x for x,y in zip(a[:8],b[:8])]
    total=sum(delta)
    # Linux iowait can decrease; do not silently coerce a bad observation.
    busy=None if total<=0 or any(x<0 for x in delta) else 100*(total-delta[3]-delta[4])/total
    return {"delta_ticks":delta,"total_ticks":total,"busy_percent":busy}

def audit(env,meta,outer):
    require(env["cpu"]==meta["cpu"] and env["physical"]==meta["physical"] and env["workers"]==meta["workers"],"Topology changed")
    records=env["raw_cpu"]
    require(len(records)==2 and records[1]["monotonic_ns"]>records[0]["monotonic_ns"],"Missing CPU snapshots")
    sibling=next(x for x in meta["physical"] if x!=meta["cpu"])
    raw=cpu_ticks(*records,f"cpu{sibling}")
    violations={}
    for phase in ("before","after"):
        snapshots=env["tasks_"+phase]
        require(snapshots["controller"]["pid"]==meta["controller_pid"] and snapshots["jvm"]["pid"]==outer["pid"],"Wrong process identity")
        errors=[]
        for kind,s in snapshots.items():
            require(s["tasks"],"Missing task evidence")
            for tid,t in s["tasks"].items():
                allowed={meta["cpu"]} if kind=="jvm" and int(tid)==outer["tid"] else set(meta["workers"])
                affinity=set(t["affinity"])
                require(type(t["runtime_ns"]) is int and t["runtime_ns"]>=0,"Bad runtime counter")
                if not affinity or not affinity<=allowed:
                    errors.append({"kind":kind,"tid":int(tid),"name":t["name"],"affinity":t["affinity"],"allowed":sorted(allowed)})
        if str(outer["tid"]) not in snapshots["jvm"]["tasks"]:
            errors.append({"kind":"jvm","tid":outer["tid"],"name":"missing server thread"})
        require(errors==env["violations"][phase],"Affinity audit mismatch")
        violations[phase]=errors
    # Task runtime covers the larger snapshot interval, not just crafting.
    runtime={}
    for kind in ("controller","jvm"):
        a,b=(env["tasks_"+p][kind]["tasks"] for p in ("before","after"))
        runtime[kind]=sum(b[t]["runtime_ns"]-a[t]["runtime_ns"] for t in a.keys()&b.keys() if b[t]["runtime_ns"]>=a[t]["runtime_ns"])
    return {"raw_sibling":raw,"violations":violations,"task_runtime_ns":runtime}

def summarize(rows,meta, *, trials=TRIALS):
    results={}
    for w in v.CLASSES:
        rr=[r for r in rows if r["workload"]==w]
        samples=[]
        for r in rr:
            for arm,s in r["arms"].items():
                e=audit(s["environment"],meta,s["outer"])
                samples.append({"index":r["index"],"arm":int(arm),"host_pass":s["quality_pass"],
                                "sibling_busy_percent":s["sibling_busy_percent"],"outer_pass":s["outer"]["quality_pass"],**e})
        measured=[s for s in samples if s["index"]>=0]
        busy=[s["sibling_busy_percent"] for s in measured if s["sibling_busy_percent"] is not None]
        raw=[s["raw_sibling"]["busy_percent"] for s in measured if s["raw_sibling"]["busy_percent"] is not None]
        # Preserve both qualified summaries and explicitly unqualified trends.
        drift={}
        for name,lo,hi in (("warmup_first8",-32,-24),("warmup_next8",-24,-16),("warmup_third8",-16,-8),("warmup_last8",-8,0),(f"measured_first{trials//2}",0,trials//2),(f"measured_last{trials//2}",trials//2,trials)):
            subset=[r for r in rr if lo<=r["index"]<hi]
            drift[name]={"median_cpu_ns":median(v.values(r,a) for r in subset for a in (0,1)),
                         "accepted_pairs":sum(r["quality_pass"] for r in subset)}
        results[w]={"qualified":v.describe(rr, trials=trials),"measured_arm_windows":len(measured),
                    "passing_arm_windows":sum(s["host_pass"] for s in measured),
                    "outer_passing_arm_windows":sum(s["outer_pass"] for s in measured),
                    "median_helper_sibling_busy_percent":median(busy) if busy else None,
                    "median_raw_sibling_busy_percent":median(raw) if raw else None,
                    "raw_unobservable":len(measured)-len(raw),
                    "median_raw_sibling_ticks":median(s["raw_sibling"]["total_ticks"] for s in measured),
                    "affinity_violation_windows":sum(any(s["violations"].values()) for s in samples),
                    "drift_all_diagnostic":drift,"windows":samples}
    return results

def load(root, block=0, *, protocol=PROTOCOL, warmup=WARMUP, trials=TRIALS):
    base=v.load(root,block,protocol=protocol,warmup=warmup,trials=trials)
    meta=v.read(root,"environment.json")
    require(meta["protocol"]==protocol and meta["diagnostic_only"] is True and len(meta["physical"])==2 and len(meta["workers"])>=2 and meta["cpu"] in meta["physical"] and not set(meta["physical"])&set(meta["workers"]) and meta["controller_affinity"]==meta["workers"],"Invalid isolation manifest")
    require(meta["cpu"]==base["manifest"]["cpu"] and set(meta["physical"])==set(base["manifest"]["quiet"]["siblings"]),"Wrong physical core")
    rows=[json.loads(l) for l in (root/"windows.jsonl").read_text().splitlines()]
    results=summarize(rows,meta,trials=trials)
    observable=all(x["qualified"]["observable"] for x in results.values())
    isolated=all(x["affinity_violation_windows"]==0 for x in results.values())
    return {"protocol":protocol,"diagnostic_only":True,"valid":True,"observable":observable,"isolated":isolated,
            "base":base,"environment":meta,"results":results}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    report=load(args.root)
    results=report["results"]
    observable,isolated=report["observable"],report["isolated"]
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for w,r in results.items():
        print(json.dumps({"workload":w,**{k:x for k,x in r.items() if k!="windows"}}),flush=True)
    print(json.dumps({"valid":True,"observable":observable,"isolated":isolated,"automatic_expansion":False}),flush=True)

if __name__=="__main__": main()

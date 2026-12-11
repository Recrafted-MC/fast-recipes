#!/usr/bin/env python3
"""Validate and summarize the R-007M A/A pilot, not a release gate."""
import argparse
import hashlib
import importlib.util
import json
from math import isfinite
from pathlib import Path
from statistics import median

spec=importlib.util.spec_from_file_location("confirm",Path(__file__).with_name("batching-confirmatory.py"))
c=importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
PROTOCOL="r007m-focused-aa-v1"
SIZES=(1,4,16)
WARMUP=8
TRIALS=12
CLASSES=("ordinary","sustained")
MARGIN=5.0  # exploratory resolution target, not release threshold

def require(ok,message): c.require(ok,message)

def read(root,name): return json.loads((root/name).read_text())

def order(block): return CLASSES if block in (0,3) else CLASSES[::-1]

def check_command(cmd,workload,arm,n):
    quick=workload=="sustained"
    require(cmd["arm"]==arm and cmd["quick"] is quick and cmd["segments"]==n and cmd["clean"] is True and len(cmd["rows"])==n,"Invalid command")
    require(len(cmd["timer_floor_ns"])==16 and all(type(x) is int and x>=0 for x in cmd["timer_floor_ns"]),"Timer floor invalid")
    for s in cmd["rows"]:
        require((s["crafts"],s["clicks"],s["lookups"],s["crafted_stat_delta"])==
                ((64,1,320,64) if quick else (8,8,16,32)),"Wrong result take")
        require(all(type(s[k]) is int and s[k]>0 for k in ("cpu_ns","setup_cpu_ns","reset_cpu_ns")),"Invalid CPU")
        require(all(type(s[k]) is int and s[k]>=0 for k in ("allocated_bytes","setup_allocated_bytes","reset_allocated_bytes","setup_lookups","reset_lookups","state_id_delta")),"Invalid counters")
    return cmd["rows"]

def check_arm(sample,workload,arm):
    require(sample["arm"]==arm and sample["status"]=={"batching":False,"recomputations":False} and sample["survival"]==c.SURVIVAL,"Wrong arm status")
    require(len(sample["commands"])==4,"Wrong command count")
    segments=[s for cmd in sample["commands"] for s in check_command(cmd,workload,arm,4)]
    require(sample["lookups"]==sum(s[k] for s in segments for k in ("lookups","setup_lookups","reset_lookups")),"Lookup conservation")
    require(sample["result_packets"]>=16*(256 if workload=="sustained" else 8) and sample["full_packets"]>=0,"Missing packet observations")
    check_host(sample)
    return segments

def check_host(sample):
    x=sample["outer"]
    require(x["clock"]=="linux_schedstat_ns" and x["cgroup_throttled"]==0 and x["max_wait_fraction"]==.25,"Invalid outer host boundary")
    require(all(isinstance(x[k],(int,float)) and isfinite(x[k]) and x[k]>0 for k in ("cpu_ns","wall_ns")),"Invalid outer counters")
    busy=sample["sibling_busy_percent"]
    expected=x["quality_pass"] and busy is not None and isfinite(busy) and busy<=15
    require(sample["quality_pass"]==expected,"Wrong quality flag")
    if expected:
        require(x["runqueue_wait_fraction"]<=.25 and x["throttling_observed"] is True,"Host quality violation")

def effect(a,b): return 100*(b/a-1)

def values(row,arm,size=16,metric="cpu_ns"):
    return sum(s[metric] for cmd in row["arms"][str(arm)]["commands"] for s in cmd["rows"][:4]) if size==16 else sum(s[metric] for s in row["arms"][str(arm)]["commands"][0]["rows"][:size])

def describe(rows, *, trials=TRIALS):
    selected=[r for r in rows if r["index"]>=0 and r["quality_pass"]]
    orders={str(i):[r for r in selected if r["first"]==i] for i in (0,1)}
    enough=all(len(v)>=4 for v in orders.values())
    result={"accepted":len(selected),"order_counts":{k:len(v) for k,v in orders.items()},"observable":enough,"sizes":{}}
    if not enough: return result
    for size in SIZES:
        changes=[effect(values(r,0,size),values(r,1,size)) for r in selected]
        result["sizes"][str(size)]={"median_percent":median(changes),"median_abs_percent":median(map(abs,changes)),
            "order_medians_percent":{k:median(effect(values(r,0,size),values(r,1,size)) for r in v) for k,v in orders.items()}}
    crafts=8 if rows[0]["workload"]=="ordinary" else 64
    result["cpu_ns_per_craft"]=median(values(r,a)/(16*crafts) for r in selected for a in (0,1))
    result["allocated_bytes_per_craft"]=median(values(r,a,metric="allocated_bytes")/(16*crafts) for r in selected for a in (0,1))
    result["setup_ns_per_segment"]=median(values(r,a,metric="setup_cpu_ns")/16 for r in selected for a in (0,1))
    result["reset_ns_per_segment"]=median(values(r,a,metric="reset_cpu_ns")/16 for r in selected for a in (0,1))
    result["focused_share_percent"]=median(100*values(r,a)/r["arms"][str(a)]["outer"]["cpu_ns"] for r in selected for a in (0,1))
    result["timer_floor_ns"]=median(x for r in selected for a in (0,1) for cmd in r["arms"][str(a)]["commands"] for x in cmd["timer_floor_ns"])
    result["timer_floor_share_percent"]=100*result["timer_floor_ns"]/(result["cpu_ns_per_craft"]*crafts)
    result["drift"]={}
    for a in (0,1):
        warm=[values(r,a) for r in rows if -4<=r["index"]<0 and r["quality_pass"]]
        early=[values(r,a) for r in selected if r["index"]<trials//2]
        late=[values(r,a) for r in selected if r["index"]>=trials//2]
        result["drift"][str(a)]={"warmup_to_early_percent":effect(median(warm),median(early)) if len(warm)>=2 and len(early)>=2 else None,
                               "early_to_late_percent":effect(median(early),median(late)) if len(early)>=2 and len(late)>=2 else None}
    return result

def load(root,block, *, protocol=PROTOCOL, warmup=WARMUP, trials=TRIALS,
         class_order=None, command_check=check_command, arm_check=check_arm,
         pair_check=None, summarizer=None):
    workloads=tuple(class_order if class_order is not None else order(block))
    m=read(root,"manifest.json")
    require(m["protocol"]==protocol and m["diagnostic_only"] is True and m["block"]==block and m["classes"]==list(workloads),"Wrong protocol or block")
    require((m["warmup"],m["trials"],m["commands"],m["segments"])==(warmup,trials,4,4),"Wrong fixed schedule")
    require(read(root,"completed.json")=={"session":m["session"],"pairs":len(workloads)*(warmup+trials)},"Missing completion")
    require("Loading Minecraft 26.3 with Fabric Loader 0.20.1" in (root/"console.log").read_text(errors="replace"),"Wrong server")
    q=m["quiet"];aff=m["affinity"]
    require(q["quiet"] and q["consecutive_quiet_samples"]>=10 and q["max_busy_percent"]==10 and q["max_cpu_pressure_some_avg10"]==5 and len(q["siblings"])==2 and q["cpu"]==m["cpu"] and aff["server_thread"]==[m["cpu"]] and len(aff["jvm_leader"])>=2 and not set(aff["jvm_leader"])&set(q["siblings"]),"Host topology mismatch")
    world={"world":c.WORLD,"player":c.SURVIVAL}
    require(read(root,"world-before.json")==read(root,"world-after.json")==world,"World changed")
    audit=read(root,"arm-audit.json")
    require(set(audit)=={w+"-"+phase for w in workloads for phase in ("after-warmup","after-measurement")},"Missing audits")
    for w in workloads:
        c.audit_valid({"after_warmup":audit[w+"-after-warmup"],"after_measurement":audit[w+"-after-measurement"]})
        for a in (0,1): command_check(read(root,f"preflight-{w}-{a}.json"),w,a,1)
    require(all(x==next(iter(audit.values())) for x in audit.values()),"Arm identity changed between classes")
    before,after=(read(root,f"cgroup-{phase}.json") for phase in ("before","after"))
    require(before["cgroup"]==after["cgroup"] and before["nr_throttled"]==after["nr_throttled"],"Cgroup changed")
    rows=[json.loads(l) for l in (root/"windows.jsonl").read_text().splitlines()]
    require([(r["workload"],r["index"]) for r in rows]==[(w,i) for w in workloads for i in range(-warmup,trials)],"Incomplete schedule")
    for r in rows:
        require(r["first"]==(r["index"]%2)^(block%2) and set(r["arms"])=={"0","1"},"Wrong arm order")
        a,b=(r["arms"][str(i)] for i in (0,1))
        sa,sb=(arm_check(x,r["workload"],i) for i,x in enumerate((a,b)))
        if pair_check:
            pair_check(r["workload"],a,b,sa,sb)
        else:
            require(a["lookups"]==b["lookups"] and a["result_packets"]==b["result_packets"],"A/A count mismatch")
            require(all(x[k]==y[k] for x,y in zip(sa,sb) for k in ("setup_lookups","reset_lookups","state_id_delta")),"Segment state/count mismatch")
        require(r["quality_pass"]==(a["quality_pass"] and b["quality_pass"]),"Wrong pair quality")
        require((a["outer"]["pid"],a["outer"]["tid"])==(b["outer"]["pid"],b["outer"]["tid"]),"Different JVM/thread")
    require(len({(a["outer"]["pid"],a["outer"]["tid"]) for r in rows for a in r["arms"].values()})==1,"JVM changed")
    return {"manifest":m,"summary":{w:(summarizer or describe)([r for r in rows if r["workload"]==w],trials=trials) for w in workloads},
            "evidence_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.iterdir()) if p.is_file()}}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--preflight",action="store_true")
    args=p.parse_args()
    blocks={};errors={}
    for block in range(1 if args.preflight else 4):
        try: blocks[str(block)]=load(args.root/f"focused-aa-{block}",block)
        except (ValueError,KeyError,TypeError,OSError) as e: errors[str(block)]=str(e)
    valid=not errors
    if valid:
        manifests=[v["manifest"] for v in blocks.values()]
        valid=len({m["session"] for m in manifests})==len(manifests) and len({c.digest(m["inputs"]) for m in manifests})==1
        if not valid: errors["global"]="Duplicate session or mixed inputs"
    observable=valid and all(s["observable"] for b in blocks.values() for s in b["summary"].values())
    cells={}
    if observable and not args.preflight:
        for w in CLASSES:
            summaries=[b["summary"][w] for b in blocks.values()]
            cells[w]={}
            for size in SIZES:
                items=[s["sizes"][str(size)] for s in summaries]
                med=median(x["median_abs_percent"] for x in items)
                order_medians={k:median(x["order_medians_percent"][k] for x in items) for k in ("0","1")}
                cells[w][str(size)]={"block_medians_percent":[x["median_percent"] for x in items],
                    "median_abs_pair_percent":med,"order_medians_percent":order_medians,
                    "resolution_screen":med<=MARGIN and all(abs(x)<=MARGIN for x in order_medians.values())}
    report={"protocol":PROTOCOL,"diagnostic_only":True,"preflight":args.preflight,"valid":valid,"observable":observable,"errors":errors,"blocks":blocks,"cells":cells}
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for b,v in blocks.items(): print(json.dumps({"block":b,"summary":v["summary"]}),flush=True)
    print(json.dumps({"valid":valid,"observable":observable,"errors":errors,"cells":cells}),flush=True)
    if not valid or (args.preflight and not observable): raise SystemExit("Incomplete or unobservable calibration; do not expand")

if __name__=="__main__": main()

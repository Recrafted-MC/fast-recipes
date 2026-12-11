#!/usr/bin/env python3
"""Offline R-007S stock intensity screen; descriptive, not qualification."""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys

spec=importlib.util.spec_from_file_location("environment",Path(__file__).with_name("check-focused-environment.py"))
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
v=e.v
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"benchmarks"))
from focused_intensity_spec import PROTOCOL,WARMUP,TRIALS,SEGMENTS,COMMANDS,CELLS,classes,expected
require=v.require

def check_status(status,w,arm):
    require(status["batching"] is bool(arm) and type(status["recomputations"]) is bool
            and (not arm or not CELLS[w][2] or status["recomputations"]),"Wrong stock capability")

def check_command(cmd,w,arm,n):
    x=expected(w,arm)
    require(cmd["arm"]==arm and cmd["enabled"] is bool(arm) and cmd["quick"] is x["quick"]
            and cmd["crafts"]==x["crafts"] and cmd["slots"]==x["slots"]
            and cmd["segments"]==n and cmd["clean"] is True and len(cmd["rows"])==n,"Wrong command")
    require(len(cmd["timer_floor_ns"])==16 and all(type(y) is int and y>=0 for y in cmd["timer_floor_ns"]),"Invalid timer floor")
    for s in cmd["rows"]:
        require(all(s[k]==x[k] for k in ("crafts","clicks","lookups","crafted_stat_delta")),"Wrong segment counts")
        require(all(type(s[k]) is int and s[k]>0 for k in ("cpu_ns","setup_cpu_ns","reset_cpu_ns")),"Invalid CPU")
        require(all(type(s[k]) is int and s[k]>=0 for k in ("allocated_bytes","setup_allocated_bytes","reset_allocated_bytes","setup_lookups","reset_lookups","state_id_delta")),"Invalid counters")
    if n==1:
        check_status(cmd["status"],w,arm)
        require(cmd["result_packets"]==x["slots"]+x["result_packets"] and cmd["full_packets"]>=0,"Wrong preflight packet counts")
    return cmd["rows"]

def check_arm(sample,w,arm, *, command_count=COMMANDS):
    require(sample["arm"]==arm and sample["survival"]==v.c.SURVIVAL,"Wrong arm")
    check_status(sample["status"],w,arm)
    require(len(sample["commands"])==command_count,"Wrong command count")
    segments=[s for cmd in sample["commands"] for s in check_command(cmd,w,arm,SEGMENTS)]
    require(sample["lookups"]==sum(s[k] for s in segments for k in ("lookups","setup_lookups","reset_lookups")),"Lookup conservation")
    x=expected(w,arm)
    require(sample["result_packets"]==command_count*SEGMENTS*(x["slots"]+x["result_packets"]) and sample["full_packets"]>=0,"Wrong packet counts")
    v.check_host(sample)
    return segments

def pair_check(w,a,b,sa,sb):
    require(all(x[k]==y[k] for x,y in zip(sa,sb) for k in ("setup_lookups","reset_lookups","crafted_stat_delta")),"A/B output or setup/reset mismatch")
    if w=="ordinary":
        require(all(x["state_id_delta"]==y["state_id_delta"] for x,y in zip(sa,sb)),"Ordinary state ID mismatch")

def describe(rows, *, trials=TRIALS, command_count=COMMANDS):
    w=rows[0]["workload"]
    n=CELLS[w][0]
    selected=[r for r in rows if r["index"]>=0 and r["quality_pass"]]
    orders={str(i):[r for r in selected if r["first"]==i] for i in (0,1)}
    out={"accepted":len(selected),"orders":{k:len(x) for k,x in orders.items()},
         "observable":all(len(x)>=4 for x in orders.values()),"sizes":{}}
    if not out["observable"]: return out
    count=command_count*SEGMENTS
    def total(r,a,metric="cpu_ns"):
        return sum(s[metric] for cmd in r["arms"][str(a)]["commands"] for s in cmd["rows"])
    for metric in ("cpu_ns","allocated_bytes","setup_cpu_ns","reset_cpu_ns"):
        values=lambda r,a:total(r,a,metric)
        a,b=([values(r,i) for r in selected] for i in (0,1))
        effects=[v.effect(x,y) for x,y in zip(a,b) if x>0]
        out[metric]={"off_per_craft":median(a)/(n*count),"on_per_craft":median(b)/(n*count),
            "paired_delta_per_take":median(y-x for x,y in zip(a,b))/count,
            "paired_delta_per_craft":median(y-x for x,y in zip(a,b))/(n*count),
            "median_percent":median(effects) if effects else None,
            "order_medians_percent":{k:median(v.effect(values(r,0),values(r,1)) for r in rs if values(r,0)>0)
                if any(values(r,0)>0 for r in rs) else None for k,rs in orders.items()}}
    for size in v.SIZES:
        def prefix(r,a):
            return sum(s["cpu_ns"] for cmd in r["arms"][str(a)]["commands"][:(size+SEGMENTS-1)//SEGMENTS] for s in cmd["rows"][:min(size,SEGMENTS)])
        changes=[v.effect(prefix(r,0),prefix(r,1)) for r in selected]
        out["sizes"][str(size)]={"median_percent":median(changes),"median_abs_percent":median(map(abs,changes))}
    out["drift"]={}
    for a in (0,1):
        early=[total(r,a) for r in selected if r["index"]<trials//2]
        late=[total(r,a) for r in selected if r["index"]>=trials//2]
        out["drift"][str(a)]=v.effect(median(early),median(late)) if len(early)>=2 and len(late)>=2 else None
    out["focused_share_percent"]={str(a):median(100*total(r,a)/r["arms"][str(a)]["outer"]["cpu_ns"] for r in selected) for a in (0,1)}
    out["timer_floor_ns"]=median(x for r in selected for a in (0,1) for cmd in r["arms"][str(a)]["commands"] for x in cmd["timer_floor_ns"])
    return out

def load(root,block, *, protocol=PROTOCOL, class_order=None, measured_commands=None):
    workloads=tuple(classes(block) if class_order is None else class_order)
    def check_sample(sample,w,arm):
        count=len(sample["commands"])
        require(count in ({COMMANDS,measured_commands[w]} if measured_commands else {COMMANDS}),"Unexpected command count")
        return check_arm(sample,w,arm,command_count=count)
    def summarize(rows, *, trials):
        return describe(rows,trials=trials,command_count=measured_commands[rows[0]["workload"]] if measured_commands else COMMANDS)
    report=v.load(root,block,protocol=protocol,warmup=WARMUP,trials=TRIALS,
        class_order=workloads,command_check=check_command,arm_check=check_sample,pair_check=pair_check,summarizer=summarize)
    meta=v.read(root,"environment.json")
    m=report["manifest"]
    require(meta["protocol"]==protocol and meta["diagnostic_only"] is True and meta["cpu"]==m["cpu"]
            and len(meta["physical"])==2 and set(meta["physical"])==set(m["quiet"]["siblings"])
            and len(meta["workers"])>=2 and not set(meta["physical"])&set(meta["workers"])
            and meta["controller_affinity"]==meta["workers"],"Invalid isolation manifest")
    rows=[json.loads(l) for l in (root/"windows.jsonl").read_text().splitlines()]
    if measured_commands is not None:
        require(m["measured_commands"]==measured_commands,"Wrong measured command schedule")
        for r in rows:
            count=measured_commands[r["workload"]] if r["index"]>=0 else COMMANDS
            require(all(len(a["commands"])==count for a in r["arms"].values()),"Wrong phase command count")
    for w in workloads:
        samples=[]
        for r in rows:
            if r["workload"]!=w: continue
            for a,x in r["arms"].items():
                audited=e.audit(x["environment"],meta,x["outer"])
                samples.append({"index":r["index"],"arm":int(a),"host_pass":x["quality_pass"],
                                "helper_busy":x["sibling_busy_percent"],**audited})
        measured=[s for s in samples if s["index"]>=0]
        report["summary"][w]["environment"]={
            "violations":sum(any(x["violations"].values()) for x in samples),
            "raw_unobservable":sum(x["raw_sibling"]["busy_percent"] is None for x in measured),
            "passing_arms":sum(x["host_pass"] for x in measured),
            "median_raw_ticks":median(x["raw_sibling"]["total_ticks"] for x in measured)}
    return report

def evaluate(blocks,errors,preflight=False, *, protocol=PROTOCOL, workloads=CELLS, references=("ordinary","table64")):
    valid=not errors and set(blocks)==({"0"} if preflight else {"0","1","2","3"})
    if valid:
        ms=[b["manifest"] for b in blocks.values()]
        valid=len({m["session"] for m in ms})==len(ms) and len({json.dumps(m["inputs"],sort_keys=True) for m in ms})==1
        if not valid: errors["global"]="Duplicate sessions or mixed inputs"
    isolated=valid and all(x["environment"]["violations"]==0 for b in blocks.values() for x in b["summary"].values())
    # Only the two previously calibrated reference cells gate expansion.
    # All cells must be structurally valid; short-cell observability is reported,
    # never a reason to select a favorable performance result.
    reference_observable=isolated and all(b["summary"][w]["observable"] for b in blocks.values() for w in references)
    cells={}
    if isolated and not preflight:
        for w in workloads:
            items=[b["summary"][w] for b in blocks.values()]
            cell={"observable":all(x["observable"] for x in items),"accepted":[x["accepted"] for x in items]}
            if cell["observable"]:
                cpu=[x["cpu_ns"] for x in items]
                effects=[x["median_percent"] for x in cpu]
                orders={k:median(x["order_medians_percent"][k] for x in cpu) for k in ("0","1")}
                effect=median(effects)
                cell.update({"block_cpu_percent":effects,"median_cpu_percent":effect,"order_medians_percent":orders,
                    "block_cpu_delta_ns_per_take":[x["paired_delta_per_take"] for x in cpu],
                    "median_cpu_delta_ns_per_take":median(x["paired_delta_per_take"] for x in cpu),
                    "median_alloc_delta_bytes_per_craft":median(x["allocated_bytes"]["paired_delta_per_craft"] for x in items),
                    "repeatable_benefit_screen":effect<=-5 and all(x<0 for x in effects) and all(x<0 for x in orders.values()),
                    "repeatable_cost_screen":effect>=5 and all(x>0 for x in effects) and all(x>0 for x in orders.values())})
            cells[w]=cell
    return {"protocol":protocol,"diagnostic_only":True,"valid":valid,"isolated":isolated,
            "reference_observable":reference_observable,"preflight":preflight,"errors":errors,"blocks":blocks,"cells":cells,"automatic_promotion":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);p.add_argument("output",type=Path);p.add_argument("--preflight",action="store_true");args=p.parse_args()
    blocks={};errors={}
    for i in range(1 if args.preflight else 4):
        try: blocks[str(i)]=load(args.root/f"focused-intensity-{i}",i)
        except (ValueError,KeyError,TypeError,OSError) as ex: errors[str(i)]=str(ex)
    report=evaluate(blocks,errors,args.preflight)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for k,b in blocks.items(): print(json.dumps({"block":k,"summary":b["summary"]}),flush=True)
    print(json.dumps({k:x for k,x in report.items() if k!="blocks"}),flush=True)
    if not report["reference_observable"]: raise SystemExit("Invalid/non-isolated/unobservable reference cells; do not expand")

if __name__=="__main__": main()

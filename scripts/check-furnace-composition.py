#!/usr/bin/env python3
"""Validate archived composition and mutation diagnostic and report no timing inference."""
import argparse,importlib.util,json
from pathlib import Path
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
spec=module("contract",Path(__file__).with_name("furnace-composition-spec.py"))
def read(root,name): return json.loads((root/name).read_text())
def check_tasks(t,m):
    for kind,pid in (("controller",m["controller_pid"]),("jvm",m["pid"])):
        s=t[kind];spec.require(s["pid"]==pid and s["tasks"],"Task identity")
        for tid,x in s["tasks"].items():
            allowed={m["cpu"]} if kind=="jvm" and int(tid)==m["tid"] else set(m["workers"])
            spec.require(x["affinity"] and set(x["affinity"])<=allowed,"Affinity violation")
    spec.require(str(m["tid"]) in t["jvm"]["tasks"],"Missing server thread")
def load(root,b):
    m=read(root,"manifest.json");arm=spec.ARMS[b]
    spec.require(m["protocol"]==spec.PROTOCOL and m["block"]==b and m["arm"]==arm,"Wrong manifest")
    spec.require(len(m["physical"])==2 and m["cpu"] in m["physical"] and len(m["workers"])>=2 and not set(m["physical"])&set(m["workers"]),"Topology")
    spec.require(m["quiet"]["quiet"] is True,"Quiet gate")
    args=m["jvm_args"]
    spec.require(all(sum(x.startswith(prefix) for x in args)==1 for prefix in ("-Xms","-Xmx")),"Duplicate or missing heap settings")
    for flag in ("-Dfastrecipes.furnaceHits=false","-Dfastrecipes.furnaceMisses="+str(b!=0).lower()):
        spec.require(flag in args,"Wrong cache setting")
    c=read(root,"completed.json");rows=read(root,"windows.json")
    spec.require(c=={"session":m["session"],"windows":len(spec.WORKLOADS),"mutations":len(spec.schedule())} and tuple(r["workload"] for r in rows)==spec.WORKLOADS,"Incomplete schedule")
    spec.require(read(root,"cgroup-before.json")==read(root,"cgroup-after.json"),"Cgroup changed")
    world=read(root,"world-before.json")
    spec.require(world==read(root,"world-after.json") and world["player"]=={"health":20.0,"respawns":0},"World/player changed")
    console=(root/"console.log").read_text()
    spec.require("Loading Minecraft 26.3 with Fabric Loader 0.20.1" in console and "fast_recipes_furnace_probe 1.0.0" in console,"Wrong loader identity")
    spec.require(("lithium 0.26.6+mc26.3" in console)==(b==2),"Wrong Lithium identity")
    spec.require(("furnace miss experiment reused a negative result for smelting" in console)==(b!=0),"Wrong miss reuse log")
    summary=[]
    for r in rows:
        for phase in ("tasks_before","tasks_after"): check_tasks(r[phase],m)
        summary.append(spec.check_window(r,arm))
    mutations=read(root,"mutations.json")
    spec.require([(r["case"],r["round"],r["item"],r["amount"]) for r in mutations]==spec.schedule(),"Incomplete mutation schedule")
    ms=[]
    for r in mutations:
        for phase in ("tasks_before","tasks_after"): check_tasks(r[phase],m)
        ms.append(spec.check_mutation(r,arm))
    return {"manifest":m,"cells":summary,"mutations":ms}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);p.add_argument("output",type=Path);p.add_argument("--preflight",action="store_true");a=p.parse_args()
    blocks={};errors={}
    for b in range(1 if a.preflight else 3):
        try: blocks[str(b)]=load(a.root/f"furnace-composition-{b}",b)
        except (ValueError,KeyError,TypeError,OSError) as e: errors[str(b)]=str(e)
    if not errors:
        ms=[b["manifest"] for b in blocks.values()]
        if len({m["session"] for m in ms})!=len(ms) or len({json.dumps(m["inputs"],sort_keys=True) for m in ms})!=1 or len({m["fixture_sha256"] for m in ms})!=1: errors["global"]="Session/input/fixture identity"
    report={"protocol":spec.PROTOCOL,"valid":not errors,"preflight":a.preflight,"count_only":True,"blocks":blocks,"errors":errors,"automatic_treatment":False}
    a.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report),flush=True)
    if errors: raise SystemExit("Invalid diagnostic; do not expand")
if __name__=="__main__": main()

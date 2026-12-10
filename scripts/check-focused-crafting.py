#!/usr/bin/env python3
"""Offline R-007M feasibility gate; no statistical qualification."""
import argparse
import hashlib
import json
from pathlib import Path

PROTOCOL = "r007m-focused-feasibility-v1"

def require(condition, message):
    if not condition:
        raise ValueError(message)

def load(root):
    manifest=json.loads((root/"manifest.json").read_text())
    marker=json.loads((root/"completed.json").read_text())
    rows=[json.loads(line) for line in (root/"cases.jsonl").read_text().splitlines()]
    require(manifest["protocol"]==PROTOCOL and manifest["diagnostic_only"] is True, "Wrong protocol")
    require(marker=={"session":manifest["session"],"cases":16} and len(rows)==16,"Incomplete cases")
    require("Loading Minecraft 26.3 with Fabric Loader 0.20.1" in (root/"console.log").read_text(errors="replace"),"Missing server identity")
    audit=json.loads((root/"arm-audit.json").read_text())
    require(audit["production_lookup_absent"] is True and len(audit["arms"])==2,"Wrong arm audit")
    require(len({a["lookup_identity"] for a in audit["arms"]})==2 and all(a["mode"]=="adaptive-hashed" and a["capacity"]==16 and a["hashed_storage"] for a in audit["arms"]),"Wrong lookup arms")
    cases={}
    for row in rows:
        key=(row["enabled"],row["workload"],row["driver"],row["timed"])
        require(key not in cases and row["clean"] is True,"Duplicate or dirty case")
        cases[key]=row
        require(row["status"]["batching"] is row["enabled"],"Wrong selector")
        if row["enabled"] and row["workload"]!="ordinary":
            require(row["status"]["recomputations"] is True,"Stock capability missing")
        n={"ordinary":8,"sustained":64,"partial":1}[row["workload"]]
        clicks=8 if row["workload"]=="ordinary" else 1
        require(row["crafts"]==n and row["clicks"]==clicks and row["lookups"]>0 and row["result_packets"]>0,"Wrong operation counts")
        stat="planks_crafted" if row["workload"]=="ordinary" else "tables_crafted"
        require(row["after"][stat]-row["before"][stat]==n*(4 if stat=="planks_crafted" else 1),"Wrong stat delta")
        if row["timed"]:
            require(row["trace"] is None and row["driver"]=="direct" and row["timing"]["timed"] is True and row["timing"]["cpu_ns"]>0 and row["timing"]["allocated_bytes"]>=0,"Invalid timing")
        else:
            require(row["trace"]=={"entered":clicks,"completed":clicks,"result_clicks":0 if clicks==8 else 1,"pending":0},"Invalid trace")
    differences=[]
    for enabled in (False,True):
        for workload in ("ordinary","sustained","partial"):
            a,b=(cases[(enabled,workload,d,False)] for d in ("protocol","direct"))
            for stage in ("before","after"):
                for field in ("menu","slots","carried"):
                    require(a[stage][field]==b[stage][field],f"{workload}: state differs {stage}/{field}")
            for field in ("lookups","result_packets"):
                if a[field]!=b[field]:
                    differences.append({"enabled":enabled,"workload":workload,"field":field,"protocol":a[field],"direct":b[field]})
            if workload!="partial":
                t=cases[(enabled,workload,"direct",True)]
                for field in ("lookups","result_packets"):
                    require(t[field]==b[field],f"{workload}: traced versus untraced count differs")
        # An enabled sustained take must demonstrate the expected mechanism.
    for driver in ("protocol","direct"):
        off=cases[(False,"sustained",driver,False)]
        on=cases[(True,"sustained",driver,False)]
        require(on["lookups"]<off["lookups"] and on["result_packets"]<off["result_packets"],"Missing stock reductions")
        off=cases[(False,"ordinary",driver,False)]
        on=cases[(True,"ordinary",driver,False)]
        require(on["lookups"]==off["lookups"] and on["result_packets"]==off["result_packets"],"Ordinary counts changed")
    return {"manifest":manifest,"differences":differences,"cases":rows,
            "evidence_sha256":{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ("manifest.json","completed.json","cases.jsonl","arm-audit.json","console.log")}}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    results={}
    errors={}
    for block in range(2):
        try:
            results[str(block)]=load(args.root/f"focused-feasibility-{block}")
            require(results[str(block)]["manifest"]["block"]==block,"Wrong block")
        except (ValueError,KeyError,TypeError,OSError) as error:
            errors[str(block)]=str(error)
    if not errors:
        a,b=results.values()
        require(a["manifest"]["session"]!=b["manifest"]["session"] and a["manifest"]["inputs"]==b["manifest"]["inputs"],"Duplicate session or mixed inputs")
    passed=not errors and all(not x["differences"] for x in results.values())
    report={"protocol":PROTOCOL,"diagnostic_only":True,"feasibility_pass":passed,"errors":errors,"blocks":results}
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({"feasibility_pass":passed,"errors":errors,"differences":{k:v["differences"] for k,v in results.items()}}))
    if not passed: raise SystemExit("Feasibility incomplete or path differences need review")

if __name__=="__main__": main()

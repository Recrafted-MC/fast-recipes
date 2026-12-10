#!/usr/bin/env python3
"""Archived v2 calibration; no treatment authorization."""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import median

spec=importlib.util.spec_from_file_location("environment",Path(__file__).with_name("check-focused-environment.py"))
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
PROTOCOL="r007m-focused-aa-v2"

def evaluate(blocks, errors, preflight=False):
    valid=not errors and set(blocks)==({"0"} if preflight else {"0","1","2","3"})
    if valid:
        manifests=[b["base"]["manifest"] for b in blocks.values()]
        valid=len({m["session"] for m in manifests})==len(manifests) and len({json.dumps(m["inputs"],sort_keys=True) for m in manifests})==1
        if not valid: errors["global"]="Duplicate sessions or mixed inputs"
    isolated=valid and all(b["isolated"] for b in blocks.values())
    observable=isolated and all(b["observable"] for b in blocks.values())
    cells={}
    if observable and not preflight:
        for w in e.v.CLASSES:
            cells[w]={}
            for size in e.v.SIZES:
                items=[b["results"][w]["qualified"]["sizes"][str(size)] for b in blocks.values()]
                med=median(x["median_abs_percent"] for x in items)
                orders={k:median(x["order_medians_percent"][k] for x in items) for k in ("0","1")}
                cells[w][str(size)]={"block_medians_percent":[x["median_percent"] for x in items],
                    "block_median_abs_percent":[x["median_abs_percent"] for x in items],
                    "median_abs_pair_percent":med,"order_medians_percent":orders,
                    "resolution_screen":med<=e.v.MARGIN and all(abs(x)<=e.v.MARGIN for x in orders.values())}
    return {"protocol":PROTOCOL,"diagnostic_only":True,"preflight":preflight,"valid":valid,
            "isolated":isolated,"observable":observable,"errors":errors,"blocks":blocks,"cells":cells,
            "automatic_treatment":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--preflight",action="store_true")
    args=p.parse_args()
    blocks={};errors={}
    for i in range(1 if args.preflight else 4):
        try: blocks[str(i)]=e.load(args.root/f"focused-aa-v2-{i}",i,protocol=PROTOCOL,warmup=32,trials=16)
        except (ValueError,KeyError,TypeError,OSError) as ex: errors[str(i)]=str(ex)
    report=evaluate(blocks,errors,args.preflight)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for k,b in blocks.items():
        print(json.dumps({"block":k,"isolated":b["isolated"],"observable":b["observable"],
            "results":{w:{n:v for n,v in r.items() if n!="windows"} for w,r in b["results"].items()}}),flush=True)
    print(json.dumps({k:v for k,v in report.items() if k!="blocks"}),flush=True)
    if not report["observable"]: raise SystemExit("Invalid, non-isolated or unobservable calibration; do not expand")

if __name__=="__main__": main()

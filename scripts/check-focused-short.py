#!/usr/bin/env python3
"""Validate the fixed short-density schedule and summarize independent blocks."""
import argparse
import importlib.util
import json
from pathlib import Path
spec=importlib.util.spec_from_file_location("intensity",Path(__file__).with_name("check-focused-intensity.py"))
i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
from focused_short_spec import PROTOCOL,MEASURED_COMMANDS,classes

def evaluate(blocks,errors,preflight=False):
    return i.evaluate(blocks,errors,preflight,protocol=PROTOCOL,
        workloads=MEASURED_COMMANDS,references=tuple(MEASURED_COMMANDS))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);p.add_argument("output",type=Path);p.add_argument("--preflight",action="store_true");args=p.parse_args()
    blocks={};errors={}
    for block in range(1 if args.preflight else 4):
        try:
            blocks[str(block)]=i.load(args.root/f"focused-short-{block}",block,
                protocol=PROTOCOL,class_order=classes(block),measured_commands=MEASURED_COMMANDS)
        except (ValueError,KeyError,TypeError,OSError) as ex: errors[str(block)]=str(ex)
    report=evaluate(blocks,errors,args.preflight)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for k,b in blocks.items(): print(json.dumps({"block":k,"summary":b["summary"]}),flush=True)
    print(json.dumps({k:x for k,x in report.items() if k!="blocks"}),flush=True)
    if not report["reference_observable"]: raise SystemExit("Incomplete/non-isolated/unobservable short-density study; do not expand")

if __name__=="__main__": main()

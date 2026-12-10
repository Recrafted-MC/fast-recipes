#!/usr/bin/env python3
"""Regression tests for feasibility evidence handling, not Minecraft parity."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location("check",Path(__file__).with_name("check-focused-crafting.py"))
v=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)

def fixture(root):
    rows=[]
    for enabled in (False,True):
        for workload,crafts,clicks in (("ordinary",8,8),("sustained",64,1),("partial",1,1)):
            for driver,timed in (("protocol",False),("direct",False),("direct",True)) if workload!="partial" else (("protocol",False),("direct",False)):
                before={"menu":"InventoryMenu","slots":[],"carried":{},"tables_crafted":0,"planks_crafted":0}
                after=dict(before)
                after["planks_crafted" if workload=="ordinary" else "tables_crafted"]=crafts*(4 if workload=="ordinary" else 1)
                reduced=enabled and workload=="sustained"
                rows.append({"enabled":enabled,"workload":workload,"driver":driver,"timed":timed,"clean":True,
                    "status":{"batching":enabled,"recomputations":enabled},"crafts":crafts,"clicks":clicks,
                    "before":before,"after":after,"lookups":5 if reduced else 10,"result_packets":3 if reduced else 8,
                    "timing":{"timed":True,"cpu_ns":100,"allocated_bytes":50} if timed else None,
                    "trace":None if timed else {"entered":clicks,"completed":clicks,"result_clicks":0 if clicks==8 else 1,"pending":0}})
    files={"manifest.json":{"protocol":v.PROTOCOL,"diagnostic_only":True,"block":0,"session":"test","inputs":{}},
           "completed.json":{"session":"test","cases":16},
           "arm-audit.json":{"production_lookup_absent":True,"arms":[{"lookup_identity":i,"mode":"adaptive-hashed","capacity":16,"hashed_storage":True} for i in (0,1)]}}
    for name,value in files.items(): (root/name).write_text(json.dumps(value))
    (root/"console.log").write_text("Loading Minecraft 26.3 with Fabric Loader 0.20.1")
    write_rows(root,rows)
    return rows

def write_rows(root,rows):
    (root/"cases.jsonl").write_text("\n".join(json.dumps(row) for row in rows)+"\n")

class Tests(unittest.TestCase):
    def test_archive_and_missing_marker(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            fixture(root)
            self.assertEqual(v.load(root)["differences"],[])
            (root/"completed.json").unlink()
            with self.assertRaises(FileNotFoundError): v.load(root)

    def test_duplicate_cases(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            rows=fixture(root)
            rows[-1]=rows[0]
            write_rows(root,rows)
            with self.assertRaisesRegex(ValueError,"Duplicate"): v.load(root)

    def test_packet_difference_retained(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            rows=fixture(root)
            for row in rows:
                if not row["enabled"] and row["workload"]=="sustained" and row["driver"]=="direct":
                    row["result_packets"]+=1
            write_rows(root,rows)
            differences=v.load(root)["differences"]
            self.assertEqual(differences,[{"enabled":False,"workload":"sustained","field":"result_packets","protocol":8,"direct":9}])

if __name__=="__main__": unittest.main()

#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
from copy import deepcopy

spec=importlib.util.spec_from_file_location("v",Path(__file__).with_name("check-focused-calibration.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def command(arm,quick,n,cpu=100):
    return {"arm":arm,"quick":quick,"segments":n,"clean":True,"timer_floor_ns":[1]*16,
            "rows":[{"cpu_ns":cpu,"allocated_bytes":50,"setup_cpu_ns":30,"reset_cpu_ns":20,
                     "setup_allocated_bytes":10,"reset_allocated_bytes":5,
                     "setup_lookups":1,"reset_lookups":0,"state_id_delta":16,
                     "crafts":64 if quick else 8,"clicks":1 if quick else 8,
                     "lookups":320 if quick else 16,"crafted_stat_delta":64 if quick else 32} for _ in range(n)]}

def row(index):
    return {"workload":"ordinary","index":index,"first":index%2,"quality_pass":True,
            "arms":{str(a):{"commands":[command(a,False,4) for _ in range(4)],
                             "outer":{"cpu_ns":4000}} for a in (0,1)}}

class Tests(unittest.TestCase):
    def test_result_count(self):
        cmd=command(0,True,4)
        self.assertEqual(len(v.check_command(cmd,"sustained",0,4)),4)
        cmd["rows"][0]["lookups"]+=1
        with self.assertRaisesRegex(ValueError,"Wrong result take"):
            v.check_command(cmd,"sustained",0,4)

    def test_nested_estimates(self):
        r=row(0)
        r["arms"]["1"]["commands"][0]["rows"][0]["cpu_ns"]=200
        self.assertEqual([v.values(r,1,n) for n in v.SIZES],[200,500,1700])
        self.assertEqual(v.values(r,0),1600)

    def test_summary_and_rejection(self):
        rows=[row(i) for i in range(-8,12)]
        s=v.describe(rows)
        self.assertTrue(s["observable"])
        self.assertEqual(s["accepted"],12)
        self.assertEqual(s["cpu_ns_per_craft"],12.5)
        self.assertEqual(s["focused_share_percent"],40)
        self.assertEqual(s["drift"]["0"]["early_to_late_percent"],0)
        self.assertTrue(all(x["median_abs_percent"]==0 for x in s["sizes"].values()))
        for r in rows:
            if r["index"]>=0 and r["first"]==1: r["quality_pass"]=False
        self.assertFalse(v.describe(rows)["observable"])

    def test_crossed_orders(self):
        self.assertEqual([v.order(i)[0] for i in range(4)],["ordinary","sustained","sustained","ordinary"])

if __name__=="__main__": unittest.main()

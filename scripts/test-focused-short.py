#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("v",Path(__file__).with_name("check-focused-short.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
from focused_short_spec import command_count

class Tests(unittest.TestCase):
    def test_schedule(self):
        for b in range(4):
            self.assertEqual(set(v.classes(b)),set(v.MEASURED_COMMANDS))
        self.assertEqual(v.classes(0),v.classes(1)[::-1])
        self.assertEqual(v.classes(2),v.classes(3)[::-1])
        for w,c in v.MEASURED_COMMANDS.items():
            self.assertEqual(command_count(w,-1),4)
            self.assertEqual(command_count(w,0),c)
            self.assertEqual(command_count(w,15),c)

    def test_normalization(self):
        def arm(a):
            s={"cpu_ns":100 if a==0 else 90,"allocated_bytes":20 if a==0 else 10,
               "setup_cpu_ns":10,"reset_cpu_ns":5}
            return {"commands":[{"rows":[s]*4,"timer_floor_ns":[1]*16} for _ in range(64)],
                    "outer":{"cpu_ns":100000}}
        rows=[{"workload":"table4","index":i,"first":i%2,"quality_pass":True,
               "arms":{"0":arm(0),"1":arm(1)}} for i in range(16)]
        r=v.i.describe(rows,command_count=64)
        self.assertTrue(r["observable"])
        self.assertAlmostEqual(r["cpu_ns"]["median_percent"],-10)
        self.assertEqual(r["cpu_ns"]["off_per_craft"],25)
        self.assertEqual(r["cpu_ns"]["paired_delta_per_take"],-10)
        self.assertEqual(r["allocated_bytes"]["paired_delta_per_craft"],-2.5)
        self.assertAlmostEqual(r["sizes"]["16"]["median_percent"],-10)

    def test_preflight_requires_all_short_cells(self):
        b={"0":{"manifest":{"session":"a","inputs":{}},
                "summary":{w:{"observable":True,"environment":{"violations":0}} for w in v.MEASURED_COMMANDS}}}
        self.assertTrue(v.evaluate(b,{},True)["reference_observable"])
        b["0"]["summary"]["table1"]["observable"]=False
        self.assertFalse(v.evaluate(b,{},True)["reference_observable"])

if __name__=="__main__": unittest.main()

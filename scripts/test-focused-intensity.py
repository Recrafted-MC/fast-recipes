#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("v",Path(__file__).with_name("check-focused-intensity.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def fake_blocks():
    return {str(i):{"manifest":{"session":str(i),"inputs":{"mod":"same"}},
        "summary":{w:{"observable":True,"accepted":12,"environment":{"violations":0},
            "cpu_ns":{"median_percent":-9,"order_medians_percent":{"0":-8,"1":-10},"paired_delta_per_take":-100},
            "allocated_bytes":{"paired_delta_per_craft":-10}} for w in v.CELLS}} for i in range(4)}

class Tests(unittest.TestCase):
    def test_schedule(self):
        for b in range(4):
            self.assertEqual(set(v.classes(b)),set(v.CELLS))
            self.assertEqual(len(v.classes(b)),6)
        self.assertEqual(v.classes(0),v.classes(1)[::-1])
        self.assertEqual(v.classes(2),v.classes(3)[::-1])
    def test_counts(self):
        self.assertEqual(v.expected("table64",0)["lookups"],320)
        self.assertEqual(v.expected("table64",1)["lookups"],128)
        self.assertEqual(v.expected("planks64",1)["crafted_stat_delta"],256)
        self.assertEqual(v.expected("planks64",0)["lookups"],128)
        self.assertEqual(v.expected("table1",1)["result_packets"],1)
    def test_preflight_no_selection(self):
        b={"0":fake_blocks()["0"]}
        b["0"]["summary"]["table1"]["observable"]=False
        self.assertTrue(v.evaluate(b,{},True)["reference_observable"])
        self.assertEqual(v.evaluate(b,{},True)["cells"],{})
        b["0"]["summary"]["ordinary"]["environment"]["violations"]=1
        self.assertFalse(v.evaluate(b,{},True)["reference_observable"])
    def test_direction_and_partial(self):
        b=fake_blocks()
        self.assertTrue(v.evaluate(b,{})["cells"]["table64"]["repeatable_benefit_screen"])
        b["0"]["summary"]["table64"]["cpu_ns"]["median_percent"]=1
        self.assertFalse(v.evaluate(b,{})["cells"]["table64"]["repeatable_benefit_screen"])
        b["0"]["summary"]["table1"]["observable"]=False
        self.assertFalse(v.evaluate(b,{})["cells"]["table1"]["observable"])
    def test_duplicate(self):
        b=fake_blocks();b["1"]["manifest"]["session"]="0"
        self.assertFalse(v.evaluate(b,{})["valid"])

if __name__=="__main__": unittest.main()

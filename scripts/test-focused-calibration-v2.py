#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("v",Path(__file__).with_name("check-focused-calibration-v2.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

def blocks():
    return {str(i):{"base":{"manifest":{"session":str(i),"inputs":{"mod":"same"}}},
        "isolated":True,"observable":True,
        "results":{w:{"qualified":{"sizes":{str(n):{"median_percent":1,
            "median_abs_percent":4,"order_medians_percent":{"0":2,"1":-2}}
            for n in v.e.v.SIZES}}} for w in v.e.v.CLASSES}} for i in range(4)}

class Tests(unittest.TestCase):
    def test_valid_and_resolution(self):
        r=v.evaluate(blocks(),{})
        self.assertTrue(r["observable"])
        self.assertTrue(r["cells"]["ordinary"]["16"]["resolution_screen"])
        self.assertFalse(r["automatic_treatment"])

    def test_preflight_no_effect_selection(self):
        b={"0":blocks()["0"]}
        b["0"]["results"]["ordinary"]["qualified"]["sizes"]["16"]["median_abs_percent"]=99
        r=v.evaluate(b,{},True)
        self.assertTrue(r["observable"])
        self.assertEqual(r["cells"],{})
        b["0"]["observable"]=False
        self.assertFalse(v.evaluate(b,{},True)["observable"])

    def test_isolation_duplicate_and_missing(self):
        b=blocks();b["1"]["isolated"]=False
        self.assertFalse(v.evaluate(b,{})["observable"])
        b=blocks();b["1"]["base"]["manifest"]["session"]="0"
        self.assertFalse(v.evaluate(b,{})["valid"])
        b=blocks();del b["3"]
        self.assertFalse(v.evaluate(b,{})["valid"])

if __name__=="__main__": unittest.main()

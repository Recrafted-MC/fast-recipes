#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("screen",Path(__file__).with_name("batching-lifecycle-screen.py"))
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
class Tests(unittest.TestCase):
    def test_balanced(self):
        rows=[{"batch":i,"quality_pass":True,"candidate_first":bool(i%2)} for i in range(-2,8)]
        self.assertEqual([r["batch"] for r in s.select(rows)],[0,2,4,1,3,5])
        rows[2]["quality_pass"]=rows[4]["quality_pass"]=False
        with self.assertRaises(ValueError): s.select(rows)
    def test_matrix(self):
        self.assertEqual(len(s.matrix()["include"]),16)
        self.assertEqual(len(s.COUNTS),len(s.CELLS))
if __name__=="__main__": unittest.main()

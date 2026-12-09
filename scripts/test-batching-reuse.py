#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("screen",Path(__file__).with_name("batching-reuse-screen.py"))
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
fixture_spec=importlib.util.spec_from_file_location("fixture",Path(__file__).with_name("test-batching-confirmatory.py"))
fixture=importlib.util.module_from_spec(fixture_spec);fixture_spec.loader.exec_module(fixture)
class Tests(unittest.TestCase):
    def test_exact_enabled_counts_and_selector(self):
        for cell in s.CELLS:
            cfg=s.c.settings(cell)
            for phase in ("aa","ab"):
                row=fixture.sample_row(workload=cfg["workload"],registry=cfg["registry"])
                for i,arm in enumerate(("baseline","candidate")):
                    row[arm].update(batching=True,reuse_scope=phase=="ab" and i==1,
                        idle_scope=phase=="ab" and i==1 and cfg["workload"]!="ordinary",
                        recomputations=cfg["registry"]=="stock" and cfg["workload"]!="ordinary",
                        lookup_calls=s.COUNTS[cell][0]*cfg["transactions"],
                        result_updates=s.COUNTS[cell][1]*cfg["transactions"])
                s.validate_row(row,cell,phase,0)
                with self.assertRaisesRegex(ValueError,"Wrong reuse protocol"):
                    s.c.check_row(row,cfg,phase,0)
                row["candidate"]["reuse_scope"]=phase!="ab"
                with self.assertRaisesRegex(ValueError,"Wrong reuse selection"):
                    s.validate_row(row,cell,phase,0)
                row["candidate"]["reuse_scope"]=phase=="ab"
                row["candidate"]["idle_scope"]=not row["candidate"]["idle_scope"]
                with self.assertRaisesRegex(ValueError,"cleared idle-scope audit"):
                    s.validate_row(row,cell,phase,0)
                row["candidate"]["idle_scope"]=not row["candidate"]["idle_scope"]
                for arm in ("baseline","candidate"): row[arm]["result_updates"]+=1
                with self.assertRaisesRegex(ValueError,"established operation counts"):
                    s.validate_row(row,cell,phase,0)

    def test_balanced(self):
        rows=[{"batch":i,"quality_pass":True,"candidate_first":bool(i%2)} for i in range(-2,8)]
        self.assertEqual([r["batch"] for r in s.select(rows)],[0,2,4,1,3,5])
        rows[2]["quality_pass"]=rows[4]["quality_pass"]=False
        with self.assertRaises(ValueError): s.select(rows)
    def test_matrix(self):
        self.assertEqual(len(s.matrix()["include"]),16)
        self.assertEqual(len(s.COUNTS),len(s.CELLS))
if __name__=="__main__": unittest.main()

#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("v",Path(__file__).with_name("check-focused-environment.py"))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)

class Tests(unittest.TestCase):
    def test_raw_ticks(self):
        a={"ticks":{"cpu2":[10,0,20,50,10,0,0,0,2,0]}}
        b={"ticks":{"cpu2":[12,0,21,56,11,0,0,0,4,0]}}
        self.assertEqual(v.cpu_ticks(a,b,"cpu2")["busy_percent"],30)
        self.assertIsNone(v.cpu_ticks(a,a,"cpu2")["busy_percent"])
        b["ticks"]["cpu2"][4]=9
        self.assertIsNone(v.cpu_ticks(a,b,"cpu2")["busy_percent"])

    def test_audit_violation(self):
        meta={"cpu":3,"physical":[2,3],"workers":[0,1],"controller_pid":10}
        def task(name,aff): return {"name":name,"affinity":aff,"last_cpu":aff[0],"runtime_ns":10}
        snap={"controller":{"pid":10,"tasks":{"10":task("python",[0,1])}},
              "jvm":{"pid":20,"tasks":{"21":task("Server thread",[3]),"22":task("worker",[2])}}}
        violation={"kind":"jvm","tid":22,"name":"worker","affinity":[2],"allowed":[0,1]}
        env={"cpu":3,"physical":[2,3],"workers":[0,1],
             "raw_cpu":[{"monotonic_ns":i,"ticks":{"cpu2":[0,0,0,i,0,0,0,0]}} for i in (1,2)],
             "tasks_before":snap,"tasks_after":snap,"violations":{"before":[violation],"after":[violation]}}
        self.assertEqual(v.audit(env,meta,{"pid":20,"tid":21})["violations"]["before"],[violation])
        env["violations"]["after"]=[]
        with self.assertRaisesRegex(ValueError,"Affinity audit mismatch"):
            v.audit(env,meta,{"pid":20,"tid":21})

if __name__=="__main__": unittest.main()

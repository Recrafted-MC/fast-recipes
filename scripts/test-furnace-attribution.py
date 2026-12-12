import copy
import importlib.util
from pathlib import Path
import unittest
s=importlib.util.spec_from_file_location("v",Path(__file__).with_name("furnace-attribution-spec.py"))
v=importlib.util.module_from_spec(s);s.loader.exec_module(v)

def row(lead=0,workload="invalid",arm="stock-off"):
    start=99; elapsed=405+lead; end=start+elapsed
    c={"ticks_elapsed":elapsed,"start_game_time":start,"end_game_time":end,
       "sprint_requests":1,"sprint_requested_ticks":405,"sprint_request_game_time":start,
       "sprint_decisions":405,"first_sprint_game_time":start+lead,"last_sprint_game_time":end-1,
       "sprint_finishes":1,"sprint_finish_game_time":end}
    before=after="bedrock:2,coal:2,air:0,0,0,200,false"
    counts={"ticks":elapsed,"hinted":elapsed,"fallback":elapsed,"scans":elapsed}
    if workload=="empty":
        before=after="air:0,air:0,air:0,0,0,0,false"; counts={"ticks":elapsed}
    if workload=="lit-invalid":
        before="bedrock:2,coal:1,air:0,1580,0,200,true"
        after=f"bedrock:2,coal:1,air:0,{1580-elapsed},0,200,true"
    if arm=="stock-misses" and workload!="empty":
        counts["cached_miss"]=elapsed;counts["scans"]=0
    if arm=="lithium-off" and workload=="invalid":
        counts={k:1 for k in counts}
    for k in ("ticks","hinted","fallback","present","scans","cached_miss","cached_hit"):
        n=counts.get(k,0); c.update({k:96*n,k+"_min":n,k+"_max":n})
    return {"workload":workload,"counts":c,
        "before":{"game_time":start,"frozen_idle":True,"states":{before:96}},
        "after":{"game_time":end,"frozen_idle":True,"states":{after:96}}}

class Tests(unittest.TestCase):
    def test_boundaries(self):
        for lead in (0,1):
            for arm in v.ARMS:
                for w in ("empty","invalid","lit-invalid"):
                    r=row(lead,w,arm); self.assertEqual(v.check_window(r,arm)["scheduled"],96*(405+lead))
    def test_recovered_empty_shape(self):
        r=row(1,"empty")
        self.assertEqual(v.check_window(r,"stock-off")["executed"],38976)
        self.assertEqual(v.check_window(r,"stock-off")["leading_ticks"],1)
    def test_reject_bad_boundary(self):
        for k,value in (("sprint_decisions",404),("sprint_requests",2),("sprint_finishes",0),
                        ("sprint_finish_game_time",504),("first_sprint_game_time",101),
                        ("last_sprint_game_time",503),("ticks_elapsed",405)):
            r=row(1);r["counts"][k]=value
            with self.subTest(k=k), self.assertRaises(ValueError): v.check_window(r,"stock-off")
        r=row(2)
        with self.assertRaises(ValueError): v.check_window(r,"stock-off")
        r=row(1);r["after"]["frozen_idle"]=False
        with self.assertRaises(ValueError): v.check_window(r,"stock-off")
        r=row(1);r["counts"]["ticks"]=38880;r["counts"]["ticks_min"]=405
        with self.assertRaises(ValueError): v.check_window(r,"stock-off")
    def test_conservation(self):
        r=row();r["counts"]["scans"]-=1
        with self.assertRaises(ValueError): v.check_window(r,"stock-off")
    def test_burn_delta(self):
        r=row(1,"lit-invalid");r["after"]["states"]={"bedrock:2,coal:1,air:0,1175,0,200,true":96}
        with self.assertRaises(ValueError): v.check_window(r,"stock-off")
if __name__=="__main__": unittest.main()

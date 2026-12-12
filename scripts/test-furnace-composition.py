import importlib.util
from pathlib import Path
import unittest
s=importlib.util.spec_from_file_location("v",Path(__file__).with_name("furnace-composition-spec.py"))
v=importlib.util.module_from_spec(s);s.loader.exec_module(v)

def row(case,i,arm):
    initial,seq=v.CASES[case]
    old,oldn=(initial,2) if i==0 else seq[(i-1)%2]
    name,n=seq[i%2]
    h=0 if case=="same-item" else 1
    f=0 if case=="same-item" or (case=="mixed-alternation" and name=="sand") else 1
    present=h if name in v.VALID else 0
    miss=f if arm.endswith("misses") and name not in v.VALID else 0
    c={"mode":"input-setItem","start_game_time":100,"end_game_time":100,"ticks_elapsed":0,
       "sprint_requests":0,"sprint_decisions":0,"sprint_finishes":0}
    for key,x in dict(mutations=1,hinted=h,fallback=f,present=present,scans=f-miss,cached_miss=miss,cached_hit=0).items():
        c.update({key:x*96,key+"_min":x,key+"_max":x})
    def snap(item,count):
        return {"game_time":100,"frozen_idle":True,"states":{f"{item}:{count},air:0,air:0,0,0,200,false":96}}
    return {"case":case,"round":i,"item":name,"amount":n,"before":snap(old,oldn),"after":snap(name,n),"counts":c}
class Tests(unittest.TestCase):
    def test_all_cases(self):
        self.assertEqual(len(v.schedule()),32)
        for arm in v.ARMS:
            for case,i,_,_ in v.schedule():
                self.assertEqual(v.check_mutation(row(case,i,arm),arm)["mutations"],96)
    def test_same_item(self):
        self.assertEqual(v.check_mutation(row("same-item",0,"stock-off"),"stock-off")["hinted"],0)
    def test_valid_transition(self):
        self.assertEqual(v.check_mutation(row("valid-alternation",0,"stock-misses"),"stock-misses")["scans"],96)
    def test_mixed_retains_hint(self):
        self.assertEqual(v.check_mutation(row("mixed-alternation",1,"lithium-misses"),"lithium-misses")["hint_success"],96)
    def test_cold_miss_allowed(self):
        r=row("invalid-alternation",0,"stock-misses");c=r["counts"]
        c.update(scans=1,scans_min=0,scans_max=1,cached_miss=95,cached_miss_min=0,cached_miss_max=1)
        self.assertEqual(v.check_mutation(r,"stock-misses")["scans"],1)
    def test_wrong_boundary(self):
        r=row("valid-alternation",0,"stock-off");r["after"]["game_time"]=101
        with self.assertRaises(ValueError):v.check_mutation(r,"stock-off")
    def test_wrong_count(self):
        r=row("invalid-alternation",0,"stock-misses");r["counts"]["cached_miss"]=0
        with self.assertRaises(ValueError):v.check_mutation(r,"stock-misses")
    def test_wrong_input(self):
        r=row("mixed-alternation",0,"stock-off");r["after"]["states"]={"sand:2,air:0,air:0,0,0,200,false":96}
        with self.assertRaises(ValueError):v.check_mutation(r,"stock-off")
if __name__=="__main__":unittest.main()

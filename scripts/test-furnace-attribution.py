import importlib.util
from pathlib import Path
import unittest
s=importlib.util.spec_from_file_location("v",Path(__file__).with_name("furnace-attribution-spec.py"))
v=importlib.util.module_from_spec(s);s.loader.exec_module(v)
class Tests(unittest.TestCase):
    def test_invalid(self):
        c={"ticks_elapsed":405}
        for k in ("ticks","hinted","fallback","present","scans","cached_miss","cached_hit"):
            n=405 if k in ("ticks","hinted","fallback","scans") else 0
            c.update({k:96*n,k+"_min":n,k+"_max":n})
        r={"workload":"invalid","counts":c,"before":{"game_time":10,"states":{"bedrock:2,coal:2,air:0,0,0,200,false":96}},"after":{"game_time":415,"states":{"bedrock:2,coal:2,air:0,0,0,200,false":96}}}
        self.assertEqual(v.check_window(r,"stock-off")["fallback"],38880)
        c["scans"]-=1
        with self.assertRaises(ValueError): v.check_window(r,"stock-off")
if __name__=="__main__": unittest.main()

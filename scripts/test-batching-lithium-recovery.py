#!/usr/bin/env python3
import importlib.util
import json
import re
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("recover-batching-lithium.py"))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)

class Tests(unittest.TestCase):
    def test_archived_log_provenance(self):
        records = {}
        for path in (Path(__file__).resolve().parents[1]/"docs/research/evidence").glob("r007-lithium-source-logs-*.json"):
            for key, record in json.loads(path.read_text()).items():
                self.assertNotIn(key, records)
                records[key] = record
        self.assertEqual(len(records), 24)
        self.assertEqual({(x["cell"],x["block"]) for x in records.values()},
                         {(cell,block) for cell in r.s.CELLS for block in range(r.s.BLOCKS)})
        for record in records.values():
            cell,block = record["cell"],record["block"]
            job = {"id":record["job_id"],"name":f"paired ({cell}, {block})",
                   "conclusion":"failure","steps":[{"name":r.STEP,"conclusion":"failure"}]}
            artifact = {"id":record["artifact_id"],"name":f"batching-lithium-{cell}-{block}",
                        "digest":record["artifact_digest"]}
            sessions = re.findall(r"; console: [^\n]*/sessions/([^/\s]+)/console\.log",record["excerpt"])
            self.assertEqual(len(set(sessions)),2)
            r.provenance(record,job,artifact,cell,block,sessions)
            with self.assertRaises(ValueError):
                r.provenance(record,job,artifact,cell,block,["wrong",sessions[0]])
            with self.assertRaises(ValueError):
                r.provenance({**record,"excerpt":record["excerpt"].replace(r.ERROR,"Other error")},
                             job,artifact,cell,block,sessions)
            with self.assertRaises(ValueError):
                r.provenance(record,job,{**artifact,"digest":"sha256:"+"0"*64},cell,block,sessions)
            with self.assertRaises(ValueError):
                r.provenance(record,{**job,"conclusion":"success"},artifact,cell,block,sessions)

if __name__ == "__main__":
    unittest.main()

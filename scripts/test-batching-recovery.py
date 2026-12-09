#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import json
import unittest

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("recover-batching-confirmatory.py"))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class Tests(unittest.TestCase):
    def test_archived_connector_provenance(self):
        directory = Path(__file__).resolve().parents[1] / "docs/research/evidence"
        jobs, artifact_ids, cells = set(), set(), {}
        for path in directory.glob("r007-v2-*-logs-*.json"):
            for key, record in json.loads(path.read_text()).items():
                job_id = record["job_id"]
                cell, block, gate = record["cell"], record["block"], record["gate"]
                self.assertEqual(key, str(job_id))
                self.assertNotIn(job_id, jobs)
                self.assertNotIn(record["artifact_id"], artifact_ids)
                jobs.add(job_id)
                artifact_ids.add(record["artifact_id"])
                cells.setdefault(cell, set()).add(block)
                manifest = {"cell": cell, "block": block, "session": record["session"]}
                artifact = {"id": record["artifact_id"],
                            "name": f"batching-confirmatory-ab-{cell}-{block}"}
                job = {"id": job_id, "name": f"ab ({cell}, {block}, {gate}) / measure",
                       "conclusion": "failure",
                       "steps": [{"name": "Run fixed confirmatory JVM", "conclusion": "failure"}]}
                evidence = r.connector_log(job, artifact, gate, manifest)
                self.assertEqual(evidence["job_id"], job_id)
                self.assertEqual(evidence["artifact_id"], artifact["id"])
                self.assertEqual(evidence["log_source"], "github_connector_decoded_job_log")
                self.assertNotIn("job_log_sha256", evidence)
                self.assertEqual(len(evidence["log_excerpt_sha256"]), 64)
                with self.assertRaisesRegex(ValueError, "identity mismatch"):
                    r.connector_log(job, artifact, "0" * 64, manifest)
                with self.assertRaisesRegex(ValueError, "identity mismatch"):
                    r.connector_log(job, {**artifact, "id": 0}, gate, manifest)
        for cell in ("vanilla-mixed-stock", "vanilla-remainders-stock", "vanilla-table9-stock",
                     "same-slots-mixed-stock"):
            self.assertEqual(cells.get(cell), set(range(12)))
        self.assertEqual(len(jobs), 48)

    def test_exact_failure_provenance(self):
        gate = "a" * 64
        manifest = {"cell": "vanilla-mixed-stock", "block": 0, "session": "recipe-baseline-example"}
        name = "batching-confirmatory-ab-vanilla-mixed-stock-0"
        artifact = {"id": 123, "name": name}
        job = {"id": 456, "name": f"ab (vanilla-mixed-stock, 0, {gate}) / measure",
               "conclusion": "failure", "steps": [{"name": "Run fixed confirmatory JVM", "conclusion": "failure"}]}
        log = "\n".join(["GATE: " + gate, "PHASE: ab", "CELL: vanilla-mixed-stock", "BLOCK: 0",
                         "Results: recipe-baseline-example", "Traceback (most recent call last)",
                         "in main", "require_marker=False", "in collect", "in check_row", r.ERROR,
                         f"Artifact {name} has been successfully uploaded! Artifact ID 123"])
        self.assertEqual(r.matching_failure(log, job, artifact, gate, manifest)["job_id"], 456)
        for missing in (r.ERROR, gate, "Artifact ID 123", "recipe-baseline-example"):
            with self.assertRaises(ValueError):
                r.matching_failure(log.replace(missing, ""), job, artifact, gate, manifest)
        job["steps"].append({"name": "other failure", "conclusion": "failure"})
        with self.assertRaises(ValueError):
            r.matching_failure(log, job, artifact, gate, manifest)


if __name__ == "__main__":
    unittest.main()

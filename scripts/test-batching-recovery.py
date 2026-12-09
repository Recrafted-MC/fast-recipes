#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("recover-batching-confirmatory.py"))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class Tests(unittest.TestCase):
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

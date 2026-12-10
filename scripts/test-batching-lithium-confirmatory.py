#!/usr/bin/env python3
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

q = load("qualification", "batching-lithium-confirmatory.py")
fixture = load("fixture", "test-batching-confirmatory.py")
q.configure()
c = q.c
s = q.s


def write(path, data):
    path.write_text(json.dumps(data))


def make_archive(root, cell, phase, block):
    spec = c.settings(cell)
    session = "session-a"
    result = root/"results"/session
    result.mkdir(parents=True)
    hosted = root/"results"/"hosted"
    hosted.mkdir()
    console = root/"run"/"smoke-install"/"sessions"/session/"console.log"
    console.parent.mkdir(parents=True)
    console.write_text("- lithium 0.26.6+mc26.3\n")
    meta = {"dataset": spec["dataset"], "paired_workload": spec["workload"],
            "packet_only_batching": False, "paired_batching": "off" if phase=="aa" else "on",
            "paired_window_transactions": spec["transactions"], "warmup": spec["warmup_pairs"],
            "trials": 32, "lookup": "off", "cache_entries": 16, "paired_transactions": "adaptive-hashed",
            "paired_inventory_tracking": True, "trace_workload": False, "batch_crafting": False,
            "mixed_shift_count": 64, "isolated_benchmark_world": True, "table_menu": False,
            "profiled": False, "natural_gc": False, "isolated_transactions": False,
            "datapack_sha256": "fixture" if spec["dataset"]=="same-slots" else None,
            "fabric_fixture_recipe_sha256": None, "jar_sha256": "jar", "jvm_args": [],
            "mc_lab": "tool", "seed": 1, "extra_mods": {"lookup-probe.jar": "probe",
            "lithium.jar": s.LITHIUM_SHA256, "fabric-api.jar": s.FABRIC_API_SHA256},
            "quiet_core_gate": {"quiet": True, "consecutive_quiet_samples": 10,
              "max_busy_percent": 10, "max_cpu_pressure_some_avg10": 5, "siblings": [1,3], "cpu": 3},
            "transaction_quality_cpu": 3, "observed_transaction_affinity": {"server_thread":[3],"jvm_leader":[0,2]}}
    write(result/"run.json", meta)
    rows = []
    capability = False
    for batch in range(-spec["warmup_pairs"], 32):
        row = fixture.sample_row(batch, phase, spec["workload"])
        row["candidate_first"] = (batch%2==0)==c.INITIAL[block]
        for arm in ("candidate","baseline") if row["candidate_first"] else ("baseline","candidate"):
            enabled = phase=="ab" and arm=="candidate"
            capability = capability or enabled
            counts = (s.STOCK if enabled else s.OFF)[spec["workload"]]
            row[arm].update(recomputations=capability, lookup_calls=counts[0]*spec["transactions"],
                            result_updates=counts[1]*spec["transactions"])
        rows.append(row)
    (result/"windows.jsonl").write_text("\n".join(json.dumps(row) for row in rows))
    audit = {"production_lookup_absent":True,"arms":[{"arm":i,"mode":"adaptive-hashed","capacity":16,
             "lookup_present":True,"hashed_storage":True,"lookup_identity":i+10} for i in range(2)]}
    write(result/"arm-audit.json", {"after_warmup":audit,"after_measurement":audit})
    world = {"world":c.WORLD,"player":c.SURVIVAL}
    write(result/"world-isolation.json", {"before":world,"after":world})
    for end in ("before","after"):
        write(hosted/f"cgroup-{end}.json", {"cgroup":"/test","nr_throttled":0})
    (hosted/"confirmatory-inputs.txt").write_text("fixed inputs")
    return console, hosted/"confirmatory-complete.json"


class Tests(unittest.TestCase):
    def test_protocol_and_schedule(self):
        self.assertEqual(tuple(c.CELLS), q.TARGETS)
        self.assertEqual(len(c.matrix()["include"]),24)
        self.assertEqual(len(c.validation_matrix()["include"]),2)
        self.assertEqual(c.PROTOCOL,q.PROTOCOL)
        self.assertEqual((c.TRIALS,c.SELECTED_PER_ORDER,c.BLOCKS),(32,8,12))
        self.assertEqual((c.interval(list(range(12)))["lower_rank"],c.interval(list(range(12)))["upper_rank"]),(3,10))

    def test_full_record_and_archive_revalidation(self):
        for cell in q.TARGETS:
            for phase in ("aa","ab"):
                with self.subTest(cell=cell,phase=phase), tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp)
                    console, marker=make_archive(root,cell,phase,1)
                    gate="" if phase=="aa" else "a"*64
                    result=q.collect(root/"results",cell,phase,1,gate,False)
                    self.assertEqual(len(result["selected_batches"]),16)
                    self.assertEqual(result["accepted_pairs"],32)
                    self.assertEqual(result["manifest"]["protocol"],q.PROTOCOL)
                    write(marker,result["manifest"])
                    self.assertEqual(q.collect(root,cell,phase,1,gate),result)
                    console.write_text("- lithium 0.26.6+mc26.3\nchanged\n")
                    with self.assertRaisesRegex(ValueError,"completion marker"):
                        q.collect(root,cell,phase,1,gate)
                    console.write_text("no Lithium")
                    with self.assertRaisesRegex(ValueError,"not confirmed"):
                        q.collect(root,cell,phase,1,gate,False)

if __name__=="__main__":
    unittest.main()

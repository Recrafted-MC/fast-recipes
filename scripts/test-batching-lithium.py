#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("screen",Path(__file__).with_name("batching-lithium-screen.py"))
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
fixture_spec=importlib.util.spec_from_file_location("fixture",Path(__file__).with_name("test-batching-confirmatory.py"))
fixture=importlib.util.module_from_spec(fixture_spec);fixture_spec.loader.exec_module(fixture)
class Tests(unittest.TestCase):
    def test_session_console_layouts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            results=root/"results"
            results.mkdir()
            console=root/"run"/"smoke-install"/"sessions"/"session-a"/"console.log"
            console.parent.mkdir(parents=True)
            console.write_text("Lithium")
            self.assertEqual(s.session_console(results,"session-a"),console)
            self.assertEqual(s.session_console(root,"session-a"),console)
            with self.assertRaisesRegex(ValueError,"Missing or duplicate"):
                s.session_console(results,"missing")
            duplicate=results/"session-a"/"console.log"
            duplicate.parent.mkdir()
            duplicate.write_text("duplicate")
            for layout in (root,results):
                with self.assertRaisesRegex(ValueError,"Missing or duplicate"):
                    s.session_console(layout,"session-a")
    def test_matrix(self):
        self.assertEqual(len(s.CELLS),12)
        self.assertEqual(len(s.matrix()["include"]),24)
    def test_counts(self):
        for cell in s.CELLS:
            cfg=s.c.settings(cell)
            for phase in ("aa","ab"):
                row=fixture.sample_row(phase=phase,workload=cfg["workload"],registry=cfg["registry"])
                for arm in ("baseline","candidate"):
                    counts=s.OFF if phase=="aa" or arm=="baseline" else s.STOCK if cfg["registry"]=="stock" else s.PACKET
                    lookup,packets=counts[cfg["workload"]]
                    row[arm].update(lookup_calls=lookup*cfg["transactions"],result_updates=packets*cfg["transactions"])
                s.validate_row(row,cell,phase,0)
                for arm in ("baseline","candidate"): row[arm]["lookup_calls"]+=1
                with self.assertRaisesRegex(ValueError,"Standalone count difference"):
                    s.validate_row(row,cell,phase,0)
    def test_mods(self):
        meta={"extra_mods":{"lookup-probe.jar":"a"*64,"lithium.jar":s.LITHIUM_SHA256,"fabric-api.jar":s.FABRIC_API_SHA256}}
        s.check_mods(meta,"[main/INFO]: Loading 52 mods:\n\t- lithium 0.26.6+mc26.3\n")
        with self.assertRaisesRegex(ValueError,"not confirmed"):
            s.check_mods(meta,"[main/INFO]: Loading 51 mods")
        meta["extra_mods"]["lithium.jar"]="b"*64
        with self.assertRaisesRegex(ValueError,"pinned composition"):
            s.check_mods(meta,"- lithium 0.26.6")
    def test_incomplete_report_preserves_cell_errors(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            report=s.aggregate(Path(root))
        self.assertFalse(report["screen_complete"])
        self.assertEqual(len(report["cells"]),12)
        self.assertTrue(all(r["status"]=="incomplete" and len(r["errors"])==2 for r in report["cells"].values()))
    def test_selection(self):
        rows=[{"batch":i,"quality_pass":True,"candidate_first":bool(i%2)} for i in range(-2,8)]
        self.assertEqual([r["batch"] for r in s.select(rows)],[0,2,4,1,3,5])
        rows[2]["quality_pass"]=rows[4]["quality_pass"]=False
        with self.assertRaises(ValueError): s.select(rows)
if __name__=="__main__": unittest.main()

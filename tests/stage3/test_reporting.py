import csv
from pathlib import Path
import tempfile
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
import profile_reporting as r

S=Path("stage3_results/session02")


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native= r.model(S/"native","native") if os.environ.get("MRUBYC_ARCHIVE_TESTS")=="1" else None
        cls.legacy=r.model(Path("studio/tests/fixtures/five_task_run_01.txt"),"uart")

    @archive
    def test_replacement(self):
        d=self.native["analysis"]
        self.assertEqual([d[k] for k in ("attempted","failed","replaced","completed")],[3,1,1,2])
        self.assertIn("FATAL_LOG",r.encoded(d))

    @archive
    def test_gate(self):
        for s in [r.terminal(self.native),r.page(self.native),r.markdown(self.native),r.csvs(self.native)["decisions.csv"]]:
            for term in ("RUNTIME_DRIFT","QUALIFIED","PROHIBITED","Synthetic clock"):
                self.assertIn(term,s)

    @archive
    def test_timing(self):
        self.assertFalse(next(s for s in self.native["analysis"]["series"] if s["metric"]=="app.cycles")["eligible"])

    def test_stale(self):
        p=self.legacy["manifest"]
        for k in ("heads","analysis","implementation","schema","review","evidence","report"):
            with self.subTest(k=k),self.assertRaises(ValueError):
                r.check_pin(dict(p,**{k:"stale"}),p)

    def test_missing(self):
        with self.assertRaises(ValueError):
            r.inputs(Path("missing"),"native")

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            r.inputs(S/"native","native",Path("review"))

    def test_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"new"
            f=r.package(self.legacy)
            r.publish(path,f)
            r.publish(path,f,True)
            with self.assertRaises(FileExistsError):
                r.publish(path,f)
            (path/"summary.txt").write_text("stale")
            with self.assertRaises(ValueError):
                r.publish(path,f,True)

    def test_escaping(self):
        d=dict(self.legacy,sections=[])
        text='=6,"é|例"\n<script>alert(1)</script>'
        r.table(d,"example","Example","Name",[[text]])
        self.assertNotIn("<script>",r.page(d))
        self.assertIn("&lt;script&gt;",r.markdown(d))
        parsed=list(csv.reader(r.io.StringIO(r.csvs(d)["example.csv"])))
        self.assertEqual(parsed[1][-1],"'"+text)

    def test_no_private_data(self):
        for data in [self.legacy] + ([self.native] if self.native else []):
            for v in r.package(data).values():
                for s in ("/home/","/tmp/","registered_tcb","last_vm_argument","<script"):
                    self.assertNotIn(s,v)

    def test_legacy(self):
        self.assertEqual(self.legacy["analysis"][0]["comparison"],"PROHIBITED")
        self.assertIn("duplicates",r.terminal(self.legacy))
        self.assertIn("opcode_distribution.csv",r.csvs(self.legacy))

    def test_deterministic(self):
        self.assertEqual(r.package(self.legacy),r.package(r.model(Path("studio/tests/fixtures/five_task_run_01.txt"),"uart")))

    def test_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"file"
            p.write_text("")
            before=r.model(p,"uart")
            p.write_text("========== TASK PERFORMANCE REPORT ==========\n")
            after=r.model(p,"uart")
            self.assertNotEqual(before["manifest"],after["manifest"])
            self.assertIn("incomplete",r.terminal(after))

    @archive
    def test_failure(self):
        d=r.model(S/"retry","failure")
        self.assertIn("MISSING_END",r.page(d))
        self.assertNotIn("comparisons.csv",r.csvs(d))

    def test_missing_measurement(self):
        self.assertEqual(r.show(None),"Unavailable")
        self.assertEqual(r.show(r.stats.change(0,1,"alloc.new")["percent"]),"ZERO_BASELINE")

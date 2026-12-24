from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
from unittest.mock import patch
import profile_pipeline as p
from profile_pipeline import fp, pc, ex
from example import manifest

BASE = "stage2_results/s2_mvp01/s2.6/boundary/"


@archive
class Adapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = dict(bundle=BASE+"target/summary",audit=BASE+"target.json",mask=127,service="U")
        cls.ref = ex.binding("historical",cls.src)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.ledger = self.root/"ledger"
        self.ledger.mkdir()
        spec = dict(manifest(), origin="historical", baseline=self.ref, candidate=self.ref,
                    workload=dict(name="five", parameters={},sha256=self.ref["expected"]["build"]["workload"]))
        ex.journal(self.root,"repeat",dict(action="create",manifest=spec))
        self.head = ex.journal(self.root,"repeat",dict(action="prepare"))["head"]
        self.log = b"offline unit test only"
        self.record = dict(board="NUCLEO-F401RE",elf=self.ref["expected"]["build"]["elf"],
                           log_sha256=fp.digest(self.log),program_verify="PASS",fixture=True)

    def reserve(self):
        return pc.reserve(ex.local(self.src["bundle"]),self.ledger,self.record,self.log)

    def join(self, path):
        return p.associate(self.root,"repeat",head=self.head,existing=path,log=self.log)

    def test_reservation_before_association(self):
        path = self.reserve()
        self.assertEqual(self.join(path)["attempts"][0]["session"],path.name)
        with self.assertRaises(ValueError):
            self.join(path)

    def test_new(self):
        state = p.associate(self.root,"repeat",head=self.head,ledger=self.ledger,
                            record=self.record,log=self.log)
        self.assertEqual(state["phase"],"active")

    def test_competing_associations(self):
        path = self.reserve()
        def attempt(_):
            try:
                self.join(path)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(attempt,range(2))),1)

    def test_reject_consumed(self):
        path = self.reserve()
        (path/"attempt.raw").write_bytes(b"")
        with self.assertRaisesRegex(ValueError,"retired"):
            self.join(path)

    def test_record_and_request(self):
        path = self.reserve()
        with self.assertRaisesRegex(ValueError,"programming"):
            p.associate(self.root,"repeat",head=self.head,existing=path,log=b"wrong")
        (path/"request").write_bytes(b"a"*32+b"007fU\n")
        with self.assertRaisesRegex(ValueError,"request"):
            self.join(path)

    def test_policy_and_artifact(self):
        for key,val in (("mode","OFF"),("build",{}),("effective",[])):
            with self.assertRaises(ValueError):
                p.verify_target(dict(self.ref,expected=dict(self.ref["expected"],**{key:val})))
        for change in (dict(mask=11),dict(service="E"),dict(bundle=BASE+"target/minimal")):
            with self.assertRaises(ValueError):
                p.verify_target(dict(self.ref,source=dict(self.src,**change)))
        with patch.object(p,"load_image",return_value=b"wrong"), self.assertRaisesRegex(ValueError,"load"):
            p.verify_target(self.ref)

    def test_wrong_bytecode(self):
        with patch.object(fp,"ruby_inputs",return_value={}), self.assertRaises(ValueError):
            p.verify_target(self.ref)

    def test_missing_dependency(self):
        with patch.object(fp,"verify",side_effect=FileNotFoundError),self.assertRaises(FileNotFoundError):
            p.resolve(self.root,"repeat")

    def test_banner_replay_uses_original_path(self):
        path = self.reserve()
        raw = ("BUILD "+self.ref["ledger"]["recipe"]+"\n").encode()
        (path/"attempt.raw").write_bytes(raw)
        fp.dump(path/"failure.json",dict(raw_sha256=fp.digest(raw),error="missing END"))
        before = fp.tree(path)
        state = p.replay_target(self.root,"repeat",self.head,path,self.log,None)
        self.assertEqual(state["phase"],"paused")
        self.assertIn("missing END",state["attempts"][0]["reason"])
        self.assertEqual(before,fp.tree(path))
        (path/"attempt.raw").write_bytes(b"drift")
        with self.assertRaisesRegex(ValueError,"replay drift"):
            ex.journal(self.root,"repeat")

    def test_corrupt_elf(self):
        import shutil
        bundle = shutil.copytree(ex.local(self.src["bundle"]),self.root/"summary")
        with (bundle/"firmware.elf").open("ab") as out:
            out.write(b"corrupt")
        with self.assertRaises(ValueError):
            ex.binding("historical",dict(self.src,bundle=p.relative(bundle)))

    def test_record_drift(self):
        path = self.reserve()
        self.join(path)
        (path/"record.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"record drift"):
            ex.journal(self.root,"repeat")

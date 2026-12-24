import tempfile
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
from pathlib import Path

import profile_pipeline as p
from profile_pipeline import ex, fp, pc
from build_demo import specification


class Offline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name).resolve()
        self.ops = self.store/"operations"
        self.ops.mkdir()

    def create(self, kind="synthetic"):
        spec = p.example(self.store,"test",kind)
        ex.journal(self.store,"test",dict(action="create",manifest=spec))
        return ex.journal(self.store,"test",dict(action="prepare"))

    def test_slot(self):
        state = self.create()
        for arm in ex.ARMS:
            active = p.begin(self.store,"test",self.ops,state["head"])
            self.assertEqual(active["attempts"][-1]["arm"],arm)
            state = p.execute(self.store,"test",active)
        self.assertEqual(state["phase"],"completed")
        with self.assertRaises(ValueError):
            p.begin(self.store,"test",self.ops,state["head"])

    def test_malformed_resume(self):
        state = self.create()
        active = p.begin(self.store,"test",self.ops,state["head"],"import","a"*32)
        bad = p.execute(self.store,"test",active,b"M2 truncated")
        self.assertEqual(bad["phase"],"paused")
        ready = ex.journal(self.store,"test",dict(action="resume"))
        with self.assertRaisesRegex(ValueError,"retired"):
            p.begin(self.store,"test",self.ops,ready["head"],"import","a"*32)
        active = p.begin(self.store,"test",self.ops,ready["head"])
        result = p.execute(self.store,"test",active)
        self.assertEqual([a["status"] for a in result["attempts"]],["failed","successful"])
        self.assertEqual(result["completed"],1)

    @archive
    def test_replay(self):
        state = self.create("replay")
        for case in ("eight","eight_repeat"):
            active = p.begin(self.store,"test",self.ops,state["head"])
            state = p.execute(self.store,"test",active)
            self.assertEqual(state["attempts"][-1]["method"],"native-replay")
        self.assertEqual(state["phase"],"completed")

    @archive
    def test_original_failure_and_diagnostics(self):
        spec = specification()
        ref = spec["baseline"]
        info = dict(ref["ledger"],expected=dict(ref["expected"],session="f"*32))
        banner = ("BUILD "+info["recipe"]+"\n").encode()
        self.assertEqual(len(banner),72)
        for tail in (b"",b"REJECT DEBUG\n",b"OBS2\n"):
            with self.assertRaisesRegex(ValueError,"missing END"):
                pc.split(banner+tail,info)

    @archive
    def test_off_pair(self):
        base = "stage2_results/s2_mvp01/s2.6/boundary/target/pair-off"
        info = pc.describe(ex.local(base),0,"B")
        sid = "e"*32
        info["expected"]["session"] = sid
        raw = ("BUILD "+info["recipe"]+"\nPAIR "+sid+" 00000001 00000000 00000001\n").encode()
        session,meta = pc.split(raw,info)
        self.assertIsNone(session)
        self.assertIsNone(meta["m2_range"])

    def test_receipt_drift(self):
        active = p.begin(self.store,"test",self.ops,self.create()["head"])
        result = p.execute(self.store,"test",active)
        receipt = ex.local(result["attempts"][0]["capture"])/"receipt.json"
        receipt.write_text("{}")
        with self.assertRaisesRegex(ValueError,"receipt"):
            ex.journal(self.store,"test")

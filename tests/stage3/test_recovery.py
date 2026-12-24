from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import profile_pipeline as p
from profile_pipeline import ex, pc, fp


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name).resolve()
        self.ops = self.store/"operations"
        self.ops.mkdir()
        spec = p.example(self.store,"case","synthetic")
        ex.journal(self.store,"case",dict(action="create",manifest=spec))
        self.head = ex.journal(self.store,"case",dict(action="prepare"))["head"]

    def begin(self):
        state = p.begin(self.store,"case",self.ops,self.head)
        self.path = ex.local(state["attempts"][-1]["capture"])
        return state

    def recover(self):
        return p.recover(self.store,"case",self.ops)

    def test_orphan(self):
        with patch.object(pc,"reserve_offline",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            self.begin()
        result = self.recover()
        self.assertEqual(result["phase"],"paused")
        self.assertEqual(self.recover()["head"],result["head"])
        ready = ex.journal(self.store,"case",dict(action="resume"))
        with self.assertRaisesRegex(ValueError,"retired"):
            p.begin(self.store,"case",self.ops,ready["head"],"import",result["attempts"][0]["session"])

    def test_reserved_not_joined(self):
        with patch.object(pc,"verify_offline",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            self.begin()
        self.assertEqual(len(list((self.store/"ledger").iterdir())),1)
        self.assertEqual(self.recover()["attempts"][0]["status"],"interrupted")

    def test_before_issue(self):
        self.begin()
        self.assertEqual(self.recover()["phase"],"paused")
        self.assertFalse((self.path/"issued").exists())

    def test_after_issue(self):
        state = self.begin()
        with patch.object(p,"produce",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            p.execute(self.store,"case",state)
        with self.assertRaises(FileExistsError):
            p.execute(self.store,"case",state)
        with patch.object(p,"produce",side_effect=AssertionError):
            self.assertEqual(self.recover()["attempts"][0]["status"],"interrupted")

    def test_after_raw(self):
        state = self.begin()
        with patch.object(p,"complete",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            p.execute(self.store,"case",state)
        with patch.object(p,"produce",side_effect=AssertionError):
            result = self.recover()
            self.assertEqual(result["completed"],1)
            self.assertEqual(self.recover()["head"],result["head"])

    def test_after_receipt(self):
        state = self.begin()
        with patch.object(p,"settle",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            p.execute(self.store,"case",state)
        with patch.object(ex,"binding",side_effect=FileNotFoundError),self.assertRaises(FileNotFoundError):
            self.recover()
        self.assertFalse((self.path/"failure.json").exists())
        self.assertEqual(self.recover()["completed"],1)

    def test_dependency_loss(self):
        state = self.begin()
        with patch.object(ex,"binding",side_effect=FileNotFoundError):
            result = p.execute(self.store,"case",state)
            self.assertFalse(result["inputs_checked"])
            self.assertEqual(result["phase"],"paused")
            with self.assertRaises(FileNotFoundError):
                ex.journal(self.store,"case",dict(action="resume"))

    def test_failed_process_with_complete_prefix(self):
        state = self.begin()
        ref = state["manifest"]["baseline"]
        raw = p.produce(self.store,state["attempts"][0],ref,self.path)
        p.put(self.path/"issued",dict(active=state["head"]))
        p.put(self.path/"rejection",dict(status="failed",reason="nonzero exit"))
        p.put(self.path/"attempt.raw",raw)
        self.assertEqual(self.recover()["completed"],0)
        self.assertTrue((self.path/"failure.json").is_file())

    def test_conflicting_outcomes(self):
        state = self.begin()
        with patch.object(p,"settle",side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
            p.execute(self.store,"case",state)
        fp.dump(self.path/"failure.json",dict(status="failed"))
        with self.assertRaisesRegex(ValueError,"conflicting"):
            self.recover()

    def test_concurrent_run(self):
        with p.locked(self.store):
            result = subprocess.run([sys.executable,"-B","profile_pipeline.py",self.store,
                                     "case","run"],capture_output=True)
            self.assertEqual(result.returncode,2)
        self.assertFalse((self.store/"ledger").exists())
        state = self.begin()
        p.execute(self.store,"case",state)
        with self.assertRaisesRegex(ValueError,"head"):
            self.begin()

    def test_process_killed_before_link(self):
        code = """import os, sys, profile_pipeline as p
from pathlib import Path
store = Path(sys.argv[1])
state = p.begin(store,'case',store/'operations',sys.argv[2])
original = os.link
def crash(src,dst):
    if dst.name == 'attempt.raw':
        os._exit(77)
    original(src,dst)
os.link=crash
p.execute(store,'case',state)
"""
        self.assertEqual(subprocess.run([sys.executable,"-B","-c",code,self.store,self.head]).returncode,77)
        self.assertEqual(self.recover()["phase"],"paused")
        self.assertEqual(len(list(self.store.glob("ledger/*/.pending-*"))),1)

    def test_failure_ledger_corruption(self):
        self.begin()
        self.recover()
        (self.path/"failure.json").write_text("{}")
        state = ex.journal(self.store,"case")
        with self.assertRaisesRegex(ValueError,"failure mismatch"):
            p.verify_history(self.store,state)

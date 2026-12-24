import json
from pathlib import Path
import tempfile
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
from unittest.mock import patch

import profile_experiment as ex
from example import manifest, frame

SID = "a"*32
BASE = "stage2_results/s2_mvp01/s2.6/"


class Experiment(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def add(self, action, name="repeat", **args):
        return ex.journal(self.root, name, dict(action=action, **args))

    def create(self, name="repeat"):
        self.add("create", name, manifest=manifest(name))
        self.add("prepare", name)

    def start(self):
        self.create()
        self.add("start", session=SID, arm="baseline")

    def test_duplicate_id(self):
        self.create()
        before = list(self.root.iterdir())
        with self.assertRaises(ValueError):
            self.create()
        self.assertEqual(list(self.root.iterdir()), before)

    def test_schema_and_metadata(self):
        for change in (dict(id="../x"), dict(schema="experiment/2"), dict(runs=True),
                       dict(order="ABBA"), dict(hypothesis=" "), dict(origin="arm"),
                       dict(purpose=None), dict(unrecognized=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.add("create", manifest=dict(manifest(), **change))
        spec = manifest()
        del spec["candidate"]
        with self.assertRaises(ValueError):
            self.add("create", manifest=spec)
        self.assertFalse(list(self.root.iterdir()))

    def test_mismatch(self):
        for key in ("schema", "mode", "effective", "clock", "build"):
            spec = manifest()
            spec["baseline"]["expected"][key] = "other"
            with self.assertRaisesRegex(ValueError, "build identity"):
                self.add("create", manifest=spec)
        spec = manifest()
        spec["workload"]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "workload"):
            self.add("create", manifest=spec)

    def test_transitions(self):
        self.create()
        for action in ("archive", "resume", "prepare"):
            with self.assertRaises(ValueError):
                self.add(action)
        with self.assertRaises(ValueError):
            self.add("start", arm="candidate", session=SID)
        with self.assertRaises(ValueError):
            self.add("start", arm="baseline", session="0"*32)

    def test_interruption(self):
        self.start()
        self.assertEqual(ex.journal(self.root, "repeat")["phase"], "active")
        event = ex.finish(SID, "interrupted", b"partial", "host restart")
        ex.journal(self.root, "repeat", event)
        self.add("resume")
        with self.assertRaisesRegex(ValueError, "duplicate session"):
            self.add("start", arm="baseline", session=SID)
        self.add("start", arm="baseline", session="b"*32)
        with self.assertRaisesRegex(ValueError, "wrong active"):
            ex.journal(self.root, "repeat", event)
        ex.journal(self.root, "repeat", ex.finish("b"*32, "failed", b"", "no data"))
        result = self.add("archive")
        self.assertEqual([a["status"] for a in result["attempts"]], ["interrupted","failed"])
        self.assertEqual(result["completed"], 0)
        with self.assertRaises(ValueError):
            self.add("resume")

    def test_one_store_one_token(self):
        self.start()
        self.create("second")
        with self.assertRaisesRegex(ValueError, "duplicate session"):
            self.add("start", "second", arm="baseline", session=SID)

    def test_crash_publication(self):
        self.create()
        with patch("os.link", side_effect=OSError("simulated power loss")), self.assertRaises(OSError):
            self.add("start", session=SID, arm="baseline")
        state = ex.journal(self.root, "repeat")
        self.assertEqual(state["phase"], "prepared")
        self.assertEqual(len(state["pending_files"]), 1)
        self.add("start", session=SID, arm="baseline")
        self.assertTrue((self.root/state["pending_files"][0]).exists())

    def test_exclusive_link(self):
        import os
        dest = self.root/"old"
        dest.write_bytes(b"evidence")
        fd = os.open(self.root, os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        with self.assertRaises(FileExistsError):
            ex.publish(fd, dest, b"new")
        self.assertEqual(dest.read_bytes(), b"evidence")

    def test_corrupt_or_missing(self):
        self.start()
        paths = sorted(self.root.iterdir())
        paths[1].rename(self.root/"saved")
        with self.assertRaisesRegex(ValueError, "gap"):
            ex.journal(self.root,"repeat")
        (self.root/"saved").rename(paths[1])
        paths[1].write_bytes(paths[1].read_bytes().replace(b"prepare",b"archive"))
        with self.assertRaisesRegex(ValueError, "broken history"):
            ex.journal(self.root,"repeat")

    def test_head_and_inspection(self):
        self.start()
        a = ex.journal(self.root,"repeat")
        self.assertEqual(a, ex.journal(self.root,"repeat",head=a["head"]))
        with self.assertRaises(ValueError):
            ex.journal(self.root,"repeat",head="0"*64)
        sorted(self.root.iterdir())[-1].rename(self.root/"tail")
        with self.assertRaises(ValueError):
            ex.journal(self.root,"repeat",head=a["head"])

    def test_corrupt_frames(self):
        self.start()
        for raw in (frame("b"*32), frame(SID)[:-1], frame(SID).replace(b"normal",b"other")):
            with self.assertRaises(ValueError):
                ex.journal(self.root,"repeat",ex.finish(SID,"successful",raw))
        bad = ex.finish(SID,"failed",b"x","bad crc")
        with self.assertRaises(ValueError):
            ex.journal(self.root,"repeat",dict(bad,sha256="0"*64))
        ex.journal(self.root,"repeat",bad)

    def test_completed(self):
        self.start()
        for arm, sid in zip(ex.ARMS, (SID,"b"*32)):
            if arm == "candidate":
                self.add("start", session=sid, arm=arm)
            result = ex.journal(self.root,"repeat",ex.finish(sid,"successful",frame(sid)))
        self.assertEqual(result["phase"], "completed")
        self.assertTrue(all(a["eligibility"]=="blocked" for a in result["attempts"]))
        self.assertEqual(self.add("archive")["phase"], "archived")

    @archive
    def test_native_recorded(self):
        directory = BASE+"host-final/generated/P"
        spec = dict(manifest(), origin="native", purpose="Recorded native fixture replay",
                    hypothesis="Repeated frames decode", reproduce="Run test_native_recorded")
        for arm, case in zip(ex.ARMS, ("eight","eight_repeat")):
            spec[arm] = ex.binding("native", dict(directory=directory, case=case))
        spec["workload"] = dict(name="eight", parameters={},
                                sha256=spec["baseline"]["expected"]["build"]["workload"])
        self.add("create",manifest=spec)
        self.add("prepare")
        for arm in ex.ARMS:
            ref = spec[arm]
            sid = ref["request"][:32]
            self.add("start",session=sid,arm=arm)
            raw = (Path(directory)/(ref["source"]["case"]+".raw")).read_bytes()
            result = ex.journal(self.root,"repeat",ex.finish(sid,"successful",raw))
        self.assertEqual(result["phase"], "completed")

    @archive
    def test_target_reference(self):
        base = BASE+"boundary/"
        src = dict(bundle=base+"target/summary",audit=base+"target.json",mask=127,service="U")
        ref = ex.binding("historical",src)
        self.assertEqual(ref["load"],"9ff754a2be6d71515312c3aa56c54846a69e8932fb8e758764354960b4d4fe06")
        for change in (dict(mask=11),dict(service="X")):
            with self.assertRaises(ValueError):
                ex.binding("historical", dict(src, **change))
        with self.assertRaises(ValueError):
            ex.binding("historical",dict(src,audit=base+"missing.json"))

    def test_duplicate_json(self):
        path = self.root/"input"
        path.write_text('{"id":"x","id":"x"}')
        with self.assertRaises(ValueError):
            ex.read(path)

    def test_missing_dependency_during_failure(self):
        import shutil
        with tempfile.TemporaryDirectory(dir=".") as temp:
            dst = Path(temp)/"fixture.json"
            shutil.copyfile("prototypes/stage1/fixtures/v2/summary.json",dst)
            ref = ex.binding("synthetic",dict(fixture=str(dst.resolve().relative_to(ex.ROOT))))
            self.add("create",manifest=dict(manifest(),baseline=ref,candidate=ref))
            self.add("prepare")
            self.add("start",arm="baseline",session=SID)
            saved = dst.rename(dst.with_suffix(".saved"))
            with self.assertRaises(OSError):
                ex.journal(self.root,"repeat")
            result = ex.journal(self.root,"repeat",ex.finish(SID,"interrupted",b"prefix","missing build"))
            self.assertEqual(result["phase"],"paused")
            with self.assertRaises(OSError):
                self.add("resume")
            saved.rename(dst)
            self.assertEqual(ex.journal(self.root,"repeat")["attempts"][0]["raw_sha256"],
                             ex.fp.digest(b"prefix"))

    @archive
    def test_target_requires_reservation_and_refuses_success(self):
        base = BASE+"boundary/"
        src = dict(bundle=base+"target/summary", audit=base+"target.json",mask=127,service="U")
        ref = ex.binding("historical",src)
        spec = dict(manifest(),origin="historical",baseline=ref,candidate=ref,
                    workload=dict(name="five",parameters={},sha256=ref["expected"]["build"]["workload"]))
        self.add("create",manifest=spec)
        self.add("prepare")
        with self.assertRaises(ValueError):
            self.add("start",arm="baseline",session=SID)
        # Test only the join. No programming record or successful physical receipt.
        with tempfile.TemporaryDirectory(dir=".") as temp:
            path = Path(temp)/SID
            path.mkdir()
            key = str(path.resolve().relative_to(ex.ROOT))
            info = dict(ref["ledger"],expected=dict(ref["expected"],session=SID))
            (path/"plan.json").write_text(json.dumps(info))
            (path/"request").write_text(SID+"007fB\n")
            with self.assertRaisesRegex(ValueError,"ledger request"):
                self.add("start",arm="baseline",session=SID,ledger=key)
            (path/"request").write_text(SID+"007fU\n")
            self.add("start",arm="baseline",session=SID,ledger=key)
            with self.assertRaisesRegex(ValueError, "offline fixture"):
                ex.journal(self.root,"repeat",ex.finish(SID,"successful",frame(SID)))
            result = ex.journal(self.root,"repeat",ex.finish(SID,"interrupted",b"","join test"))
            self.assertFalse(result["inputs_checked"])

    def test_balanced_order(self):
        self.add("create",manifest=dict(manifest(),runs=2,order="ABBA"))
        self.add("prepare")
        for i,arm in enumerate(("baseline","candidate","candidate","baseline"),1):
            sid = str(i)*32
            self.add("start",arm=arm,session=sid)
            state = ex.journal(self.root,"repeat",ex.finish(sid,"successful",frame(sid)))
        self.assertEqual(state["phase"], "completed")

    def test_concurrent_start(self):
        from concurrent.futures import ThreadPoolExecutor
        self.create()
        self.create("second")
        def reserve(name):
            try:
                self.add("start",name,session=SID,arm="baseline")
                return True
            except ValueError as exc:
                self.assertEqual(str(exc),"duplicate session")
                return False
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(reserve, ("repeat","second"))),1)

    def test_admission_persists_rejected_raw(self):
        self.start()
        head = ex.journal(self.root,"repeat")["head"]
        raw = frame(SID)[:-6]
        result = ex.record_frame(self.root,"repeat",SID,raw,head=head)
        self.assertEqual(result["phase"],"paused")
        self.assertEqual(result["attempts"][0]["status"],"failed")
        self.assertEqual(result["attempts"][0]["raw_sha256"],ex.fp.digest(raw))
        with self.assertRaises(ValueError):
            ex.record_frame(self.root,"repeat",SID,frame(SID),head=head)

    def test_record_frame_success(self):
        self.start()
        head = ex.journal(self.root,"repeat")["head"]
        state = ex.record_frame(self.root,"repeat",SID,frame(SID),head=head)
        self.assertEqual(state["completed"],1)

    @archive
    def test_paired_control_bindings(self):
        base = BASE+"boundary/"
        refs = [ex.binding("historical",dict(bundle=base+"target/pair-"+mode,
                audit=base+"target.json",mask=mask,service="B"))
                for mode,mask in [("off",0),("summary",127)]]
        self.assertEqual([r["expected"]["mode"] for r in refs],["OFF","SUMMARY"])
        self.assertEqual(refs[0]["expected"]["build"]["workload"],refs[1]["expected"]["build"]["workload"])
        self.assertNotEqual(refs[0]["load"],refs[1]["load"])

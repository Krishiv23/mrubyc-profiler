"""Offline cross-dialect integration. Run with PYTHONPATH=.:prototypes/stage1:studio/src."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
import sys

from active_summary import active
from catalogue import CAT
from examples import FIXTURES
from report import rowkey, loads
from studio_bridge import aggregate, gate, legacy
from transport import encode, plan

from profile_capture import FROZEN as ELFS
STUDIO = Path("studio/tests/fixtures/five_task_run_01.txt")
KEY = ("app.cycles", 0, "run")


class Bridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        studio = str(Path(__file__).resolve().parents[2] / "studio/src")
        sys.path.insert(0, studio)
        cls.addClassCleanup(sys.path.remove, studio)

    @archive
    def test_archived_observations(self):
        FROZEN = json.loads(Path("stage0_results/s07_close01/c/registry.json").read_bytes())["references"]
        root = Path("stage0_results/s06_exec_4c5hZa/e/refs")
        counts = Counter()
        for i, tag in enumerate("CPPC"*5, 1):
            # Only the selected report. No recovery dumps, driver imports or target access.
            item = legacy((root / f"{i:02d}-{tag}" / "uart").read_bytes())
            self.assertEqual((item.dialect, item.origin, len(item.reports)), ("summary", "legacy", 1))
            name = "R0-" + tag
            self.assertEqual(item.reports[0]["labels"]["Total cycles"], FROZEN[name]["cycles_summary"]["mean"])
            counts[name] += 1
        b = legacy(Path("baseline_results/b0_official_10runs.txt").read_bytes())
        counts["B0"] = len(b.reports)
        self.assertEqual(counts, {n: ref["cycles_summary"]["n"] for n, ref in FROZEN.items()})
        self.assertEqual(gate(b, item, KEY)[0], "incompatible")
        print("Offline reference occurrences", dict(counts))

    def test_studio_models(self):
        from mrubyc_profiler_studio.comparison import compare_sessions
        original = legacy(STUDIO.read_bytes())
        self.assertEqual(len(original.reports), 4)
        for record in original.reports:
            self.assertEqual(record["model"].schema_version, 1)
            self.assertEqual(len(record["model"].tasks), 5)
            self.assertTrue(record["checks"])
            self.assertFalse(record["model"].diagnostics.errors)
            self.assertIn(("Fragmentation", "5 -> 15"), record["labels"])
        pair = [r["model"].to_dict() for r in original.reports[:2]]
        diff = compare_sessions(*pair)
        self.assertTrue(diff["compatibility"]["warnings"])
        self.assertEqual(diff["execution"][0]["delta"], 0)
        print("Studio checks per occurrence", [dict(Counter(c.status for c in r["checks"]))
                                              for r in original.reports])
        print("Comparison warnings", [w["code"] for w in diff["compatibility"]["warnings"]])

    def test_changed_label_preservation(self):
        new = STUDIO.read_bytes().replace(b"Execution share:", b"Tracked VM share:")
        new = new.replace(b"Fragmentation:", b"Used/Free block transitions:")
        parsed = legacy(new).reports[0]
        self.assertIsNone(parsed["model"].tasks[0].execution.execution_share_percent)
        self.assertIn(("Tracked VM share", "0.1%"), parsed["labels"])
        self.assertIn(("Used/Free block transitions", "5 -> 15"), parsed["labels"])

    def test_separate_dialects(self):
        obj = active()
        raw = encode(obj)
        expected = plan(obj)
        seen = set()
        capture = aggregate(raw, expected, seen, ELFS)
        for name in ELFS:
            forged = deepcopy(expected)
            forged["build"]["elf"] = name
            with self.assertRaisesRegex(ValueError, "sealed"):
                aggregate(raw, forged, set(), ELFS)
        self.assertEqual(capture.origin, "synthetic")
        with self.assertRaises(ValueError):
            legacy(raw)
        self.assertEqual(gate(capture, legacy(STUDIO.read_bytes()), KEY)[0], "incompatible")
        obj["session"] = "e"*32
        second = aggregate(encode(obj), plan(obj), seen, ELFS)
        self.assertEqual(gate(capture, second, KEY)[0], "qualified")
        del obj["extensions"]
        other = aggregate(encode(obj), plan(obj), set(), ELFS)
        self.assertEqual(other.origin, "unverified")
        self.assertEqual(gate(capture, other, KEY)[0], "incompatible")

    def test_eight_active(self):
        obj = active()
        raw = encode(obj)
        imported = aggregate(raw, plan(obj), set(), ELFS).reports[0]
        self.assertEqual(imported, obj)
        values = {rowkey(r):r["value"] for r in imported["records"]}
        self.assertEqual(len(values), 188)
        self.assertEqual({x[0] for x in values}, {k for k,v in CAT.items() if v["phase"] == "mvp"})
        expected = {"app.cycles": 410, "vm.dispatches":40, "vm.changes":39, "vm.unmatched":0,
                    "sched.idle":11, "alloc.peak":72, "alloc.requested":63, "alloc.new":2,
                    "alloc.freed":1, "alloc.resizes":2, "alloc.errors":0, "alloc.failures":0}
        for key, value in expected.items():
            self.assertEqual(values[key, 0, "run"], value)
        for point, live, used in [("open",20,28), ("close",52,64)]:
            free = 30376 - used - 4
            for key, value in dict(live=live, occupied=used, free=free, largest=free, holes=1,
                                   edges=2, fragment=0, pressure=used*1000000//30376).items():
                self.assertEqual(values["heap."+key,0,point], value)
        for i in range(8):
            task = dict(calls=5,cycles=24,completed=1,exceptions=0,ready=222+20*i,running=32,
                        waiting=84-10*i,suspended=0,dormant=72-10*i,ready_n=4,ready_max=73,
                        wake_n=1,wake_max=2+10*i,censored=1,late_ticks=3,yields=1,
                        preempt=1,slice=1,response_n=3,response_max=3)
            for k,v in task.items():
                self.assertEqual(values["task."+k,i+1,"run"], v, k)
        print("Eight active subjects,", len(values), "checked values,", len(raw), "wire bytes")

    def test_current_framing(self):
        # The preserved 28-test run covered minimal. Challenge framing of the larger active variant.
        obj = active()
        frame = encode(obj)
        seen = set()
        for i, byte in enumerate(frame):
            if byte == 10 and i != len(frame)-1:
                with self.assertRaises(ValueError):
                    aggregate(frame[:i+1], plan(obj), seen, ELFS)
        self.assertFalse(seen)
        with self.assertRaisesRegex(ValueError, "version"):
            aggregate(frame.replace(b"M2 ",b"M3 ",1), plan(obj), seen, ELFS)
        for path in (FIXTURES/"v2").glob("*.m2"):
            item = loads(path.with_suffix(".json").read_bytes())
            view = aggregate(path.read_bytes(), plan(item), seen, ELFS)
            self.assertEqual(view.origin, "synthetic")
            self.assertEqual(view.reports[0], item)
        self.assertEqual(len(seen), 4)

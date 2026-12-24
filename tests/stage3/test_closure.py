"""Additional deterministic acceptance probes. No devices or external review required."""
from fractions import Fraction as F
from statistics import median, mean, variance
from random import Random
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
import profile_analysis as a


class Arithmetic(unittest.TestCase):
    def test_generated_levels(self):
        rng = Random(707)
        for n in range(1, 40):
            xs = [rng.randrange(2**64) for _ in range(n)]
            d = a.describe(xs)
            self.assertEqual(F(d["mean"]), F(sum(xs), n))
            self.assertEqual(F(d["median"]), median(list(map(F, xs))))
            if n > 1:
                self.assertAlmostEqual(float(d["sd"])/float(variance(xs))**0.5, 1, places=14)

    def test_pair_invariants(self):
        def calc(pairs):
            return a.effects([dict(baseline=x, candidate=y, reasons=[], order=o)
                              for x,y,o in pairs], "app.cycles")
        pairs = [(3,2,"AB"), (5,7,"BA"), (12,1,"AB"), (2**64-1,3,"BA")]
        d = calc(pairs)
        self.assertEqual(d, calc(pairs[::-1]))
        for x,y,o in pairs:
            self.assertEqual(a.change(x,x,"app.cycles")["delta"],0)
            self.assertEqual(a.change(x,y,"app.cycles")["delta"],-a.change(y,x,"app.cycles")["delta"])
        for key in ("ratio_means","mean_ratios"):
            self.assertEqual(d[key],calc([(x*10,y*10,o) for x,y,o in pairs])[key])
        self.assertEqual(F(d["mean_ratios"]),mean(F(y,x) for x,y,_ in pairs))
        self.assertEqual(d["uncertainty"]["interval"],a.missing("DESCRIPTIVE_ONLY"))

    def test_repeated_failures(self):
        slots = a.arrange("ABBA",[dict(arm="A",terminal=t) for t in
                          ("failed","interrupted","incomplete","successful")])
        self.assertEqual(slots[0]["index"],3)
        self.assertEqual(slots[0]["history"],list(range(4)))
        self.assertNotIn("index",slots[1])

    def test_missing_first(self):
        rows = [dict(order="AB",reasons=["MISSING"]),dict(order="BA",reasons=[],
                                                       baseline=4,candidate=2)]
        d = a.effects(rows,"task.ready_max")
        self.assertEqual((d["complete"],d["incomplete"]),(1,1))
        self.assertNotIn("sum",d["matched"]["baseline"])
        self.assertEqual(d["paired_difference"]["median"],-2)

    def test_zero_and_approximation(self):
        self.assertEqual(a.change(0,1,"alloc.failures")["warning"],"INCREASED_FAILURES")
        rows = [dict(order="AB",reasons=[],baseline=i,candidate=1) for i in range(1,131)]
        d = a.effects(rows,"alloc.new")
        expected = mean(F(1,i) for i in range(1,131))
        self.assertLess(abs(F(d["mean_ratios"])-expected), F(1,10**34))


class Publication(unittest.TestCase):
    def test_empty_repeat(self):
        import profile_reporting as r
        doc = dict(sections=[])
        r.repeat_table(doc, dict(decision="PROHIBITED",series=[dict(effect=dict(complete=0))]))
        self.assertEqual(doc["sections"][0]["rows"][0][1:],["PROHIBITED",0,None,None])

    def test_interrupted_package(self):
        import profile_reporting as r
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as d:
            path=Path(d)/"package"
            files={"first":"preserve","second":"complete"}
            with self.assertRaises(UnicodeEncodeError):
                r.publish(path,dict(files,second=chr(0xd800)))
            with self.assertRaises(ValueError):
                r.publish(path,files,True)
            with self.assertRaises(FileExistsError):
                r.publish(path,files)
            self.assertEqual((path/"first").read_text(),"preserve")

    def test_compiler_override(self):
        import os, subprocess, sys
        p=subprocess.run([sys.executable,"-B","-c","import profile_workloads as w; w.compiler()"],
                         env=dict(os.environ,MRUBYC_PROFILER_MRBC="/missing/mrbc"),capture_output=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn(b"unapproved mrbc identity",p.stderr)

    def test_creation_interruption(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from pathlib import Path
        from example import manifest
        import profile_experiment as ex
        with TemporaryDirectory() as d:
            root=Path(d)
            event=dict(action="create",manifest=manifest())
            with patch("os.link",side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                ex.journal(root,"repeat",event)
            self.assertFalse(list(root.glob("repeat.*")))
            pending=list(root.glob(".pending-*"))
            self.assertEqual(len(pending),1)
            self.assertEqual(ex.journal(root,"repeat",event)["phase"],"planned")
            self.assertTrue(pending[0].exists())

    @archive
    def test_failure_narrative(self):
        from unittest.mock import patch
        import profile_reporting as r
        from pathlib import Path
        root=Path("stage3_results/session02/native")
        result=a.analyze(root,"five","runtime")
        with patch.object(a,"analyze",return_value=dict(result,failed=0,replaced=0,attempted=2)):
            doc=dict(sections=[],limits=[],sources={},heads={})
            r.native(doc,root,False)
            self.assertFalse(any("failure" in s.lower() or "survivorship" in s.lower() for s in doc["limits"]))

import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
from pathlib import Path
from unittest.mock import patch

import profile_workloads as work


class Registry(unittest.TestCase):
    @archive
    def test_five(self):
        checked = work.verify_original()
        self.assertEqual(len(checked["linked"]), 6)
        self.assertIsNone(checked["catalog"]["historical_compiler"])
        self.assertEqual([x["oracle"]["expected"] for x in checked["catalog"]["workloads"][:5]],
                         [sum(range(5000)), 1500 + 2*1500, sum(range(1,3001)), 10, 5])

    def test_duplicate(self):
        entries = work.registry()["workloads"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            work.validate_registry(entries + entries[:1])

    def test_wrong_compiler(self):
        for exe in (Path("/bin/true"), Path("/no/mrbc")):
            with self.assertRaisesRegex(ValueError, "unapproved"):
                work.compiler(exe)

    @archive
    def test_wrong_linked_identity(self):
        inputs = work.reviewed_inputs()
        inputs["bench_control"]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "linked bytecode"):
            work.verify_linked(work.TARGET/"summary/firmware.elf", inputs)

    def test_missing_source(self):
        with patch.object(work, "APP", Path("/nonexistent")):
            with self.assertRaises(FileNotFoundError):
                work.reviewed_inputs()


class Workload(unittest.TestCase):
    def temp(self):
        from tempfile import TemporaryDirectory
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        return Path(temp.name)

    def test_parameters(self):
        for bad in [(31,"fresh"),(128,"reuse"),(32,"retain"),(64,"shell"),(64.0,"fresh")]:
            with self.assertRaises(ValueError):
                work.definition(*bad)

    def test_results(self):
        for n in (32,64,128):
            totals = work.definition(n,"fresh")["expected"]
            self.assertEqual(totals["arithmetic"],sum(range(4*n)))
            self.assertEqual(totals["control"],sum(1 if i<n else 2 for i in range(2*n)))
            self.assertEqual(totals["method"],sum(sum(range(i,i+4)) for i in range(n)))
        values = [work.definition(64,kind)["expected"] for kind in work.STRATEGIES]
        self.assertEqual(values,[values[0]]*3)

    def test_generation(self):
        path = self.temp()
        for i, (n,s) in enumerate([(32,"fresh"),(64,"fresh"),(128,"fresh"),(64,"reuse"),(64,"retain")]):
            spec = work.definition(n,s)
            folder = path/str(i)
            self.assertEqual(work.generate(folder,spec),work.generate(path/(str(i)+"b"),spec))
            self.assertEqual(work.generated(folder)["spec"],spec)
            with self.assertRaises(FileExistsError):
                work.generate(folder,spec)

    def test_unsupported_program(self):
        with patch.object(work,"sources",return_value={"bench_yield":b"Thread.new {}\n"}):
            with self.assertRaisesRegex(ValueError,"unreviewed Ruby"):
                work.generate(self.temp()/"new",work.definition(64,"fresh"))

    def test_stale_source_or_c(self):
        folder = self.temp()/"new"
        work.generate(folder,work.definition(64,"fresh"))
        c = folder/"bench_method.c"
        c.write_bytes((work.APP/"bench_method.c").read_bytes())
        with self.assertRaisesRegex(ValueError,"unreviewed"):
            work.generated(folder)
        (folder/"bench_yield.rb").write_text("i=1\n")
        with self.assertRaisesRegex(ValueError,"Ruby mismatch"):
            work.generated(folder)

    def test_result_token_and_values(self):
        root = self.temp()
        spec = work.definition(64,"reuse")
        f = root/"results.txt"
        f.write_text("RESULTS/1 x 32640 192 8448 10 5\n")
        self.assertEqual(work.check_result(root,spec,"x"),work.fp.sha(f))
        with self.assertRaises(ValueError):
            work.check_result(root,spec,"y")
        f.write_text("RESULTS/1 x 32640 192 8447 10 5\n")
        with self.assertRaises(ValueError):
            work.check_result(root,spec,"x")


@archive
class Campaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import profile_campaign as c
        cls.root = Path("stage3_results/session05/campaign")
        cls.design,cls.summary,cls.results = c.verified(cls.root,"suite")
        cls.c = c

    def test_schedule(self):
        self.assertEqual(self.summary["completed"],12)
        self.assertEqual(self.summary["failed"],0)
        self.assertEqual(len({t["session"] for t in self.summary["launches"]}),12)
        self.assertEqual(len(self.results["fresh-64"]["attempts"]),4)

    def test_controls(self):
        import copy
        v = copy.deepcopy(self.results["fresh-64"])
        v["controls"]["candidate"]="wrong"
        self.assertIn("BUILD_DRIFT",self.c.gate.arms(v,"repeat")["reasons"])

    def test_no_attestation(self):
        pos = self.c.block_positions(self.design,self.summary["launches"],self.results,"application")
        b = self.c.block_compare(pos,{})
        self.assertIn("REVIEW",b["reasons"])
        self.assertEqual(b["metrics"]["alloc.new"]["effect"]["complete"],0)

    def test_stale_review(self):
        import copy
        p = self.c.review_packet(self.design,self.summary,self.results)
        r = copy.deepcopy(p)
        r["pairs"]["application-1"]["measurements"].reverse()
        with self.assertRaises(ValueError):
            self.c.check_review(p,r)

    def test_repeat_timing(self):
        verdict = self.c.gate.arms(self.results["fresh-64"],"repeat")
        self.assertEqual(verdict["decision"],"DIRECT")
        for pair in verdict["pairs"]:
            self.assertEqual(next(m["decision"] for m in pair["metrics"] if m["key"][0]=="app.cycles"),"PROHIBITED")

    def test_observed_counts(self):
        for k,n in [("fresh-32",99),("fresh-64",195),("fresh-128",387),("reuse-64",69),("retain-64",197)]:
            d = self.c.summarize(k,self.design["conditions"][k],self.results[k])
            self.assertEqual(d["metrics"]["alloc.new"]["median"],n)
            self.assertEqual(d["metrics"]["yield.requests"]["mean"],10)
            self.assertEqual(d["metrics"]["preempt.requests"]["mean"],5)
            self.assertEqual(d["metrics"]["app.cycles"]["n"],0)

    def test_refuse_replay(self):
        states = {k:self.c.ex.journal(self.root/k,"mixed",structural=True) for k in self.results}
        states["fresh-64"]["attempts"][0]["method"]="native-replay"
        with self.assertRaises(ValueError):
            self.c.launches(self.root,self.design,states)

    def test_failure(self):
        v = self.c.validation.validate(Path("stage3_results/session02/native"),"five")
        self.assertIn("FATAL_LOG",self.c.stats.exclusions(v)[0])

    def test_substitution(self):
        s = self.c.ex.journal(self.root/"fresh-64","mixed",structural=True)["manifest"]
        s["workload"]["parameters"]["items"] = 128
        with self.assertRaises(ValueError):
            self.c.ex.validate(s,False)


class Resources(unittest.TestCase):
    @archive
    def test_static(self):
        import profile_resources as r
        d = r.resources()
        self.assertEqual([d["delta"][k] for k in ("flash","static_ram","ram_padding")],[9640,1608,9])
        self.assertEqual(sum("unavailable" in item for item in d["overhead"].values()),8)

    @archive
    def test_wrong_pair(self):
        import profile_resources as r
        with self.assertRaises(ValueError):
            r.image(work.TARGET/"pair-off","off")

    def test_duration(self):
        import profile_resources as r
        self.assertEqual(r.duration_example(80,100)["percent"],25)
        self.assertIn("unavailable",r.duration_example(0,100)["percent"])
        with self.assertRaises(ValueError):
            r.duration_example(-1,1)


class Legacy(unittest.TestCase):
    raw = Path("studio/tests/fixtures/five_task_run_01.txt").read_bytes()

    def read(self,raw):
        from profile_legacy import inspect
        return inspect(raw,"test")

    def test_capture(self):
        data = self.read(self.raw)
        self.assertEqual(data,self.read(self.raw))
        self.assertEqual(data["comparison"],"PROHIBITED")
        self.assertEqual(data["reports"][0]["status"],"descriptive")
        self.assertNotIn("metadata",data["reports"][0])
        self.assertEqual(data["sha256"],work.fp.digest(self.raw))

    def test_prefix(self):
        self.assertEqual(self.read(self.raw[:500])["reports"][0]["status"],"incomplete")
        self.assertFalse(self.read(b"M2 invalid")["reports"])

    def test_wrong_total(self):
        for x in (b"18444629",b"13885472",b"219921",b"140679"):
            raw = self.raw.replace(x,str(int(x)+1).encode(),1)
            self.assertEqual(self.read(raw)["reports"][0]["status"],"invalid")

    def test_absent(self):
        record = self.read(self.raw.replace(b"Allocation failures:",b"No counter:"))["reports"][0]
        self.assertIsNone(record["allocation"]["allocation_failures"])

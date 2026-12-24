import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
from pathlib import Path
import profile_validation as v

ROOT = Path("stage3_results/session02")


def reasons(result):
    return [f["code"] for f in result["findings"]]


@archive
class Integrity(unittest.TestCase):
    def test_native(self):
        result = v.validate(ROOT/"native","five")
        self.assertTrue(result["inputs_checked"], result["findings"])
        failed, p, c = result["attempts"]
        self.assertIn("FATAL_LOG", reasons(failed))
        self.assertEqual(failed["dimensions"]["session"], "valid")
        self.assertFalse(failed["metrics"])
        self.assertEqual(p["dimensions"]["execution"], "valid")
        self.assertEqual(c["dimensions"]["timing"], "limited")
        self.assertEqual(len(set(result["controls"].values())), 1)

    def test_pin(self):
        result = v.validate(ROOT/"retry","trial")
        self.assertEqual(reasons(result), ["UNPINNED"])
        self.assertEqual(reasons(v.validate(ROOT/"retry","trial",result["head"])), [])
        self.assertEqual(reasons(v.validate(ROOT/"retry","trial","0"*64)), ["HEAD"])

    def test_replay(self):
        result = v.validate(ROOT/"recorded","recorded")
        self.assertTrue(result["inputs_checked"], result["findings"])
        self.assertIn("NO_NEW_RUN",reasons(result["attempts"][0]))


def fixture():
    return v.report.loads(Path("prototypes/stage1/fixtures/v2/summary.json").read_bytes())


def assess(session,service="E"):
    out = dict(origin="synthetic",dimensions={},findings=[],metrics=[])
    v.assess(out,session,"generate",service)
    return out


def row(session,key):
    return next(r for r in session["records"] if r["id"]==key)


class Metrics(unittest.TestCase):
    @archive
    def test_catalogue(self):
        out = v.validate(ROOT/"native","five")["attempts"][1]
        self.assertEqual(out["dimensions"]["functional"],"valid")
        self.assertEqual(out["dimensions"]["measurement"],"valid")
        self.assertEqual(len(v.MVP),40)
        self.assertEqual({m["row"]["id"] for m in out["metrics"]},set(v.MVP))

    def test_independent(self):
        result = assess(fixture(),"U")
        metrics = {m["row"]["id"]:m["validity"] for m in result["metrics"]}
        self.assertEqual(metrics["app.cycles"],"invalid")
        self.assertEqual(metrics["vm.dispatches"],"valid")
        self.assertTrue(any(m["validity"]=="unavailable" and "value" not in m["row"]
                            for m in result["metrics"]))

    def test_timing(self):
        s = fixture()
        self.assertEqual(v.timing(s,"E",False),"unknown")
        self.assertEqual(v.timing(s,"E",False,84000001),"unknown")
        self.assertEqual(v.timing(s,"E",False,1),"valid")
        s["clock"].update(service="bounded",gap=4294967295)
        self.assertEqual(v.timing(s,"B",False,1),"invalid")
        self.assertEqual(v.timing(s,"B",False,4294967295),"valid")
        self.assertEqual(v.timing(s,"U",False,1),"invalid")

    def test_overflow(self):
        s = fixture()
        r = row(s,"alloc.new")
        r.pop("value")
        r.update(status="invalid",reason="overflow")
        self.assertIn("OVERFLOW",reasons(assess(s)))

    def test_loss(self):
        s = fixture()
        s.update(loss=4294967295, loss_overflow=True)
        self.assertIn("LOSS",reasons(assess(s)))

import profile_eligibility as gate
TARGET = Path("stage2_results/s2_mvp01/s2.6/boundary/target")


@archive
class Eligibility(unittest.TestCase):
    def setUp(self):
        self.r = v.validate(ROOT/"native","five")

    def test_runtime(self):
        c = gate.arms(self.r,"runtime")
        self.assertEqual(c["decision"],"QUALIFIED",c["reasons"])
        by_id = {m["key"][0]:m["decision"] for m in c["metrics"]}
        self.assertEqual(by_id["app.cycles"],"PROHIBITED")
        self.assertEqual(by_id["task.completed"],"QUALIFIED")

    def test_intent(self):
        self.assertIn("RUNTIME_DRIFT",gate.arms(self.r,"application")["reasons"])

    def test_failure(self):
        self.assertIn("EXECUTION",gate.compare(self.r,0,self.r,2,"runtime")["reasons"])

    def test_duplicate(self):
        self.assertIn("DUPLICATE",gate.compare(self.r,1,self.r,1,"repeat")["reasons"])

    def test_recording(self):
        self.assertIn("REPLAY",gate.arms(v.validate(ROOT/"recorded","recorded"),"repeat")["reasons"])

    def test_origin(self):
        self.r["attempts"][2]["origin"]="physical"
        self.assertIn("ORIGIN",gate.arms(self.r,"runtime")["reasons"])

    def test_drift(self):
        self.r["attempts"][2]["metadata"]["build"]["optimization"]="-Os"
        self.assertIn("BUILD_DRIFT",gate.arms(self.r,"runtime")["reasons"])

    def test_overhead(self):
        c = gate.overhead(TARGET/"pair-off",TARGET/"pair-summary")
        self.assertEqual(c["controls"],"valid")
        self.assertEqual(c["reasons"],["MISSING_PAIR"])
        self.assertEqual(gate.overhead(TARGET/"off",TARGET/"summary")["controls"],"invalid")


@archive
class Interface(unittest.TestCase):
    def call(self,*args):
        import subprocess
        import sys
        return subprocess.run([sys.executable,"-B","profile_pipeline.py",ROOT/"native","five",*args],
                              capture_output=True,text=True)

    def test_json(self):
        import json
        result = self.call("validate","--json")
        self.assertEqual(result.returncode,1)
        self.assertTrue(json.loads(result.stdout)["inputs_checked"])
        self.assertEqual(result.stdout,self.call("validate","--json").stdout)

    def test_attempt(self):
        sid = v.validate(ROOT/"native","five")["attempts"][1]["session"]
        result = self.call("validate","--session",sid,"--unavailable")
        self.assertEqual(result.returncode,0,result.stdout)
        self.assertIn("task.wake_max",result.stdout)

    def test_comparison(self):
        self.assertEqual(self.call("compare","--intent","runtime").returncode,0)
        result = self.call("compare","--intent","application")
        self.assertEqual(result.returncode,1)
        self.assertIn("RUNTIME_DRIFT",result.stdout)
        self.assertEqual(self.call("compare").returncode,2)

import json
import tempfile
import zlib
from copy import deepcopy
from transport import encode, plan


def mutate(src, dst):
    """Change an ASCII record, repairing the trailer independently of the reader."""
    body, tail = encode(fixture()).rsplit(b"END ",1)
    assert src in body
    body = body.replace(src,dst,1)
    return body + b"END %s %d %d %08x\n" % (tail.split()[0],body.count(b"\nR "),
                                          len(body),zlib.crc32(body))


class Wire(unittest.TestCase):
    def reject(self, raw, reason, expected=None):
        with self.assertRaises(ValueError) as ctx:
            v.decode(raw, expected or plan(fixture()))
        self.assertEqual(v.code(ctx.exception,"CAPTURE"),reason,ctx.exception)

    def test_crc(self):
        self.reject(encode(fixture()).replace(b" 30 -",b" 31 -",1),"CRC")

    def test_no_end(self):
        self.assertEqual(v.classify(encode(fixture()).split(b"END ")[0]),"MISSING_END")

    def test_token(self):
        self.reject(encode(fixture()),"TOKEN",dict(plan(fixture()),session="a"*32))

    def test_duplicate(self):
        line = b"R alloc.new 0 run count measured 0 - - -\n"
        self.reject(mutate(line,line*2),"DUPLICATE_ROW")

    def test_missing(self):
        self.reject(mutate(b"R alloc.new 0 run count measured 0 - - -\n",b""),"MISSING_ROW")

    def test_unit(self):
        self.reject(mutate(b"run cycles measured",b"run bytes measured"),"DEFINITION")

    def test_dispatch(self):
        self.reject(mutate(b"count measured 4",b"count measured 5"),"DISPATCH")

    def test_desync(self):
        self.reject(mutate(b"007f 007f",b"007f 0003"),"POLICY")

    def test_runtime(self):
        p = plan(fixture())
        p["build"]["ndebug"]=False
        self.reject(encode(fixture()),"RUNTIME",p)

    def test_partial(self):
        self.reject(mutate(b"count measured 2 - - -",b"count partial 1 unmatched 2 2"),"COVERAGE")

    def test_saturation(self):
        self.reject(mutate(b"ok 0 0",b"ok 1 1"),"SATURATION")

    def test_geometry(self):
        self.reject(mutate(b"bytes measured 30344",b"bytes measured 30345"),"GEOMETRY")

    def test_width(self):
        self.reject(mutate(b"alloc.new 0 run count measured 0",b"alloc.new 0 run count measured 4294967296"),"WIDTH")

    def test_request(self):
        raw = mutate(b"task.preempt 1 run count measured 2",b"task.preempt 1 run count measured 0")
        self.assertIn("REQUEST_COUNT", reasons(assess(v.decode(raw,plan(fixture())))))

    def test_legacy(self):
        self.assertEqual(v.classify(Path("studio/tests/fixtures/five_task_run_01.txt").read_bytes()),"LEGACY")

    def test_no_sample(self):
        s = fixture()
        r = row(s,"task.response_max")
        r.pop("value")
        r.update(status="unavailable",reason="no_events")
        self.assertIn("POPULATION",reasons(assess(s)))

    def test_zero(self):
        self.assertEqual(row(fixture(),"sched.idle")["value"],0)
        self.assertEqual(assess(fixture())["dimensions"]["measurement"],"valid")


def changed_store(root, change):
    """Rehash a temporary standalone synthetic history including a failing prefix."""
    spec = v.pipe.example(root,"trial","synthetic")
    events = [dict(action="create",manifest=spec),dict(action="prepare"),
              dict(action="start",session="a"*32,arm="baseline"),
              v.ex.finish("a"*32,"failed",b"BUILD partial\n","prefix")]
    change(spec,events)
    head = None
    for i,event in enumerate(events):
        record = dict(previous=head,event=event)
        head = v.fp.identity(record)
        (root/f"trial.{i:08}.json").write_text(json.dumps(dict(record,sha256=head)))
    return v.validate(root,"trial")


class Mutations(unittest.TestCase):
    def change(self,callback):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            return changed_store(Path(tmp),callback)

    def test_workload(self):
        r = self.change(lambda s,e:s["workload"].update(sha256="1"*64))
        self.assertEqual(reasons(r),["WORKLOAD"])

    def test_build(self):
        r = self.change(lambda s,e:s["baseline"]["expected"]["build"].update(elf="1"*64))
        self.assertIn("BUILD",reasons(r))
        self.assertFalse(r["inputs_checked"])

    def test_missing(self):
        r = self.change(lambda s,e:s["baseline"]["source"].update(fixture="absent.json"))
        self.assertIn("DEPENDENCY",reasons(r))
        self.assertFalse(r["inputs_checked"])
        self.assertEqual(r["attempts"][0]["terminal"],"failed")

    def test_terminal(self):
        r = self.change(lambda s,e:e.append(e[-1]))
        self.assertEqual(reasons(r),["JOURNAL"])

    def test_raw(self):
        r = self.change(lambda s,e:e[-1].update(sha256="1"*64))
        self.assertEqual(reasons(r),["RAW_DIGEST"])

    def test_chain(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root = Path(tmp)
            changed_store(root,lambda s,e:None)
            f = root/"trial.00000003.json"
            f.write_text(f.read_text().replace("prefix","different"))
            self.assertEqual(reasons(v.validate(root,"trial")),["CHAIN"])

    def test_terminal_conflict(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root = Path(tmp).resolve()
            ops = root/"operations"
            ops.mkdir()
            spec = v.pipe.example(root,"trial","synthetic")
            v.ex.journal(root,"trial",dict(action="create",manifest=spec))
            state = v.ex.journal(root,"trial",dict(action="prepare"))
            active = v.pipe.begin(root,"trial",ops,state["head"])
            v.pipe.execute(root,"trial",active)
            path = root/"ledger"/active["attempts"][0]["session"]
            (path/"failure.json").write_text("{}")
            self.assertIn("LEDGER",reasons(v.validate(root,"trial")))


@archive
class Controls(unittest.TestCase):
    """In-memory policy cases only. No new observation or physical result."""
    def setUp(self):
        self.left = v.validate(ROOT/"native","five")
        self.right = deepcopy(self.left)
        self.t = self.right["attempts"][1]
        self.t["session"] = self.t["metadata"]["session"] = "1"*32
        self.t["raw_sha256"] = "2"*64
        self.build = self.t["metadata"]["build"]

    def check(self,intent):
        self.t["measurement_sha256"]=v.fp.identity(gate.logical(self.t))
        review = dict(intent=intent, measurements=[r["attempts"][1]["measurement_sha256"]
                      for r in (self.left,self.right)],
                      workloads=[r["workload"] for r in (self.left,self.right)],
                      controls_matched=True,outcomes_verified=True)
        return gate.compare(self.left,1,self.right,1,intent,review)

    def test_repeat(self):
        self.assertEqual(self.check("repeat")["decision"],"DIRECT")

    def test_application(self):
        self.build.update(elf="3"*64,inputs="4"*64,workload="5"*64)
        self.right["workload"]["sha256"]="5"*64
        self.assertEqual(self.check("application")["decision"],"QUALIFIED")
        self.assertIn("REVIEW",gate.compare(self.left,1,self.right,1,"application")["reasons"])

    def test_scaling(self):
        self.build.update(workload="6"*64,inputs="7"*64,elf="8"*64)
        self.right["workload"]["sha256"]="6"*64
        self.assertEqual(self.check("scaling")["decision"],"QUALIFIED")

    def test_implementation(self):
        self.build.update(inputs="9"*64,runtime="8"*64,elf="7"*64)
        self.assertEqual(self.check("implementation")["decision"],"QUALIFIED")

    def test_clock(self):
        self.t["metadata"]["clock"]["hz"]=40000000
        self.assertIn("CLOCK",self.check("repeat")["reasons"])

    def test_boundary(self):
        self.t["metadata"]["window"]="scheduler-slice-v1"
        self.assertIn("POLICY",self.check("repeat")["reasons"])

    def test_unknown_owner(self):
        self.t["metadata"]["tasks"][0]["key"]="unknown"
        self.assertIn("POLICY",self.check("repeat")["reasons"])

    def test_missing_proof(self):
        self.right["inputs_checked"]=False
        self.assertIn("PROVENANCE",self.check("repeat")["reasons"])

    def test_residence(self):
        s = gate.logical(self.t)
        row(s,"task.dormant")["value"]-=1
        out = dict(origin="native",dimensions={},findings=[],metrics=[])
        v.assess(out,s,"native-exec","B")
        self.assertIn("RESIDENCE",reasons(out))

    def test_censored(self):
        s = gate.logical(self.t)
        self.assertEqual(row(s,"task.censored")["value"],1)
        self.assertEqual(row(s,"task.ready_n")["value"],0)
        self.assertNotIn("value",row(s,"task.ready_max"))

    def test_allocation_failure(self):
        s = gate.logical(self.t)
        row(s,"alloc.failures")["value"]=1
        self.assertIn("ALLOCATOR",reasons(assess(s,"B")))

    def test_clock_fault_preserves_counts(self):
        s = fixture()
        s["clock"]["status"]="gap"
        for r in s["records"]:
            if r["unit"]=="cycles":
                r.pop("value",None)
                r.update(status="invalid",reason="timebase")
        result = assess(s)
        self.assertIn("CLOCK",reasons(result))
        self.assertEqual(next(m["validity"] for m in result["metrics"]
                              if m["row"]["id"]=="vm.dispatches"),"valid")


class Transaction(unittest.TestCase):
    def test_pending(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root = Path(tmp).resolve()
            ops = root/"operations"
            ops.mkdir()
            spec = v.pipe.example(root,"trial","synthetic")
            v.ex.journal(root,"trial",dict(action="create",manifest=spec))
            state = v.ex.journal(root,"trial",dict(action="prepare"))
            v.pipe.begin(root,"trial",ops,state["head"])
            before = v.fp.tree(root)
            result = v.validate(root,"trial")
            self.assertEqual(before,v.fp.tree(root))
            self.assertIn("PENDING",reasons(result))
            self.assertEqual(result["dimensions"]["ledger"],"incomplete")

    @archive
    def test_standalone(self):
        result = v.validate("stage3_results/session01/example","repeat")
        self.assertTrue(result["inputs_checked"])
        self.assertEqual(result["attempts"][0]["dialect"],"MISSING_END")
        self.assertEqual(result["attempts"][1]["dimensions"]["execution"],"not_applicable")


class Framing(unittest.TestCase):
    def expect(self,raw,expected):
        with self.assertRaises(ValueError) as error:
            v.decode(raw,plan(fixture()))
        self.assertEqual(v.code(error.exception,"CAPTURE"),expected)

    def test_order(self):
        line = b"T 2 B\n"
        raw = mutate(line,b"")
        body,tail = raw.rsplit(b"END ",1)
        body += line
        self.expect(body+b"END %s %s %d %08x\n" % (*tail.split()[:2],len(body),zlib.crc32(body)),"ORDER")

    def test_version(self):
        self.expect(mutate(b"M2 ",b"M3 "),"VERSION")

    def test_end(self):
        self.expect(encode(fixture()).replace(b"END d",b"END e"),"END")

    def test_length(self):
        raw = encode(fixture())
        self.expect(raw.replace(b" 3155 ",b" 3156 "),"END")

    def test_nrow(self):
        self.expect(encode(fixture()).replace(b" 64 3155 ",b" 63 3155 "),"ROW_COUNT")

    def test_record(self):
        self.expect(mutate(b"R alloc.new",b"X alloc.new"),"ROW")

    def test_identity(self):
        self.expect(mutate(b"T 2 B",b"T 2 A"),"TASK_ID")

    def test_token_consumed(self):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root = Path(tmp)
            result = changed_store(root, lambda s,e:e.extend([dict(action="resume"),e[2]]))
            self.assertEqual(reasons(result),["DUPLICATE"])

"""Offline binding, error preservation and future diagnostic review rules.

Read real bundle identities without manufacturing a physical attempt. Exercise
the complete ledger in temporary directories with real native producer bytes.
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from check_reports import host_plan
import profile_capture as pc
import firmware_provenance as fp
from report import loads
from transport import encode

LOG=b"native fixture proof only, no board"
BASIS=b"synthetic bounded input"
BUILDING=("summary","repeat-summary","minimal","Debug-C-summary","Release-C-summary",
          "qualification","pair-summary","pair-off")


def record(plan):
    return dict(program_verify="PASS",log_sha256=fp.digest(LOG),board=plan["expected"]["target"]["board"],
                elf=plan["expected"]["build"]["elf"],service=plan["service"],reviewed=True,
                max_true_increments=1000,basis_sha256=fp.digest(BASIS),fixture=True)


def native(label):
    path=generated/label
    data=json.loads((path/"native.json").read_bytes())
    request=dict(i.split() for i in (path/"index.txt").read_text().splitlines())["application"]
    raw=(path/"application.raw").read_bytes()
    assert data["elf"]==fp.sha(path/"emitter")
    assert "p"+fp.identity({k:v for k,v in data.items() if k not in ("elf","tag")})==data["tag"]
    expected=host_plan(path,data,"application",request)
    return dict(expected=expected,service="B",scenario="host-serialized-v1",experiment="none",
                recipe=data["tag"],mask=127),raw


def extra(sid,key,words):
    return (key+" "+sid+" "+" ".join("%08x"%w for w in words)+"\n").encode()


class Ledger(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.info,self.raw=native("P")
        self.expected=self.info["expected"]
        self.token=self.expected["session"]
        self.verified=record(self.info)

    def test_tag_and_selected_artifact_are_distinct(self):
        self.assertEqual(len(previews),8)
        for label,info in previews.items():
            expected=info["expected"]
            b=expected["build"]
            self.assertEqual(b["elf"],fp.sha(target/label/"firmware.elf"))
            self.assertEqual(b["manifest"],fp.sha(target/label/"manifest.json"))
            self.assertNotIn(b["elf"],pc.FROZEN)
            self.assertNotEqual(info["recipe"][1:],b["elf"])
            self.assertEqual(expected["target"]["arena"],30376)
            self.assertEqual(b["debug_info"],label.startswith("Debug"))
            self.assertEqual(b["assertions"],"-C-" in label)
            self.assertEqual(b["diagnostics"],b["assertions"])
            self.assertNotIn("session",expected)
        self.assertEqual(previews["summary"]["recipe"],previews["repeat-summary"]["recipe"])
        self.assertNotEqual(previews["summary"]["expected"]["build"]["manifest"],
                            previews["repeat-summary"]["expected"]["build"]["manifest"])
        # Same workload and trigger. A different observer changes the experimental
        # conditions, so each observer family gets its own comparison gate.
        self.assertEqual(len({v["expected"]["build"]["workload"] for v in previews.values()}),1)
        scenarios={}
        for label,v in previews.items():
            experiment="pair" if label.startswith("pair") else "qualification" if label=="qualification" else "none"
            scenario=v["scenario"].copy()
            self.assertEqual(scenario.pop("observer","none"),experiment)
            self.assertEqual(scenario,previews["summary"]["scenario"])
            digest=v["expected"]["build"]["scenario"]
            self.assertEqual(digest,fp.identity(v["scenario"]))
            self.assertEqual(digest,scenarios.setdefault(experiment,digest))
        self.assertEqual(len(set(scenarios.values())),3)

    def test_reject_legacy_off_unknown_and_unmatched(self):
        for name,mask,service in [("off",None,"U"),("validation",None,"U"),("Release-legacy",None,"U"),
                   ("summary",0,"B"),("summary",11,"E"),("minimal",127,"U"),("summary",255,"U"),
                   ("pair-off",0,"U"),("pair-summary",3,"B"),("qualification",3,"B"),("summary",3,"X")]:
            with self.assertRaises(ValueError,msg=name):
                pc.describe(target/name,mask,service)

    def test_ledger_host_emitter_and_replay(self):
        for role in ('P','C'):
            info,raw=native(role)
            preview=copy.deepcopy(info)
            sid=preview["expected"].pop("session")
            directory=self.root/role
            directory.mkdir()
            with patch.object(pc,"describe",side_effect=lambda *a:copy.deepcopy(preview)), \
                 patch.object(pc.secrets,"token_hex",return_value=sid):
                path=pc.reserve(None,directory,record(info),LOG,BASIS,127,"B")
                with self.assertRaises(FileExistsError):
                    pc.reserve(None,directory,record(info),LOG,BASIS,127,"B")
                self.assertEqual((path/"request").read_bytes(),(sid+"007fB\n").encode())
                meta=pc.ingest(None,path,raw,LOG,BASIS)
                self.assertEqual(meta["origin"],"synthetic")
                self.assertEqual(meta["review_flags"],[])
                self.assertEqual(meta["m2_range"],[72,len(raw)])
                self.assertEqual(meta["raw_sha256"],fp.digest(raw))
                session=loads((path/"session.json").read_bytes())
                self.assertEqual(session["build"],info["expected"]["build"])
                self.assertEqual(encode(session),raw[72:])
                with self.assertRaises(FileExistsError):
                    pc.ingest(None,path,b"changed",LOG,BASIS)
                self.assertEqual((path/"attempt.raw").read_bytes(),raw)

    def test_no_native_arm_reassignment(self):
        # Even a replaced banner cannot turn a native payload into this board's layout.
        for label in ["summary","Release-C-summary"]:
            info=pc.describe(target/label,service="B")
            info["expected"]["session"]=self.token
            with self.assertRaisesRegex(ValueError,"banner"):
                pc.split(self.raw,info)
            with self.assertRaisesRegex(ValueError,"policy"):
                pc.split(("BUILD "+info["recipe"]+"\n").encode()+self.raw[72:],info)

    def test_log_and_bound_checks(self):
        for key,val in (("program_verify","FAIL"),("elf","f"*64),("board","wrong"),
                        ("reviewed",False),("service","U"),("max_true_increments",2**32),
                        ("max_true_increments",True),("max_true_increments",0)):
            with self.assertRaises(ValueError):
                pc._check_record(self.info,dict(self.verified,**{key:val}),LOG,BASIS)
        for log,basis in [(b"",BASIS),(LOG,None),(LOG,b"wrong")]:
            with self.assertRaises(ValueError):
                pc._check_record(self.info,self.verified,log,basis)
        ext=pc.describe(target/"summary",service="E")
        pc._check_record(ext,dict(record(ext),max_true_increments=84000000),LOG,BASIS)
        with self.assertRaises(ValueError):
            pc._check_record(ext,dict(record(ext),max_true_increments=84000001),LOG,BASIS)
        pc._check_record(dict(self.info,service="U"),self.verified,LOG,None)
        with self.assertRaisesRegex(ValueError,"unassured"):
            pc.split(self.raw,dict(self.info,service="U"))

    def test_no_resync_or_token_mismatch(self):
        for bad in (self.raw[1:],self.raw[:-1],self.raw*2,self.raw+b"x",self.raw.replace(b"M2 ",b"M3 "),
                    b"previous\n"+self.raw,self.raw.replace(self.token.encode(),b'a'*32,1)):
            with self.assertRaises(ValueError):
                pc.split(bad,self.info)

    def test_partial_preservation_and_substitution(self):
        for failure in ("short","changed_plan","command","log","wrong_bundle"):
            directory=self.root/failure
            directory.mkdir()
            with patch.object(pc,"describe",side_effect=lambda *a:copy.deepcopy(self.info)), \
                 patch.object(pc.secrets,"token_hex",return_value=self.token):
                path=pc.reserve(None,directory,self.verified,LOG,BASIS,127,"B")
                raw=self.raw[:-3] if failure=="short" else self.raw
                if failure=="changed_plan":
                    (path/"plan.json").write_text(json.dumps(dict(self.info,experiment="pair")))
                if failure=="command":
                    (path/"request").write_text("modified")
                if failure=="wrong_bundle":
                    self.info["recipe"]="p"+"1"*64
                with self.assertRaises(ValueError):
                    pc.ingest(None,path,raw,b"x" if failure=="log" else LOG,BASIS)
                self.assertEqual((path/"attempt.raw").read_bytes(),raw)
                self.assertTrue((path/"failure.json").is_file())
                self.assertFalse((path/"receipt.json").exists())
                with self.assertRaises(FileExistsError):
                    pc.ingest(None,path,self.raw,LOG,BASIS)

    def test_pair_checks(self):
        info=dict(self.info,experiment="pair")
        for cost,rc,status,valid in [(90,0,1,True),(99,0,1,False),(0,0,1,False),
                                      (91,1,1,False),(90,0,6,False)]:
            tail=extra(self.token,"PAIR",(cost,rc,status))
            s,m=pc.split(self.raw+tail,info)
            self.assertEqual(not pc.observations(s,m["extra"],info,self.verified),valid)
        off=dict(info,expected=dict(self.expected,mode="OFF"))
        self.assertIsNone(pc.split(self.raw[:72]+tail,off)[0])
        for bad in (tail[:-1],tail*2,extra("1"*32,"PAIR",(1,2,3))):
            with self.assertRaises(ValueError):
                pc.split(self.raw+bad,info)

    def test_qualification_shape_and_evidence_gates(self):
        tests=dict(TURN=(30,100,1),SERVICE=(51000,85000,1),TICK=(5,12,100),
                   ENTER=(20,10,15),RETURN=(20,11,14),MOVE=(40,20,33),COMMIT=(17,12,17),
                   HEARTBEAT=(5,21,22),INTENT=(15,22,28),BOUNDARY=(8,1,2),DONE=(1234,45000000,70))
        info=dict(self.info,experiment="qualification")
        body=self.raw+b"".join(extra(self.token,k,tests[k]) for k in pc.QUAL)
        s,m=pc.split(body,info)
        self.assertFalse(pc.observations(s,m['extra'],info,self.verified))
        for key,bad in [("ENTER",[19,10,15]),("BOUNDARY",[8,0,1]),("SERVICE",[51,84000001,1]),
                        ("TURN",[1,100,0]),("MOVE",[1,4,1]),("DONE",[8192,1,70]),("TICK",[6,0,12])]:
            self.assertTrue(pc.observations(s,dict(m["extra"],**{key:bad}),info,self.verified))
        with self.assertRaises(ValueError):
            pc.split(body.rsplit(b"DONE ",1)[0],info)

    def test_review_outcomes_distinct_from_framing(self):
        session,meta=pc.split(self.raw,self.info)
        self.assertTrue(pc.observations(session,{},self.info,dict(self.verified,max_true_increments=95)))
        for field,new in (("outcome","exception"),("loss",1)):
            self.assertTrue(pc.observations(dict(session,**{field:new}),{},self.info,self.verified))
        for key in ("task.completed","task.ready","alloc.errors","vm.unmatched"):
            obj=copy.deepcopy(session)
            row=next(r for r in obj["records"] if r["id"]==key)
            row["value"]+=1
            self.assertTrue(pc.observations(obj,{},self.info,self.verified))


if __name__=="__main__":
    assert __debug__
    target,generated,dest=map(Path,sys.argv[1:])
    previews={n:pc.describe(target/n,service="B" if n.startswith("pair") else "U") for n in BUILDING}
    fp.dump(dest,previews)  # Plans without reservations, not measurements.
    unittest.main(argv=[sys.argv[0],"-v"])

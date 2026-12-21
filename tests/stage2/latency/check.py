"""Validate observer manifests and, separately, a synthetic register chronology."""
from pathlib import Path
import sys
import unittest

sys.path[:0]=["."]
import profile_capture as pc
import firmware_provenance as fp

class Observer(unittest.TestCase):
    def test_scenario_and_admission(self):
        irq=[pc.describe(lab/k,service="B") for k in ("irq-off","irq-summary")]
        pair=[pc.describe(normal/k,service="B") for k in ("pair-off","pair-summary")]
        diagnostics=pc.describe(normal/"qualification",service="B")
        production=pc.describe(normal/"summary",service="B")
        self.assertTrue(all(x["experiment"]=="latency" for x in irq))
        idx=lambda row: row["expected"]["build"]["scenario"]
        self.assertEqual(idx(irq[0]),idx(irq[1]))
        self.assertEqual(idx(pair[0]),idx(pair[1]))
        self.assertEqual(len({idx(v) for v in [*irq,*pair,production,diagnostics]}),4)
        for service in ("U","E"):
            with self.assertRaises(ValueError):
                pc.describe(lab/"irq-summary",service=service)
        with self.assertRaises(ValueError):
            pc.describe(lab/"irq-summary",mask=3,service="B")

    def setUp(self):
        self.info=dict(expected=dict(mode="OFF",session="0"*31+"1",extensions=dict(origin="synthetic")),
                       service="B",recipe="p"+"0"*64,experiment="latency")
        self.body=("BUILD "+self.info["recipe"]+"\n").encode()+sim.read_bytes()
        self.record=dict(max_true_increments=2000000)

    def test_observation(self):
        session,result=pc.split(self.body,self.info)
        self.assertIsNone(session)
        self.assertEqual(result["origin"],"synthetic")
        self.assertEqual(pc.observations(None,result["extra"],self.info,self.record),[])
        self.assertEqual(result["extra"]["IRQ"][0],8)

    def test_framing(self):
        for body in (self.body[:-1],self.body.rsplit(b"MSP ",1)[0],
                     self.body.replace(b"IRQ ",b"IRQBODY "),self.body+b"\n"):
            with self.assertRaises(ValueError):
                pc.split(body,self.info)
        with self.assertRaises(ValueError):
            pc.split(self.body,dict(self.info,experiment="pair"))

    def test_invalid_observations(self):
        rows=pc.split(self.body,self.info)[1]["extra"]
        for key,bad in (("IRQCFG",[0,10,1]),("IRQCFG",[99733,840000,8]),("IRQTEST",[30,12,1200]),
                        ("IRQ",[9,10,90]),("IRQ",[8,30,130000]),("IRQBODY",[0,9,10]),
                        ("IRQBODY",[10,0,84000001]),("CLOCK",[1,10,0]),
                        ("MSP",[8192,100,60]),("EMPTY",[0,10,30])):
            with self.subTest(key=key,value=bad):
                self.assertTrue(pc.observations(None,dict(rows,**{key:bad}),self.info,self.record))

if __name__=="__main__":
    normal,lab,sim,out=map(Path,sys.argv[1:])
    assert not out.exists()
    fp.dump(out,{k:pc.describe(lab/k,service="B") for k in ("irq-off","irq-summary")})
    unittest.main(argv=[sys.argv[0]],verbosity=2)

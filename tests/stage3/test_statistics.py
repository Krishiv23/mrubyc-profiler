import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
import profile_analysis as a
from stat_oracle import cases, F, mean, median, variance


class Selection(unittest.TestCase):
    def test_slots(self):
        order = list("ABBA")
        slots = a.arrange(order,[dict(arm=x,terminal=t) for x,t in
            zip("AABB",["failed","successful","successful","interrupted"])])
        self.assertEqual([s["history"] for s in slots],[[0,1],[2],[3],[]])
        with self.assertRaises(ValueError):
            a.arrange(order,[dict(arm="B",terminal="successful")])

    def test_precision(self):
        x = 2**64-2
        d = a.describe([x,x+1])
        self.assertEqual(F(d["median"]),x+F(1,2))
        self.assertEqual(F(d["p95"]),x+F(19,20))
        self.assertEqual(d["sum"],2*x+1)
        self.assertEqual(a.describe([0,0])["cv"],a.missing("ZERO_MEAN"))
        self.assertEqual(a.describe([2,2])["sd"],"0")
        self.assertEqual(a.describe([1])["sd"],a.missing("SMALL_SAMPLE"))
        self.assertEqual(a.describe([])["n"],0)

    def test_policy(self):
        self.assertEqual(len(a.validation.MVP),40)
        for k in a.validation.MVP:
            self.assertEqual(a.policy(k)["additive"],not (k.startswith("heap.") or
                k.endswith("_max") or k in ("alloc.peak","task.late_ticks")))

    def test_synthetic(self):
        for name,data in cases.items():
            *inputs,deltas,center = data
            rows = [dict(baseline=x,candidate=y,order="AB" if not i or name=="J" else "BA",
                         reasons=[] if y is not None else ["UNAVAILABLE"])
                    for i,(x,y) in enumerate(inputs)]
            e = a.effects(rows,{"D":"alloc.peak","G":"alloc.failures","R":"task.ready_max"}.get(name,"app.cycles"),10)
            self.assertEqual([r.get("delta") for r in rows],deltas)
            d = [x for x in deltas if x is not None]
            stats = e["paired_difference"]
            self.assertEqual(F(stats["median"]),F(center))
            self.assertEqual(F(stats["mean"]),mean(map(F,d)))
            if len(d)>1:
                self.assertAlmostEqual(float(stats["sd"]),float(variance(d))**0.5)
            for row in rows:
                if row["baseline"] and not row["reasons"]:
                    self.assertEqual(F(row["percent"]),F(100*row["delta"],row["baseline"]))
            if name=="B":
                self.assertEqual(rows[0]["speedup"],"5/4")
                self.assertEqual(rows[0]["reduction_percent"],20)
            if name=="G":
                self.assertEqual(rows[0]["percent"],a.missing("ZERO_BASELINE"))
            if name=="J":
                self.assertIn("ORDER_IMBALANCE",e["uncertainty"]["limitations"])

    def test_medians_and_ratios(self):
        rows = [dict(order=o,baseline=x,candidate=y,reasons=[]) for o,x,y in
                [("AB",2,10),("BA",6,3),("AB",10,10)]]
        e = a.effects(rows,"app.cycles",1)
        self.assertEqual(e["difference_medians"],4)
        self.assertEqual(e["paired_difference"]["median"],0)
        self.assertNotEqual(e["ratio_means"],e["mean_ratios"])
        self.assertFalse(e["practical"])
        self.assertEqual(a.change(8,0,"app.cycles")["speedup"],a.missing("ZERO_CANDIDATE"))

    def test_missing_middle_and_replacement(self):
        attempts = []
        for i,arm in enumerate("AABB AABBA".replace(" ","")):
            attempts.append(dict(session=str(i),arm=a.ARMS["AB".index(arm)],
                terminal="failed" if i==0 else "successful",
                metrics=[dict(validity="limited" if i==3 else "valid",code="PARTIAL",
                              row=dict(id="vm.dispatches",subject=0,point="run",status="measured",value=i))]))
        slots = a.arrange([t["arm"] for t in attempts[1:]],attempts)
        gates = [dict(sessions=[str(i),str(j)],metrics=[dict(key=("vm.dispatches",0,"run"),decision="DIRECT")])
                 for i,j in [(1,2),(4,3),(5,6),(8,7)]]
        r = a.series(dict(attempts=attempts),slots,[["EXECUTION"]]+[[]]*8,
                     dict(decision="DIRECT",reasons=[],pairs=gates),"vm.dispatches",None,"run",None)
        self.assertEqual([p.get("delta") for p in r["pairs"]],[1,None,1,-1])
        self.assertEqual(r["missing_by_arm"],dict(baseline=0,candidate=1))
        self.assertEqual(r["decision"],"QUALIFIED")
        self.assertEqual(r["pairs"][0]["history"]["baseline"],["0","1"])

    def test_duplicates_loss_and_dependencies(self):
        d = dict.fromkeys(("execution","origin","functional","capture","session"),"valid")
        t = dict(session="1",raw_sha256="raw",method="native-exec",origin="native",
                 terminal="successful",dimensions=d,findings=[dict(code="LOSS")])
        v = dict(attempts=[t,dict(t,session="2")],inputs_checked=False)
        self.assertEqual(set(a.exclusions(v)[0]),{"DUPLICATE","PROVENANCE","LOSS"})

    def test_ambiguous_mapping(self):
        t = dict(metadata=dict(tasks=[dict(id=i,key="same") for i in (1,2)]),
                 session="x",arm="baseline",metrics=[])
        self.assertIn("TASK_MAPPING",a.observe(t,[],"task.calls","same","run")["reasons"])

    @archive
    def test_pinned_head(self):
        v = a.analyze("stage3_results/session02/native","five","runtime",head="0"*64)
        self.assertEqual(v["decision"],"PROHIBITED")
        self.assertIn("HEAD",v["reasons"])

    def test_order_drift(self):
        p = [dict(baseline=x,candidate=x*x,order=o,reasons=[]) for x,o in enumerate(["AB","BA"]*2,1)]
        e = a.effects(p,"alloc.peak",2)
        self.assertTrue(e["practical"])
        self.assertIn("ORDER_DIFFERENCE",e["uncertainty"]["limitations"])
        self.assertIn("MONOTONE_BASELINE",e["uncertainty"]["limitations"])

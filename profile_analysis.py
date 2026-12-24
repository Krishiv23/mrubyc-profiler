"""Read-only statistical projections of fresh S3.3 decisions."""
from decimal import Decimal, localcontext, Context
from fractions import Fraction as F
from collections import Counter
import json
from pathlib import Path
import profile_validation as validation
import profile_eligibility as gate
from profile_pipeline import schedule, require, ex

ARMS = ex.ARMS


def number(x):
    return int(x) if x.denominator == 1 else str(x)


def missing(code):
    return dict(unavailable=code)


def describe(values, additive=True, levels=True):
    xs = sorted(map(F, values))
    n = len(xs)
    if not n:
        return dict(n=0, unavailable="NO_VALUES")

    def q(p, data=xs):
        i, r = divmod((n-1)*p, 100)
        return data[i] + (data[min(i+1,n-1)]-data[i])*r/100

    mean = sum(xs)/n
    med = q(50)
    out = dict(n=n, minimum=number(xs[0]), maximum=number(xs[-1]), mean=number(mean),
               median=number(med), iqr=number(q(75)-q(25)), p95=number(q(95)),
               mad=number(q(50, sorted(abs(x-med) for x in xs))),
               sd=missing("SMALL_SAMPLE"))
    if additive:
        out["sum"] = number(sum(xs))
    if levels:
        out["cv"] = missing("ZERO_MEAN" if not mean else "SMALL_SAMPLE")
    if n > 1:
        variance = sum((x-mean)**2 for x in xs)/(n-1)
        with localcontext(Context(prec=18)):
            sd = (Decimal(variance.numerator)/variance.denominator).sqrt()
            out["sd"] = str(sd)
            if levels and mean > 0:
                out["cv"] = str(sd*mean.denominator/mean.numerator)
    return out


def policy(key):
    m = validation.MVP[key]
    direction = "context"
    if key in ("app.cycles","alloc.peak","alloc.failures","alloc.errors","heap.pressure",
               "heap.occupied","heap.live","task.late_ticks") or key.endswith("_max"):
        direction = "lower"
    if key in ("heap.free","heap.largest"):
        direction = "higher"
    if key in ("task.completed","task.exceptions","task.censored","vm.unmatched",
               "task.ready_n","task.response_n","task.wake_n"):
        direction = "information"
    kind = ("per-run maximum" if key.endswith("_max") or key=="task.late_ticks" else
            "per-run peak" if key=="alloc.peak" else
            "equal-weight run ratio" if m["unit"]=="ppm" else
            "snapshot" if key.startswith("heap.") else "run total")
    return dict(unit=m["unit"], direction=direction, population=kind,
                additive=kind=="run total", boundary=m["boundary"])


def arrange(order, attempts):
    slots = [dict(position=i+1, arm=a, history=[]) for i,a in enumerate(order)]
    i = 0
    for j,t in enumerate(attempts):
        require(i<len(order) and order[i]==t["arm"], "ORDER")
        slots[i]["history"].append(j)
        if t["terminal"]=="successful":
            slots[i]["index"] = j
            i += 1
    return slots


def exclusions(v):
    attempts = v["attempts"]
    counts = {k:Counter(t.get(k) for t in attempts if t["terminal"]=="successful")
              for k in ("session","raw_sha256","measurement_sha256")}
    result = []
    for t in attempts:
        reasons = set()
        d = t["dimensions"]
        if not v["inputs_checked"] or any(v["dimensions"].get(k)!="valid"
                                         for k in ("ledger","build","workload","evidence")):
            reasons.add("PROVENANCE")
        if t["method"]!="native-exec" or t["origin"]!="native":
            reasons.add("NO_NEW_RUN")
        if t["terminal"]!="successful" or any(d.get(k)!="valid" for k in
                ("execution","origin","functional","capture","session")):
            reasons.add("EXECUTION")
        for k,c in counts.items():
            if t.get(k) and c[t[k]]>1:
                reasons.add("DUPLICATE")
        codes = {f["code"] for f in t["findings"]}
        reasons.update(codes & {"LOSS","ATTRIBUTION"})
        if reasons:
            reasons.update(codes)
        result.append(sorted(reasons))
    return result


def observe(t, reasons, key, task, point):
    denied = set(reasons)
    subject = 0
    if task is not None:
        ids = [r["id"] for r in t.get("metadata",{}).get("tasks",[]) if r["key"]==task]
        if len(ids)!=1 or task=="unknown":
            denied.add("TASK_MAPPING")
        subject = ids[0] if ids else None
    wire = (key,subject,point)
    metric = next((m for m in t["metrics"] if validation.report.rowkey(m["row"])==wire),None)
    if metric is None:
        denied.add("DISABLED" if key in t.get("inactive",[]) else "MISSING")
    elif metric["validity"]!="valid" or metric["row"]["status"]!="measured":
        denied.add(metric["code"])
    return dict(session=t["session"], arm=t["arm"], key=wire, reasons=sorted(denied),
                value=None if denied else metric["row"]["value"])


def change(a,b,key):
    delta = b-a
    out = dict(delta=delta, relative=missing("ZERO_BASELINE"), percent=missing("ZERO_BASELINE"))
    if a:
        out.update(relative=number(F(delta,a)), percent=number(F(100*delta,a)))
    if key=="app.cycles":
        out.update(reduction_percent=number(F(-100*delta,a)) if a else missing("ZERO_BASELINE"),
                   speedup=number(F(a,b)) if b else missing("ZERO_CANDIDATE"))
    if key=="alloc.failures" and b>a:
        out["warning"]="INCREASED_FAILURES"
    return out


def effects(pairs,key,threshold=None):
    pol = policy(key)
    good = [p for p in pairs if not p["reasons"]]
    orders = {o:[p for p in good if p["order"]==o] for o in ("AB","BA")}
    limits = ["INDEPENDENCE_UNVERIFIED","MULTIPLE_METRICS_EXPLORATORY"]
    if len(good)!=len(pairs):
        limits.append("MISSING_PAIRS")
    if len(orders["AB"])!=len(orders["BA"]):
        limits.append("ORDER_IMBALANCE")
    if len(good)<2:
        limits.append("SMALL_SAMPLE")
    out = dict(complete=len(good),incomplete=len(pairs)-len(good),effective_n=len(good),
               uncertainty=dict(interval=missing("DESCRIPTIVE_ONLY"),limitations=limits))
    if not good:
        return out
    for p in good:
        p.update(change(p["baseline"],p["candidate"],key))
    def spread(rows):
        return describe([p["delta"] for p in rows],False,False)
    strata = {o:spread(rows) for o,rows in orders.items()}
    if all(orders.values()) and strata["AB"]["median"]!=strata["BA"]["median"]:
        limits.append("ORDER_DIFFERENCE")
    levels = {arm:describe([p[arm] for p in good],pol["additive"]) for arm in ARMS}
    for arm in ARMS:
        seq = [p[arm] for p in good]
        if len(seq)>=3 and (all(x<y for x,y in zip(seq,seq[1:])) or
                            all(x>y for x,y in zip(seq,seq[1:]))):
            limits.append("MONOTONE_"+arm.upper())
    diff = spread(good)
    if diff["maximum"]==diff["minimum"]:
        limits.append("NO_OBSERVED_SPREAD")
    a,b = [F(levels[arm]["mean"]) for arm in ARMS]
    ratio = [F(p["candidate"],p["baseline"]) for p in good if p["baseline"]]
    # Avoid unbounded denominator products for long series of unlike fractions.
    average = missing("ZERO_BASELINE")
    if len(ratio)==len(good):
        if len(ratio)<=128:
            average = number(sum(ratio)/len(ratio))
        else:
            with localcontext(Context(prec=36)):
                average = str(sum(Decimal(r.numerator)/r.denominator for r in ratio)/len(ratio))
    out.update(matched=levels, paired_difference=diff, by_order=strata,
               difference_means=number(b-a),
               difference_medians=number(F(levels["candidate"]["median"])-F(levels["baseline"]["median"])),
               ratio_means=number(b/a) if a else missing("ZERO_BASELINE"),
               mean_ratios=average,
               increased=sum(p["delta"]>0 for p in good), decreased=sum(p["delta"]<0 for p in good),
               unchanged=sum(p["delta"]==0 for p in good))
    sign = {"lower":-1,"higher":1}.get(pol["direction"])
    if sign:
        value = sign*F(diff["median"])
        out.update(improvements=sum(sign*p["delta"]>0 for p in good),
                   regressions=sum(sign*p["delta"]<0 for p in good),
                   direction="favorable" if value>0 else "adverse" if value<0 else "unchanged")
        if threshold is not None:
            out.update(threshold=number(threshold), practical=bool(value and abs(value)>=threshold))
    return out


def series(v,slots,denials,contrast,key,task,point,threshold):
    policy_row = policy(key)
    obs = [observe(t,d,key,task,point) for t,d in zip(v["attempts"],denials)]
    arms = {arm:describe([r["value"] for r in obs if r["arm"]==arm and not r["reasons"]],
                         policy_row["additive"]) for arm in ARMS}
    pairs = []
    missing_arm = dict.fromkeys(ARMS,0)
    gates = contrast.get("pairs",[contrast])
    for i in range(0,len(slots),2):
        chunk = slots[i:i+2]
        pair = dict(pair=i//2+1,order="".join("AB"[ARMS.index(s["arm"])] for s in chunk),
                    history={s["arm"]:[obs[j]["session"] for j in s["history"]] for s in chunk})
        denied = set(contrast["reasons"])
        rows = {}
        for s in chunk:
            arm = s["arm"]
            r = obs[s["index"]] if "index" in s else None
            pair[arm+"_session"] = r["session"] if r else None
            if not r or r["reasons"]:
                missing_arm[arm] += 1
                denied.update(r["reasons"] if r else ["MISSING_SLOT"])
            else:
                rows[arm] = r
        decision = "PROHIBITED"
        if not denied and contrast["decision"]!="PROHIBITED":
            g = gates[i//2]
            require(g["sessions"]==[rows[a]["session"] for a in ARMS],"PAIR_ORDER")
            left,right = [rows[a]["key"] for a in ARMS]
            verdict = next((m for m in g["metrics"] if tuple(m["key"])==left==right),None)
            if verdict and verdict["decision"]!="PROHIBITED":
                decision = verdict["decision"]
                pair.update({a:rows[a]["value"] for a in ARMS})
            else:
                denied.update(verdict["reasons"] if verdict else ["TASK_MAPPING"])
        if decision=="PROHIBITED" and not denied:
            denied.add("PROHIBITED")
        pair.update(decision=decision,reasons=sorted(denied))
        pairs.append(pair)
    effect = effects(pairs,key,threshold)
    eligible = sum(not r["reasons"] for r in obs)
    return dict(metric=key,task=task,point=point,**policy_row,observations=obs,arms=arms,
                eligible=eligible,excluded=len(obs)-eligible,missing_by_arm=missing_arm,
                pairs=pairs,effect=effect,decision="PROHIBITED" if not effect["complete"] else
                "QUALIFIED" if effect["incomplete"] or any(p["decision"]=="QUALIFIED" for p in pairs)
                else "DIRECT")


def analyze(store,name,intent,*,head=None,metric=None,task=None,point=None,threshold=None):
    require(intent in gate.ALLOWED,"declare intent")
    base = dict(schema="mrubyc-profiler/statistics/1",experiment=name,intent=intent,
                decision="PROHIBITED",series=[],scope="host functional only",
                limitations=["NO_TARGET_TIMING","NO_OVERALL_CLAIM","DESCRIPTIVE_ONLY"])
    store = Path(store)
    if intent=="overhead":
        require(name=="pair" and not any((head,metric,task,point,threshold is not None)),"use pair overhead alone")
        g = gate.overhead(store/"pair-off",store/"pair-summary")
        return dict(base,controls=g["controls"],reasons=g["reasons"])
    require(metric is None or metric in validation.MVP,"unknown metric")
    if threshold is not None:
        require(metric and policy(metric)["direction"] in ("lower","higher") and
                type(threshold) in (int,F) and threshold>=0,"nonnegative directional threshold required")
    v = validation.validate(store,name,head)
    base.update(head=v.get("head"),dimensions=v["dimensions"],findings=v["findings"],
                reasons=[f["code"] for f in v["findings"]])
    if v["dimensions"]["evidence"]!="valid":
        return base
    spec = ex.journal(store,name,head=v["head"],structural=True)["manifest"]
    attempts = v["attempts"]
    slots = arrange(schedule(spec),attempts)
    denied = exclusions(v)
    g = gate.arms(v,intent)
    failed = sum(t["terminal"] in ("failed","interrupted","incomplete") for t in attempts)
    base.update(order=spec["order"],workload=v["workload"],phase=v["phase"],slots=slots,
                planned=len(slots),attempted=len(attempts),completed=v["completed"],failed=failed,
                replaced=sum(max(0,len(s["history"])-1) for s in slots),
                attempts=[{k:x for k,x in t.items() if k not in ("metrics","metadata")} for t in attempts],
                gate=g["decision"],reasons=g["reasons"])
    base["alerts"] = [dict(session=t["session"],metric=m["row"]["id"],value=m["row"]["value"],
                           warning="FUNCTIONAL_FAILURE_NO_COMPARISON")
                      for t in attempts for m in t["metrics"]
                      if m["row"]["id"] in ("alloc.errors","alloc.failures","task.exceptions")
                      and m["validity"]=="valid" and m["row"].get("value")]
    if failed:
        base["limitations"].append("SURVIVOR_BIAS_POSSIBLE")
    if g["decision"]=="QUALIFIED":
        base["limitations"].append("QUALIFIED_CONTRAST")
    tasks = sorted({r["key"] for t in attempts for r in t.get("metadata",{}).get("tasks",[])})
    for k,m in validation.MVP.items():
        if metric and k!=metric:
            continue
        for subject in ((tasks or [task or "unknown"]) if m["scope"]=="task" else [None]):
            if task and task!=subject:
                continue
            for cut in (("open","close") if k.startswith("heap.") else ("run",)):
                if point and point!=cut:
                    continue
                base["series"].append(series(v,slots,denied,g,k,subject,cut,threshold))
    require(base["series"],"no matching metric, point or task")
    levels = {s["decision"] for s in base["series"]}-{"PROHIBITED"}
    base["tradeoffs"] = [dict(metric=s["metric"],task=s["task"],point=s["point"],
                              direction=s["effect"]["direction"],
                              median_delta=s["effect"]["paired_difference"]["median"],unit=s["unit"],
                              pair_ids=[p["pair"] for p in s["pairs"] if not p["reasons"]])
                         for s in base["series"] if s["effect"].get("direction") in ("favorable","adverse")]
    if levels:
        base["decision"] = "QUALIFIED" if "QUALIFIED" in levels else "DIRECT"
    return base


def cli(args):
    require(not any((args.path,args.other,args.other_session,args.other_head,args.other_id,args.session,
                     args.review,args.log,args.basis,args.metrics,args.unavailable,args.kind,args.out,args.plan)),
            "statistics requires one scheduled journal or static pair")
    arm = args.arm if args.command=="summarize" else None
    if arm:
        require(not args.intent and args.threshold is None and args.view not in ("pairs","uncertainty"),
                "use analyze for contrasts")
    data = analyze(args.store,args.id,args.intent or ("repeat" if arm else None),head=args.head,
                   metric=args.metric,task=args.task,point=args.point,threshold=args.threshold)
    if arm:
        data.update(arm=arm,intent="description")
        data.pop("gate",None)
        data.pop("tradeoffs",None)
        data["reasons"] = [f["code"] for f in data["findings"]]
        for row in data["series"]:
            for k in ("pairs","effect","decision","missing_by_arm"):
                row.pop(k)
            row["observations"] = [x for x in row["observations"] if x["arm"]==arm]
            row["summary"] = row.pop("arms")[arm]
            row["eligible"] = row["summary"]["n"]
            row["excluded"] = len(row["observations"])-row["eligible"]
        data["decision"] = "DESCRIPTIVE" if any(r["eligible"] for r in data["series"]) else "UNAVAILABLE"
    if args.json:
        print(json.dumps(data,sort_keys=True,allow_nan=False,indent=2))
    else:
        print(args.id,arm or args.intent,data["decision"],data["scope"],*data["reasons"])
        print(*data["limitations"],*[f["code"] for f in data.get("findings",[])])
        for alert in data.get("alerts",[]):
            print("warning",alert)
        if "controls" in data:
            print("static controls",data["controls"])
        if "attempts" in data:
            print("scheduled",data["planned"],"attempts",data["attempted"],"completed",data["completed"],
                  "failed",data["failed"],"replaced",data["replaced"])
            for t in data["attempts"]:
                if t["terminal"]!="successful":
                    print(t["session"],t["terminal"],*[f["code"] for f in t["findings"]])
        for row in data["series"]:
            print(row["metric"],row["task"] or "-",row["point"],row["unit"],row["population"],
                  row["direction"],"eligible",row["eligible"],"excluded",row["excluded"])
            if arm:
                print(row["summary"])
            else:
                e = row["effect"]
                print(row["decision"],"pairs",e["complete"],"missing",e["incomplete"],
                      *sorted({c for p in row["pairs"] for c in p["reasons"]}))
                if e["complete"]:
                    print("matched medians A B",*[e["matched"][a]["median"] for a in ARMS],
                          "median delta",e["paired_difference"]["median"],
                          "up/down/equal",e["increased"],e["decreased"],e["unchanged"],
                          e.get("direction",""),"threshold met",e.get("practical","n/a"))
                if args.view=="uncertainty":
                    print(e["uncertainty"],e.get("paired_difference",{}))
                if args.view=="pairs":
                    for p in row["pairs"]:
                        print(json.dumps(p,sort_keys=True))
            for obs in row["observations"]:
                if args.view=="observations" or args.view=="exclusions" and obs["reasons"]:
                    print(obs["session"],obs["arm"],obs["value"],*obs["reasons"])
    return int(data["decision"] in ("PROHIBITED","UNAVAILABLE"))

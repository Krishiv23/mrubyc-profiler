"""Comparison decisions only. Inputs are fresh validation results in trusted memory."""
from profile_validation import ERRORS, ex, fp, pc, report, require
import compat

RUNTIME = {"assertions","diagnostics","ndebug","override","external_debug"}
DERIVED = {"manifest","elf"}
ALLOWED = {
    "repeat": set(),
    "runtime": DERIVED | RUNTIME,
    "application": DERIVED | {"inputs","workload","scenario"},
    "scaling": DERIVED | {"inputs","workload","scenario"},
    "implementation": DERIVED | {"inputs","runtime"},
    "overhead": DERIVED | {"inputs"},
}
ACTIONS = {
    "RUNTIME_DRIFT":"Rebuild with matching diagnostics and assertions or declare runtime intent.",
    "NO_VARIATION":"Supply evidence of the intended change.",
    "BUILD_DRIFT":"Match tools, flags and all inputs outside the declared factor.",
    "SCENARIO":"Supply reviewed workload equivalence or an explicit scaling contrast.",
    "REPLAY":"Use distinct original executions, never a replay as a repetition.",
    "CLOCK":"Use the same assured clock and boundary.",
    "PAIR_REQUIRED":"Use matched PAIR brackets from the same revision.",
    "SYNTHETIC_CLOCK":"No target timing conclusion is supported.",
    "EXECUTION":"Require successful observed execution and workload completion.",
    "PROVENANCE":"Restore and verify all mandatory inputs and capture joins.",
    "COVERAGE":"Require equivalent instrumentation, no loss and unambiguous owners.",
    "DUPLICATE":"Select distinct tokens and raw observations.",
    "ORIGIN":"Match the execution environment.",
    "INCOMPLETE":"Finish both arms or select two successful attempts.",
    "METRIC":"Select measured rows with matching subject, point and coverage.",
    "REVIEW":"Bind reviewed controls and expected outcomes to both measurements.",
    "POLICY":"Match catalogue, target, window, capabilities and task mapping.",
    "MISSING_PAIR":"No admitted physical PAIR results. Do not estimate overhead.",
}


def logical(item):
    return dict(item["metadata"], records=[m["row"] for m in item["metrics"]])


def result(intent, reasons, metrics, sessions):
    eligible = {r["decision"] for r in metrics} - {"PROHIBITED"}
    decision = "PROHIBITED" if reasons or not eligible else (
        "DIRECT" if eligible=={"DIRECT"} else "QUALIFIED")
    return dict(schema="mrubyc-profiler/comparison/1", intent=intent, sessions=sessions,
                allowed_build_changes=sorted(ALLOWED[intent]), decision=decision,
                reasons=sorted(set(reasons)), metrics=metrics,
                actions={k:ACTIONS[k] for k in sorted(set(reasons))},
                scope="host functional observations only" if eligible else "no contrast")


def compare(left, a, right, b, intent, review=None):
    """a/b index attempts, including failures. Review is an explicit external attestation."""
    require(intent in ALLOWED, "unknown intent")
    x,y = left["attempts"][a], right["attempts"][b]
    sessions = [x["session"],y["session"]]
    reasons = []
    if not all(r["inputs_checked"] and all(r["dimensions"][k]=="valid" for k in
               ("ledger","build","evidence","workload")) for r in (left,right)):
        reasons.append("PROVENANCE")
    if sessions[0]==sessions[1] or x["raw_sha256"]==y["raw_sha256"]:
        reasons.append("DUPLICATE")
    if x["origin"] != y["origin"]:
        reasons.append("ORIGIN")
    if any(t["method"] in ("native-replay","target-replay") for t in (x,y)):
        reasons.append("REPLAY")
    if any(t["method"]!="native-exec" or t["origin"]!="native" for t in (x,y)):
        reasons.append("EXECUTION")
    for t in (x,y):
        d = t["dimensions"]
        if t["terminal"]!="successful" or any(d.get(k)!="valid" for k in
                ("execution","session","functional","capture","origin")):
            reasons.append("EXECUTION")
        if d["coverage"]!="valid" and any(f["code"] in ("LOSS","ATTRIBUTION")
                                          for f in t["findings"]):
            reasons.append("COVERAGE")
    if intent=="overhead":
        reasons.append("PAIR_REQUIRED")
    if not x["metrics"] or not y["metrics"]:
        return result(intent,reasons or ["INCOMPLETE"],[],sessions)
    u,v = logical(x),logical(y)
    if any(s["build"]["workload"]!=r["workload"]["sha256"] or s["session"]!=t["session"]
           for r,s,t in ((left,u,x),(right,v,y))):
        reasons.append("PROVENANCE")
    for field in ("catalogue","target","window","mode","compiled","effective","tasks"):
        if u[field]!=v[field]:
            reasons.append("POLICY")
    if u["clock"] != v["clock"]:
        reasons.append("CLOCK")
    changed = {k for k in set(u["build"])|set(v["build"])
               if u["build"].get(k)!=v["build"].get(k)}
    if changed & RUNTIME and intent!="runtime":
        reasons.append("RUNTIME_DRIFT")
    if changed - ALLOWED[intent]:
        reasons.append("BUILD_DRIFT")
    controls = [r.get("controls",{}).get(t["arm"]) for r,t in ((left,x),(right,y))]
    if not controls[0] or controls[0]!=controls[1]:
        reasons.append("BUILD_DRIFT")
    if intent=="runtime" and not changed & RUNTIME:
        reasons.append("NO_VARIATION")
    if intent in ("application","implementation","scaling"):
        if not changed.intersection({"inputs","workload","runtime"}) and (
                intent!="scaling" or left["workload"]["parameters"]==right["workload"]["parameters"]):
            reasons.append("NO_VARIATION")
        # experiment/1 cannot declare two workloads. Bind a separate caller review to both.
        expected = dict(intent=intent, measurements=[t["measurement_sha256"] for t in (x,y)],
                        workloads=[r["workload"] for r in (left,right)],
                        controls_matched=True, outcomes_verified=True)
        if not isinstance(review,dict) or fp.identity(review) != fp.identity(expected):
            reasons.append("REVIEW")
        if intent=="scaling" and (left["workload"]["parameters"]==right["workload"]["parameters"]
                                 and "workload" not in changed):
            reasons.append("SCENARIO")
    if intent=="application" and left["workload"]["parameters"]!=right["workload"]["parameters"]:
        reasons.append("SCENARIO")
    if intent not in ("application","scaling") and left["workload"]!=right["workload"]:
        reasons.append("SCENARIO")
    maps = [{report.rowkey(m["row"]):m for m in t["metrics"]} for t in (x,y)]
    metrics = []
    for key in sorted(set(maps[0])|set(maps[1])):
        pair = [m.get(key) for m in maps]
        deny = set(reasons)
        if any(not m or m["validity"]!="valid" for m in pair):
            deny.add("METRIC")
        if any(m and m["row"]["unit"]=="cycles" for m in pair):
            deny.add("SYNTHETIC_CLOCK")
        level = "PROHIBITED"
        if not deny:
            gate, details = compat.compare(u,v,key,verified=True)
            # Changed scenarios never become direct. Only a reviewed controlled description.
            if gate=="incompatible" and not (intent in ("application","scaling") and
                    set(details)<={"workload","workload schedule or inputs"}):
                deny.add("POLICY")
            else:
                level = "DIRECT" if gate=="direct" and intent=="repeat" else "QUALIFIED"
        metrics.append(dict(key=key, decision=level, reasons=sorted(deny)))
    if not reasons and all(m["decision"]=="PROHIBITED" for m in metrics):
        reasons.append("METRIC")
    return dict(result(intent,reasons,metrics,sessions), changed=sorted(changed),
                evidence=[dict(experiment=r["experiment"],head=r["head"],trust=r["dimensions"]["trust"],
                               measurement=t["measurement_sha256"]) for r,t in ((left,x),(right,y))])


def arms(validation,intent):
    if not validation["inputs_checked"] or validation["dimensions"]["ledger"]!="valid":
        return result(intent,["PROVENANCE"],[],[])
    slots = [[i for i,t in enumerate(validation["attempts"]) if t["arm"]==arm
              and t["terminal"]=="successful"] for arm in ex.ARMS]
    if validation.get("completed") != validation.get("planned") or not all(slots) or len(slots[0])!=len(slots[1]) or validation.get("phase") not in ("completed","archived"):
        return result(intent,["INCOMPLETE"],[],[])
    pairs = [compare(validation,i,validation,j,intent) for i,j in zip(*slots)]
    if len(pairs)==1:
        return pairs[0]
    worst = max((p["decision"] for p in pairs), key=["DIRECT","QUALIFIED","PROHIBITED"].index)
    return dict(schema=pairs[0]["schema"],intent=intent,decision=worst,pairs=pairs,
                reasons=sorted({r for p in pairs for r in p["reasons"]}))


def overhead(off, summary):
    """Static eligibility for the accepted matched pair, without inventing observations."""
    reasons = ["MISSING_PAIR"]
    try:
        plans = [pc.describe(p,service="B") for p in (off,summary)]
        images = [fp.manifest(p) for p in (off,summary)]
        require([m["build_id"] for m in images]==[
            "c4616e6edc4522263f4a4359aa257732b9dd40ce28ef7574254068293f3d036b",
            "34be8113adc909f3421e26e1051ed40aca4d671fe03a0e934158babe7ab88077"],"pair")
        require(all(p["experiment"]=="pair" for p in plans),"observer")
        require(images[0]["snapshot"]["original"]==images[1]["snapshot"]["original"],"revision")
        a,b = [p["expected"] for p in plans]
        require(all(a[k]==b[k] for k in ("clock","window","target")) and
                all(a["build"][k]==b["build"][k] for k in set(a["build"])-ALLOWED["overhead"]),
                "controls")
    except ERRORS:
        reasons.append("PAIR_REQUIRED")
    return dict(result("overhead",reasons,[dict(key=["PAIR",0,"run"],decision="PROHIBITED",
                reasons=reasons)],[]), controls="valid" if len(reasons)==1 else "invalid")

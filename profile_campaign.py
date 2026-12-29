"""Bounded mixed-v1 campaigns. Each child remains an ordinary single-workload journal."""
from collections import Counter
from pathlib import Path
import json
import re

import profile_analysis as stats
import profile_eligibility as gate
import profile_pipeline as pipe
import profile_validation as validation
import profile_workloads as work
from profile_pipeline import ex, fp, require

# Each row is an ABBA block. Reuse a build across blocks, never an observation.
BLOCKS = {
    "environment": ("application", "sensor-fresh", "sensor-ring"),
    "application": ("application", "fresh-64", "reuse-64"),
    "scaling": ("scaling", "fresh-32", "fresh-128"),
    "pressure": ("application", "fresh-64", "retain-64"),
    "repeat": ("repeat", "fresh-64", "fresh-64"),
}
SUITE = ("application", "scaling", "pressure")
ID = "mixed"


def plan(name):
    configured = re.fullmatch(r"repeat-(32|64|128)-(1|2|4|8)-(ab|ba|abba)", name)
    if configured:
        size, pairs, order = configured.groups()
        pairs = int(pairs)
        require(order != "abba" or pairs % 2 == 0, "ABBA needs an even pair count")
        label = "fresh-" + size
        sequence = order.upper() * (pairs // (len(order) // 2))
        steps = [dict(block="repeat", intent="repeat", pair=i//2+1,
                      arm=ex.ARMS["AB".index(role)], condition=label)
                 for i, role in enumerate(sequence)]
        return dict(schema="mrubyc-profiler/campaign/1", name=name, steps=steps,
                    conditions={label: work.definition(int(size), "fresh")}, order=order.upper())
    require(name in BLOCKS or name=="suite", "choose suite, repeat, scaling, application, pressure or environment")
    steps, conditions = [], {}
    for block in SUITE if name=="suite" else [name]:
        intent, left, right = BLOCKS[block]
        for i,role in enumerate("ABBA"):
            label = left if role=="A" else right
            strategy, variant = label.split("-")
            conditions[label] = (work.environment.definition(variant) if block == "environment"
                                 else work.definition(int(variant), strategy))
            steps.append(dict(block=block,intent=intent,pair=i//2+1,arm=ex.ARMS["AB".index(role)],
                              condition=label))
    return dict(schema="mrubyc-profiler/campaign/1",name=name,steps=steps,conditions=conditions)


def manifest(store,design,label):
    count = sum(s["condition"]==label for s in design["steps"])
    source = dict(directory=pipe.relative(store/"emitters/P"),case="benchmark")
    ref = ex.binding("native",source)
    require(fp.identity(ref["benchmark"])==fp.identity(design["conditions"][label]),
            "unexpected benchmark build")
    environmental = design["name"] == "environment"
    return dict(schema=ex.VERSION,id=ID,origin="native",
                purpose=("Environmental monitoring " if environmental else "Mixed v1 ")+label,
                hypothesis=("All stages match the sensor, moving-average, alarm and telemetry oracle"
                            if environmental else "All repeated five-task outputs match the declared integer oracle"),
                workload=work.workload(ref),baseline=ref,candidate=ref,
                runs=count//2, order=design.get("order", "ABBA" if count==4 else "AB"),
                reproduce=f'python3 -B profile_pipeline.py NEW_ROOT {design["name"]} bench-prepare')


def safe_root(path):
    root = Path(path).resolve()
    require(Path.cwd()==ex.ROOT and not Path(path).is_symlink() and root!=ex.ROOT
            and root.is_relative_to(ex.ROOT) and not root.is_relative_to(ex.ROOT/"firmware"),
            "use a fresh private campaign directory within the repository")
    return root


def prepare(path,name):
    root = safe_root(path)
    design = plan(name)
    root.mkdir(mode=0o700)
    pipe.put(root/"campaign.json",design)
    (root/"order").mkdir()
    prepared = {}
    for label,spec in design["conditions"].items():
        store = root/label
        (store/"emitters").mkdir(parents=True)
        work.build_native(store/"emitters/P",spec)
        doc = manifest(store,design,label)
        state = ex.journal(store,ID,dict(action="create",manifest=doc))
        prepared[label] = ex.journal(store,ID,dict(action="prepare"),head=state["head"])["head"]
    pipe.put(root/"prepared.json",prepared)
    return dict(name=name,planned=len(design["steps"]),builds=len(prepared),prepared=prepared)


def startup(root,name):
    design = plan(name)
    require(ex.read(root/"campaign.json")==design, "campaign design drift")
    prepared = ex.read(root/"prepared.json")
    require(not (root/"order").is_symlink() and set(prepared)==set(design["conditions"]),
            "incomplete preparation")
    states = {}
    for label in prepared:
        store = root/label
        require(not store.is_symlink(),"unsafe journal")
        s = ex.journal(store,ID,structural=True)
        require(ex.read(store/"mixed.00000001.json")["sha256"]==prepared[label] and
                fp.identity(s["manifest"])==fp.identity(manifest(store,design,label)),
                "campaign binding mismatch")
        states[label] = s
    return design,states


def launches(root,design,states,*,reconcile=False):
    """Check cross-store launch order without inventing new attempt dispositions."""
    cursor = 0
    seen, history = set(), []
    counts = Counter()
    for i,path in enumerate(sorted((root/"order").iterdir())):
        require(cursor<len(design["steps"]) and path.name==f"{i:04}.json","launch gap or surplus")
        step = design["steps"][cursor]
        label = step["condition"]
        attempts = states[label]["attempts"]
        j = counts[label]
        require(j<len(attempts),"missing campaign attempt")
        t = attempts[j]
        record = dict(slot=cursor,condition=label,prior=t["prior"],session=t["session"])
        require(ex.read(path)==record and t["session"] not in seen and t["method"]=="native-exec",
                "campaign order, duplicate or replay")
        seen.add(t["session"])
        counts[label] += 1
        history.append(dict(record,index=j,terminal=t["status"]))
        if t["status"]=="successful":
            cursor += 1
    if reconcile and cursor < len(design["steps"]):
        label = design["steps"][cursor]["condition"]
        state = states[label]
        # The parent campaign lock is held. An active journal start without
        # an order record can only precede execute; require absence of issue.
        if state["phase"] == "active" and all(
            len(s["attempts"]) == counts[k] + int(k == label) for k, s in states.items()
        ):
            t = state["attempts"][-1]
            location = ex.local(t["capture"])
            require(location == root/label/"ledger"/t["session"] and t["method"] == "native-exec"
                    and t["session"] not in seen
                    and not any((location / f).exists() for f in
                                ("issued", "application.raw", "attempt.raw", "receipt.json", "failure.json")),
                    "unassociated start has unexpected evidence")
            pipe.put(root/"order"/f"{len(history):04}.json",
                     dict(slot=cursor,condition=label,prior=t["prior"],session=t["session"]))
            return launches(root,design,states)
    require(all(counts[k]==len(s["attempts"]) for k,s in states.items()),
            "unassociated start, retain store and inspect before any further execution")
    return history,cursor


def progress(design,history,cursor):
    return dict(name=design["name"],planned=len(design["steps"]),attempted=len(history),
                completed=cursor,builds=len(design["conditions"]),
                failed=sum(t["terminal"] in ("failed","interrupted","incomplete") for t in history),
                replaced=len(history)-len({t["slot"] for t in history}),
                launches=history)


def run(path,name,*,stop=None):
    root = safe_root(path)
    with pipe.locked(root):
        design,states = startup(root,name)
        history,cursor = launches(root,design,states)
        while cursor<len(design["steps"]):
            if stop is not None and stop():
                return dict(progress(design,history,cursor), stopped=True)
            label = design["steps"][cursor]["condition"]
            store = root/label
            state = states[label]
            require(state["phase"]=="prepared", "campaign paused, inspect child and explicitly resume")
            with pipe.locked(store) as ops:
                pipe.verify_history(store,state)
                active = pipe.begin(store,ID,ops,state["head"])
                t = active["attempts"][-1]
                pipe.put(root/"order"/f"{len(history):04}.json",
                         dict(slot=cursor,condition=label,prior=t["prior"],session=t["session"]))
                states[label] = pipe.execute(store,ID,active)
            history,cursor = launches(root,design,states)
            if states[label]["phase"]=="paused":
                break
        return progress(design,history,cursor)


def cli(args):
    cmd = args.command
    require(not any((args.path,args.plan,args.out,args.kind,args.log,args.basis,args.session,
                     args.other,args.other_id,args.other_head,args.other_session,args.head,args.intent,
                     args.metric,args.metrics,args.unavailable,args.threshold is not None,args.task,
                     args.point,args.view)) and (cmd=="bench-report" or args.review is None),
            "use only --json or bench-report --review FILE")
    status = 0
    if cmd=="benchmarks":
        data = work.registry()
        if args.id!="all":
            matches = [entry for entry in data["workloads"] if entry["id"]==args.id]
            require(len(matches)==1, "unknown workload")
            data["workloads"] = matches
    elif cmd=="verify-benchmarks":
        require(args.id=="all","verify-benchmarks requires all")
        data = work.verify_original()
        data["mixed"] = verify_generated()
    elif cmd=="bench-prepare":
        data = prepare(args.store,args.id)
    elif cmd=="bench-run":
        data = run(args.store,args.id)
        status = int(data["completed"]!=data["planned"])
    else:
        data = report(args.store,args.id,args.review,cmd=="bench-review")
        if cmd=="bench-report":
            status = int(data["completed"]!=data["planned"] or
                         any(b["decision"]=="PROHIBITED" for b in data["blocks"].values()))
    if args.json or cmd=="bench-review":
        print(json.dumps(data,sort_keys=True,allow_nan=False,indent=2))
    elif cmd=="benchmarks":
        for entry in data["workloads"]:
            print(entry["id"],"v"+str(entry["version"]),entry["description"],entry["parameters"])
    elif cmd=="verify-benchmarks":
        print("verified reviewed C and linked symbols",len(data["linked"]),
              "verified mixed configurations",len(data["mixed"]))
    elif cmd=="bench-report":
        display(data)
    else:
        print(args.id,"builds",data["builds"],"planned",data["planned"],
              "completed",data.get("completed",0),"failed",data.get("failed",0))
    return status


def verify_generated():
    import tempfile
    verified = {}
    with tempfile.TemporaryDirectory() as directory:
        for label,spec in plan("suite")["conditions"].items():
            outputs = [work.generate(Path(directory)/(label+suffix),spec) for suffix in ("-1","-2")]
            require(outputs[0]==outputs[1], "non-reproducible generator")
            verified[label] = outputs[0]
    return verified


def verified(root,name):
    design,states = startup(root,name)
    history,cursor = launches(root,design,states)
    results = {}
    for k,state in states.items():
        v = validation.validate(root/k,ID,state["head"])
        require(v["inputs_checked"] and v["dimensions"]["ledger"]=="valid",
                "invalid campaign dependencies or pending execution: "+k)
        results[k] = v
    return design,progress(design,history,cursor),results


def block_positions(design,history,results,block):
    """Use global launch positions for pairing, retaining all unsuccessful starts."""
    positions = []
    for slot,step in enumerate(design["steps"]):
        if step["block"]!=block:
            continue
        events = [t for t in history if t["slot"]==slot]
        v = results[step["condition"]]
        complete = [e["index"] for e in events if e["terminal"]=="successful"]
        require(len(complete)<=1,"duplicate scheduled completion")
        positions.append((step, v, events, complete[0] if complete else None))
    return positions


def review_packet(design,summary,results):
    packet = dict(schema="mrubyc-profiler/campaign-review/1",design=fp.identity(design),
                  heads={k:v["head"] for k,v in results.items()},pairs={})
    for block in dict.fromkeys(s["block"] for s in design["steps"]):
        positions = block_positions(design,summary["launches"],results,block)
        for i in range(0,len(positions),2):
            pair = sorted(positions[i:i+2], key=lambda p:ex.ARMS.index(p[0]["arm"]))
            intent = pair[0][0]["intent"]
            if intent=="repeat" or any(j is None for _,_,_,j in pair):
                continue
            packet["pairs"][f"{block}-{i//2+1}"] = dict(
                intent=intent,measurements=[v["attempts"][j]["measurement_sha256"] for _,v,_,j in pair],
                workloads=[v["workload"] for _,v,_,_ in pair],
                controls_matched=False,outcomes_verified=False)
    return packet


def check_review(packet,review):
    """Require a separate, exact, measurement-bound review. Never infer either assertion."""
    ex.fields(review,"schema design heads pairs")
    require(set(review["pairs"])==set(packet["pairs"]), "wrong review pair set")
    for name,pair in review["pairs"].items():
        for k in ("controls_matched","outcomes_verified"):
            require(type(pair[k]) is bool,"review must use booleans")
            packet["pairs"][name][k] = pair[k]
    require(fp.identity(packet)==fp.identity(review), "stale or mismatched campaign review")


MEASURES = {
    "vm.dispatches":("vm.dispatches",None,"run"),
    "app.cycles":("app.cycles",None,"run"),
    **{k:(k,None,"run") for k in ("alloc.requested","alloc.peak","alloc.new","alloc.freed",
                                    "alloc.resizes","alloc.failures","alloc.errors")},
    **{k+"."+point:(k,None,point) for k in ("heap.live","heap.occupied","heap.free","heap.largest",
                                            "heap.holes","heap.edges","heap.fragment","heap.pressure")
       for point in ("open","close")},
    "yield.requests":("task.yields","yield","run"),
    "preempt.requests":("task.preempt","preempt","run"),
    "response.maximum":("task.response_max","preempt","run"),
}


def block_compare(positions,reviews):
    """Gate original attempts before projecting their outer ABBA roles into S3.4."""
    intent = positions[0][0]["intent"]
    pairs,roles,slots,denied = [],[],[],[]
    for i in range(0,len(positions),2):
        left,right = sorted(positions[i:i+2],key=lambda p:ex.ARMS.index(p[0]["arm"]))
        step,a,_,x = left
        _,b,_,y = right
        if x is None or y is None:
            pairs.append(gate.result(intent,["INCOMPLETE"],[],[]))
        else:
            review = reviews.get(f'{step["block"]}-{step["pair"]}')
            pairs.append(gate.compare(a,x,b,y,intent,review))
    for step,v,events,_ in positions:
        slot = dict(arm=step["arm"],history=[],position=len(slots)+1)
        reasons = stats.exclusions(v)
        for e in events:
            j = e["index"]
            slot["history"].append(len(roles))
            if e["terminal"]=="successful":
                slot["index"] = len(roles)
            roles.append(dict(v["attempts"][j],arm=step["arm"]))
            denied.append(reasons[j])
        slots.append(slot)
    verdict = max((p["decision"] for p in pairs),key=["DIRECT","QUALIFIED","PROHIBITED"].index)
    reasons = sorted({code for p in pairs for code in p["reasons"]})
    combined = dict(pairs=pairs,reasons=reasons,decision=verdict)
    projections = {k:stats.series(dict(attempts=roles),slots,denied,combined,*key,None)
                   for k,key in MEASURES.items()}
    return dict(intent=intent,decision=verdict,reasons=reasons,
                sessions=[p["sessions"] for p in pairs],metrics=projections)


def summarize(label,spec,v):
    denials = stats.exclusions(v)
    metrics = {}
    task_keys = {task+"."+suffix:("task."+suffix,task,"run") for task in work.WORK
                 for suffix in ("calls","completed","exceptions","ready_n","censored","yields","preempt")}
    for name,(key,subject,point) in {**MEASURES,**task_keys}.items():
        rows = [stats.observe(t,d,key,subject,point) for t,d in zip(v["attempts"],denials)]
        values = [r["value"] for r in rows if not r["reasons"]]
        metrics[name] = dict(unit=stats.policy(key)["unit"],**stats.describe(values,stats.policy(key)["additive"]),
                             excluded=[dict(session=r["session"],reasons=r["reasons"])
                                       for r in rows if r["reasons"]])
    attempts = []
    for t,reasons in zip(v["attempts"],denials):
        summary = {k:t[k] for k in ("session","terminal","origin","method","dimensions","findings",
                                     "raw_sha256")}
        summary.update(exclusions=reasons)
        if not reasons:
            summary.update(results=spec["expected"],measurement=t["measurement_sha256"],
                           build=t["metadata"]["build"])
        attempts.append(summary)
    return dict(head=v["head"],workload=v["workload"],label=label,attempts=attempts,
                operations_per_valid_run=spec["operations"],metrics=metrics,
                eligible=sum(not r for r in denials),excluded=sum(bool(r) for r in denials))


def report(path,name,review=None,template=False):
    root = safe_root(path)
    design,summary,results = verified(root,name)
    packet = review_packet(design,summary,results)
    if template:
        require(summary["completed"]==summary["planned"],"finish the campaign before review")
        return packet
    reviews = {}
    if review is not None:
        supplied = ex.read(review)
        check_review(packet,supplied)
        reviews = supplied["pairs"]
        summary["review_identity"] = fp.identity(supplied)
    summary.update(schema="mrubyc-profiler/campaign-results/1",origin="native",clock="synthetic",
                   scope="descriptive functional observations only",
                   limitations=["NO_TARGET_TIMING","NO_OVERHEAD","INDEPENDENCE_UNVERIFIED",
                                "NO_GENERAL_OPTIMIZATION_CLAIM"])
    if summary["failed"]:
        summary["limitations"].append("SURVIVOR_BIAS_POSSIBLE")
    summary["conditions"] = {k:summarize(k,design["conditions"][k],v) for k,v in results.items()}
    summary["blocks"] = {}
    for block in dict.fromkeys(s["block"] for s in design["steps"]):
        positions = block_positions(design,summary["launches"],results,block)
        summary["blocks"][block] = block_compare(positions,reviews)
    return summary


def display(data):
    print(data["name"],"native, synthetic clock, no STM32 timing or overhead")
    print("builds",data["builds"],"scheduled",data["planned"],"attempted",data["attempted"],
          "completed",data["completed"],"failed",data["failed"],"replaced",data["replaced"])
    for name,cond in data["conditions"].items():
        metrics = cond["metrics"]
        print(name,"eligible",cond["eligible"],"excluded",cond["excluded"],"medians")
        if cond["eligible"]:
            print("  checked outputs",next(t["results"] for t in cond["attempts"] if not t["exclusions"]))
        print("  "+", ".join(k+" "+str(metrics[k].get("median","unavailable"))
                           for k in ("alloc.requested","alloc.new","alloc.peak","heap.live.close",
                                     "heap.fragment.close","alloc.failures","vm.dispatches",
                                     "yield.requests","preempt.requests")))
    for name,block in data["blocks"].items():
        print(name,block["decision"],*block["reasons"])
        for k in ("alloc.requested","alloc.peak","alloc.new"):
            e = block["metrics"][k]["effect"]
            if e["complete"]:
                print(" ",k,"pairs",e["complete"],"median B-A",e["paired_difference"]["median"])

"""Read-only derived decisions. Never call a producer or repair a journal."""
import base64
import sys
if sys.platform != "win32":
    import fcntl
import os
import re
import subprocess
from pathlib import Path

import profile_pipeline as pipe
from profile_pipeline import ex, fp, pc, require
import report
import studio_bridge

ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
          ImportError, subprocess.SubprocessError, RecursionError, OverflowError)
CODES = {
    "broken history": "CHAIN", "unexpected journal head": "HEAD", "journal gap": "ORDER",
    "duplicate session": "DUPLICATE", "raw digest": "RAW_DIGEST",
    "build identity mismatch": "BUILD", "workload mismatch": "WORKLOAD",
    "native identity": "BUILD", "native inputs changed": "INPUT_DRIFT",
    "CRC": "CRC", "end or length": "END", "record count": "ROW_COUNT",
    "capture identity": "TOKEN", "effective policy": "POLICY",
    "definition mismatch": "DEFINITION", "duplicate record": "DUPLICATE_ROW",
    "missing required records": "MISSING_ROW", "dispatch mismatch": "DISPATCH",
    "excess calls": "DISPATCH", "pool conservation": "GEOMETRY",
    "coverage": "COVERAGE", "loss saturation": "SATURATION", "width": "WIDTH",
    "runtime": "RUNTIME", "assertions": "RUNTIME", "version or catalogue": "VERSION",
    "invalid timebase": "CLOCK", "identity": "TASK_ID", "task order": "ORDER", "load image mismatch": "LOAD",
    "unknown or malformed row": "ROW", "unknown metric": "ROW",
    "unusable result": "OUTCOME", "unassured timing": "CLOCK", "missing END": "MISSING_END"
}


def code(error, default):
    if isinstance(error, (FileNotFoundError, ImportError)) or str(error).startswith("missing or unsafe"):
        return "DEPENDENCY"
    return CODES.get(str(error), default)


def finding(out, dimension, status, reason, observed, action, metric=None):
    out["findings"].append(dict(dimension=dimension, code=reason, status=status,
        severity="error" if status == "invalid" else "warning", observed=str(observed),
        action=action, metric=metric, evidence=out.get("session", out.get("experiment"))))
    if out["dimensions"].get(dimension) != "invalid":
        out["dimensions"][dimension] = status


def classify(raw):
    """Dialect triage only. Never authenticate a diagnostic from its prefix."""
    body = raw.partition(b"\n")[2] if raw.startswith(b"BUILD ") else raw
    if raw.startswith(b"BUILD ") and not body:
        return "BUILD_ONLY"
    if body.startswith(b"REJECT "):
        return "REJECT_DEBUG" if body.startswith(b"REJECT DEBUG") else "REJECT"
    if body.startswith(b"OBS2 "):
        return "OBS2"
    if body.startswith(b"PAIR "):
        return "PAIR"
    if body.startswith(b"M2 "):
        return "M2" if b"\nEND " in body else "MISSING_END"
    if body.lstrip().startswith(b"===="):
        studio_bridge.legacy(raw)
        return "LEGACY"
    return "PARTIAL"


def inspect_unbound(raw):
    """Inspect transport evidence without admitting the sender or execution."""
    import transport

    banner, _, remainder = raw.partition(b"\n")
    body = remainder if raw.startswith(b"BUILD ") else raw
    identity = banner[6:].decode("ascii", "replace")[:80] if raw.startswith(b"BUILD ") else None
    result = dict(origin="unbound M2 import", comparison="PROHIBITED", timing="unknown",
                  build_banner=identity, findings=[])
    kind = classify(raw) if not body.lstrip().startswith(b"====") else "PARTIAL"
    if kind in {"REJECT", "REJECT_DEBUG", "OBS2", "PAIR"}:
        result.update(status="diagnostic", response=body.splitlines()[0].decode("ascii", "replace")[:160])
        why = kind
    elif kind in {"MISSING_END", "BUILD_ONLY", "PARTIAL"}:
        why = "MISSING_END" if kind != "PARTIAL" else "PARTIAL_FRAME"
        result["status"] = "incomplete"
    else:
        try:
            sid, policy, fields = transport.frame(body)
        except ValueError as error:
            result.update(status="invalid", frame_error=str(error))
            why = "CRC" if str(error) == "CRC" else "FRAME_INVALID"
        else:
            result.update(status="limited" if fields["complete"] else "incomplete",
                          session=sid, policy=policy, wire_fields=fields)
            why = "NO_CAPTURE_PLAN"
    action = {
        "NO_CAPTURE_PLAN": "Associate the original capture plan and execution evidence offline.",
        "CRC": "Retain the bytes and inspect the capture link for corruption.",
        "REJECT": "Inspect the declared admission request and original programming record.",
        "REJECT_DEBUG": "Inspect the original debug and admission policy.",
        "OBS2": "Inspect the original diagnostic plan. This is not an M2 measurement.",
        "PAIR": "Inspect the original matched overhead evidence.",
    }.get(why, "Retrieve the complete capture and check its framing.")
    result["findings"].append(dict(code=why, action=action, observed=result.get("frame_error")))
    return result


def decode(raw, expected, recipe=None):
    if recipe:
        banner = ("BUILD "+recipe+"\n").encode()
        require(raw.startswith(banner), "banner")
        raw = raw[len(banner):]
    session, = studio_bridge.aggregate(raw, expected, set(), pc.FROZEN).reports
    return session


def target_join(a, raw, ref, log, basis):
    path = ex.local(a["ledger"])
    info = ex.read(path/"plan.json")
    record = ex.read(path/"record.json")
    require(record.get("service", info["service"]) == info["service"], "service")
    require(record["elf"] == ref["expected"]["build"]["elf"] and
            record["board"] == ref["expected"]["target"]["board"] and
            record["program_verify"] == "PASS", "programming record")
    if log is not None:
        pc._check_record(info, record, log, basis)
    if (path/"attempt.raw").exists() and a["status"]!="active":
        require(pipe.evidence_bytes(path/"attempt.raw")==raw, "raw digest")
    if a.get("method") == "target-replay":
        require(fp.digest(raw) == a["evidence"]["raw"], "raw digest")
    files = [path/f for f in ("failure.json", "receipt.json") if (path/f).exists()]
    require(len(files) <= 1, "ledger conflict")
    for file in files:
        item = ex.read(file)
        require(item["raw_sha256"] == fp.digest(raw), "raw digest")
        if file.name == "receipt.json":
            require(item["record"] == fp.identity(record) and item["plan"] == fp.identity(info),
                    "receipt identity")
            session, meta = pc.split(raw,info)
            meta["review_flags"] = pc.observations(session,meta["extra"],info,record)
            require(item == dict(meta,record=fp.identity(record),plan=fp.identity(info)),
                    "target receipt mismatch")
            if session:
                require(fp.identity(ex.read(path/"session.json"))==fp.identity(session),
                        "target session drift")


def inspect_attempt(a, ref, origin, raw, checked, log, basis):
    method = a.get("method", "standalone")
    success = a["status"] == "successful"
    d = dict(capture="unknown", execution="unknown", session="incomplete", measurement="unavailable",
             timing="unknown", coverage="unknown", origin="valid", comparison="not_applicable")
    out = dict(session=a["session"], arm=a["arm"], terminal=a["status"], method=method,
               origin=origin, environment="physical" if "ledger" in a else origin,
               raw_sha256=a.get("raw_sha256"), dimensions=d, findings=[], metrics=[])
    source = ref.get("source")
    request = ref.get("request")
    out["service"] = (source.get("service") if "ledger" in a and isinstance(source,dict) else
                      "B" if method=="native-exec" else request[-1:] if isinstance(request,str) else None)
    if method=="native-exec":
        exit_match = re.search(r"returned non-zero exit status (\d+)", a.get("reason",""))
        out["process_exit"] = 0 if success else int(exit_match[1]) if exit_match else None
    if not checked:
        d["origin"]="unknown"
    if not success:
        failure = ("PROCESS_FAILED" if method=="native-exec" and
                   a.get("reason","").startswith("execution:") else "ATTEMPT_FAILED")
        finding(out, "execution", "invalid" if a["status"] == "failed" else "incomplete",
                failure if a["status"] == "failed" else "UNFINISHED",
                a.get("reason", a["status"]), "Inspect the terminal event and retry with a fresh token.")
    elif method == "native-exec":
        d["execution"] = "valid" if checked else "unknown"
    else:
        finding(out, "execution", "not_applicable", "NO_NEW_RUN", method,
                "Use the original execution record. Do not count another repetition.")
    if origin in ("native", "synthetic"):
        finding(out, "timing", "limited", "SYNTHETIC_CLOCK", origin,
                "Use only for host checks. Target timing needs reviewed B or E assurance.")
    elif log is None:
        finding(out, "origin", "unknown", "PROGRAM_UNVERIFIED", origin,
                "Supply the original programming log and any reviewed service basis.")
    try:
        if method == "native-exec":
            trace_path = ex.local(a["capture"])/"execution.log"
            if not trace_path.is_file() or trace_path.is_symlink():
                finding(out,"execution","unknown","DEPENDENCY","missing execution log",
                        "Restore the original process log.")
            trace = pipe.evidence_bytes(trace_path) if trace_path.is_file() and not trace_path.is_symlink() else b""
            if re.search(rb"Sanitizer|runtime error:|fatal error|DEADLYSIGNAL|Assertion .*failed", trace):
                finding(out, "execution", "invalid", "FATAL_LOG", "fatal process diagnostic",
                        "Investigate the native log before rerunning.")
        if "ledger" in a:
            try:
                target_join(a, raw, ref, log, basis)
            except ERRORS as error:
                finding(out,"origin","invalid",code(error,"PROGRAM"),error,
                        "Verify the original programming proof, ledger and bound.")
            finding(out,"timing","unknown" if out["service"]!="U" else "invalid",
                    "CLOCK",out["service"],"No admitted target epoch. Review B or E service evidence.")
        if not raw:
            raise ValueError("no capture")
        kind = out["dialect"] = classify(raw)
        if kind != "M2":
            if kind in ("PARTIAL","BUILD_ONLY","MISSING_END"):
                d["capture"] = "incomplete"
            if kind=="BUILD_ONLY":
                finding(out,"capture","incomplete","MISSING_END","banner without a response",
                        "Check the original request and retain the failed attempt.")
            finding(out, "session", "incomplete" if kind in ("PARTIAL","BUILD_ONLY","MISSING_END")
                    else "not_applicable", kind, kind, "Obtain a complete production M2 session.")
            return out
        expected = dict(ref["expected"], session=a["session"])
        if "ledger" in a:
            session, _ = pc.split(raw, dict(ref["ledger"], expected=expected))
        else:
            session = decode(raw, expected, ref.get("recipe") if raw.startswith(b"BUILD ") or
                             method == "native-exec" else None)
        d.update(capture="valid", session="valid" if session["complete"] else "incomplete")
        out["measurement_sha256"] = fp.identity(session)
        if success:
            require(a["measurement"] == out["measurement_sha256"], "measurement digest")
        if success and checked and d["execution"] in ("valid","not_applicable"):
            assess(out, session, method, out["service"])
    except ERRORS as error:
        finding(out, "capture", "incomplete" if not raw else "invalid", code(error,"CAPTURE"),
                error, "Check the request, raw bytes, log and reservation against the plan.")
    return out


def validate(store, name, head=None, log=None, basis=None):
    # Shared locks follow the orchestration order. Never create operations/ during inspection.
    store = Path(store)
    descriptors = []
    try:
        for directory in (store/"operations",store):
            if directory.is_dir() and not directory.is_symlink():
                fd = os.open(directory,os.O_DIRECTORY | os.O_RDONLY)
                descriptors.append(fd)
                fcntl.flock(fd,fcntl.LOCK_SH)
        return _validate(store, name, head, log, basis)
    finally:
        for fd in reversed(descriptors):
            os.close(fd)


def _validate(store, name, head, log, basis):
    d = dict(evidence="unknown", build="unknown", workload="unknown", ledger="unknown")
    out = dict(schema="mrubyc-profiler/validation/1", experiment=name, inputs_checked=False,
               dimensions=d, findings=[], attempts=[])
    try:
        state = ex.journal(store, name, structural=True)
        store = store.resolve()
        spec = state["manifest"]
        out.update(head=state["head"], phase=state["phase"], workload=spec["workload"],
                   completed=state["completed"], planned=2*spec["runs"])
        d["evidence"] = "valid"
        if head is None:
            finding(out,"trust","limited","UNPINNED","local chain",
                    "Supply an externally retained head to detect complete suffix deletion.")
        else:
            require(head == state["head"], "unexpected journal head")
            d["trust"] = "valid"
        records = [ex.read(path) for path in sorted(store.glob(name+".*.json"))]
        events = [record["event"] for record in records]
        starts = {r["event"]["session"]:r["sha256"] for r in records if r["event"]["action"]=="start"}
        raw = {e["session"]: base64.b64decode(e["raw"]) for e in events if e["action"] in ex.TERMINAL}
        tokens = {a["session"] for a in state["attempts"]}
        for path in store.glob("*.*.json"):
            if not path.name.startswith(name+"."):
                require(ex.read(path)["event"].get("session") not in tokens, "duplicate session")
        pending = (store/"operations"/state["head"]).exists() or any(store.rglob(".pending-*"))
        if pending or state["phase"]=="active":
            finding(out,"transaction","incomplete","PENDING",state["phase"],
                    "Inspect interrupted publication and reconcile separately before comparison.")
    except ERRORS as error:
        cause = code(error,"JOURNAL")
        if cause=="WORKLOAD":
            d["workload"]="invalid"
        finding(out,"evidence","invalid",cause,error,
                "Check ordered events, workload declaration and trusted head.")
        return out
    try:
        ex.validate(spec)
        d.update(build="valid", workload="valid")
        for arm in ex.ARMS:
            ref = spec[arm]
            if "ledger" in ref:
                require(not spec["workload"]["parameters"], "workload mismatch")
                bundle = ex.local(ref["source"]["bundle"])
                require(fp.digest(pipe.load_image(bundle, fp.manifest(bundle))) == ref["load"],
                        "load image mismatch")
            elif spec["origin"] == "native":
                folder = ex.local(ref["source"]["directory"])
                side = ex.read(folder/"native.json")
                flags = side["flags"]
                debug = ref["expected"]["build"]["override"]
                require([x for x in flags if x.startswith("-DMRBC_RUNTIME_DEBUG")] ==
                        ["-DMRBC_RUNTIME_DEBUG="+debug], "runtime")
                for prefix, flag in (("-O","-O1"),("-g","-g"),
                                     ("-DMRBC_PROFILE_MASK","-DMRBC_PROFILE_MASK=127"),
                                     ("-DMRBC_PROFILE_MODE","-DMRBC_PROFILE_MODE=1")):
                    require([x for x in flags if x.startswith(prefix)]==[flag],"effective policy")
                require(not any(x.startswith(("-UNDEBUG","-DNDEBUG=")) for x in flags),"runtime")
                out.setdefault("controls", {})[arm] = fp.identity(dict(
                    fixture=side["fixture"], sources=side["sources"],
                    flags=[x for x in flags if x not in ("-DNDEBUG", "-DMRBC_RUNTIME_DEBUG="+debug)]))
                if ref.get("execution") in ("mixed-v1", "environment-v1"):
                    out["controls"][arm] = fp.identity([out["controls"][arm], side["firmware"],
                                                        side["compiler"],side["mrbc"]])
                require(ref["recipe"].encode() in pipe.evidence_bytes(folder/"emitter"), "native identity")
    except ERRORS as error:
        why = code(error,"BUILD")
        finding(out,"build","unavailable" if why=="DEPENDENCY" else "invalid",why,error,
                "Restore pinned dependencies and verify source, bytecode, ELF and runtime policy.")
        d["workload"] = "unknown"
    try:
        require(not (store/"operations").is_symlink(), "unsafe operations directory")
        pipe.verify_history(store, state)
        for event in events:
            if event["action"]=="abandon":
                path = store/"ledger"/event["session"]
                require(not any((path/f).exists() for f in ("issued","attempt.raw","receipt.json",
                                                           "failure.json")), "retired token used")
        for a in state["attempts"]:
            if "capture" in a:
                ref = spec[a["arm"]]
                allowed = ("native-exec",) if "execution" in ref else (
                    ("native-replay",) if "request" in ref else ("generate","import"))
                require(a["method"] in allowed, "method mismatch")
                path = ex.local(a["capture"])
                if (path/"issued").exists():
                    require(ex.read(path/"issued")==dict(active=starts[a["session"]]), "issue record")
                elif a["status"] in ("successful","failed") or a.get("raw_sha256") not in (
                        None,fp.digest(b"")):
                    raise ValueError("unissued capture")
                if (path/"rejection").exists() and a["status"] != "active":
                    require(ex.read(path/"rejection") == dict(reason=a["reason"],status=a["status"]),
                            "negative intent mismatch")
        if d["build"] == "valid":
            ex.journal(store, name, head=state["head"])
            d["ledger"] = "incomplete" if pending or state["phase"]=="active" else "valid"
            out["inputs_checked"] = True
    except ERRORS as error:
        finding(out,"ledger","invalid",code(error,"LEDGER"),error,
                "Reconcile intent, request, token, receipt and terminal event.")
    for a in state["attempts"]:
        item = inspect_attempt(a, spec[a["arm"]], spec["origin"], raw.get(a["session"], b""),
                               out["inputs_checked"], log, basis)
        if "ledger" in a and item["dimensions"]["origin"]=="invalid":
            d["ledger"]="invalid"
            out["inputs_checked"]=False
        out["attempts"].append(item)
    return out


MVP = {k:m for k,m in report.CAT.items() if m["phase"] == "mvp"}
STATES = ("ready","running","waiting","suspended","dormant")


def timing(session, service, synthetic, reviewed_bound=None):
    """A supplied bound means externally reviewed continuity, never inferred from stamps."""
    clock = session["clock"]
    if service == "U" or clock["status"] != "ok":
        return "invalid"
    if service in ("B","E") and clock["service"] != {"B":"bounded","E":"extended"}[service]:
        return "invalid"
    if synthetic:
        return "limited"
    limit = {"B": 4294967295, "E": 84000000}.get(service)
    if not limit:
        return "invalid"
    if type(reviewed_bound) is not int or not 0 < reviewed_bound <= min(limit, clock["gap"]):
        return "unknown"
    span = next((r.get("value") for r in session["records"] if r["id"]=="app.cycles"
                 and r["status"]=="measured"), None)
    if span is None or (service=="B" and span > reviewed_bound):
        return "invalid"
    return "valid"


def assess(out, session, method, service=None):
    """Stage 1 validates shapes, widths, populations, sums, geometry and derived ratios."""
    report.validate(session)
    out["metadata"] = {k:v for k,v in session.items() if k != "records"}
    d = out["dimensions"]
    five = method == "native-exec"
    synthetic = out["origin"] in ("synthetic", "native")
    d["timing"] = timing(session, service, synthetic)
    lost = session["loss"] or session["loss_overflow"]
    d.update(measurement="valid", coverage="valid", functional="unknown")
    rows = {report.rowkey(r):r for r in session["records"]}

    def value(key, i=0, point="run"):
        row = rows.get((key,i,point), {})
        return row.get("value") if row.get("status") == "measured" else None

    if lost or not session["complete"]:
        d["measurement"]="limited"
        finding(out,"coverage","incomplete","LOSS",session["loss"],"Repeat with complete coverage.")
    if d["timing"] in ("invalid","unknown"):
        finding(out,"timing",d["timing"],"CLOCK",session["clock"]["status"],
                "Check continuity, source and the reviewed B window or E service gap.")
    if session["outcome"] != "normal":
        finding(out,"functional","invalid","OUTCOME",session["outcome"],"Inspect scheduler return.")
    if value("vm.unmatched") or any(t["key"]=="unknown" for t in session["tasks"]):
        finding(out,"coverage","limited","ATTRIBUTION","unknown owner",
                "Review lifetime registration, matching and slot capacity.")
    if five:
        ok = ([t["key"] for t in session["tasks"]] == list(pc.WORK)
              and value("vm.unmatched")==0 and value("vm.dispatches")
              and all(value("task.completed",i)==1 and value("task.exceptions",i)==0
                      and value("task.calls",i) for i in range(1,6)))
        if not ok:
            finding(out,"functional","invalid","COMPLETION","five-task contract failed",
                    "Check creation order, paired calls, single completions and exceptions.")
        elif d["functional"] != "invalid":
            d["functional"] = "valid"
    if five and ("alloc" in session["effective"] and
                 None in (value("alloc.failures"),value("alloc.errors"))):
        finding(out,"functional","unknown","ALLOCATOR","unverified allocation outcome",
                "Check accounting overflow and allocation failures.")
    if value("alloc.failures") or value("alloc.errors"):
        finding(out,"functional","invalid","ALLOCATOR","allocation failure or accounting error",
                "Investigate exhaustion, pool replacement and the closing walk.")

    out["inactive"] = sorted(k for k,m in MVP.items() if m["cap"] not in session["effective"])
    for key,row in sorted(rows.items()):
        name,i,point = key
        status = row["status"]
        verdict = {"measured":"valid", "partial":"limited", "missing":"incomplete",
                   "disabled":"not_applicable","unsupported":"not_applicable"}.get(status,status)
        why = "OVERFLOW" if row.get("reason")=="overflow" else status.upper()
        if status == "measured":
            if row["unit"] == "cycles" and d["timing"] != "valid":
                verdict,why = d["timing"], "SYNTHETIC_CLOCK" if d["timing"]=="limited" else "CLOCK"
            if row["unit"] == "ticks":
                verdict,why = "limited","TICK_CONTINUITY"
            if i and session["tasks"][i-1]["key"] == "unknown":
                verdict,why = "limited","ATTRIBUTION"
            if name == "alloc.peak" and (value("alloc.errors") != 0 or
                                         value("heap.live",0,"open") is None or
                                         value("heap.live",0,"close") is None):
                verdict,why = "invalid","PEAK_INPUT"
            if name == "task.response_n":
                requests = [value("task."+k,i) for k in ("yields","preempt","slice")]
                if None not in requests and row["value"] > sum(requests):
                    verdict,why = "invalid","REQUEST_COUNT"
            if five and name in ("task."+s for s in STATES):
                states = [value("task."+s,i) for s in STATES]
                if None not in states and value("app.cycles") != sum(states):
                    verdict,why = "invalid","RESIDENCE"
        if name=="vm.changes" and status=="measured" and value("vm.unmatched") is None:
            verdict,why = "invalid","PAIR_COVERAGE"
        if name.endswith("_max"):
            n = value(name[:-3]+"n",i)
            if status=="unavailable" and n:
                verdict,why = "invalid","POPULATION"
        if name=="vm.changes" and status=="partial":
            if (not value("vm.unmatched") or row["expected"] != (value("vm.dispatches") or 0)-1
                    or row["value"] > row["seen"]):
                verdict,why = "invalid","PAIR_COVERAGE"
        if verdict in ("invalid","incomplete","limited") and why not in ("SYNTHETIC_CLOCK","ATTRIBUTION"):
            finding(out,"coverage","limited",why,row.get("reason",status),
                    "Check the source population, validity flags and instrumentation.",key)
        if verdict in ("invalid","incomplete") or status=="partial" or lost:
            d["measurement"] = "limited"
        out["metrics"].append(dict(row=row, validity=verdict, code=why))
    # An impossible population also defeats its dependent maximum.
    bad = {report.rowkey(m["row"]) for m in out["metrics"] if m["validity"]=="invalid"}
    for metric in out["metrics"]:
        key, subject, point = report.rowkey(metric["row"])
        if key.endswith("_max") and (key[:-3]+"n",subject,point) in bad:
            metric.update(validity="invalid",code="POPULATION")


def cli(args):
    import json
    import profile_eligibility as gate

    def read(path):
        return pipe.evidence_bytes(path) if path is not None else None

    require(args.path is None, "unexpected positional path")
    require(not args.metric or args.metric in MVP or args.metric=="PAIR","unknown metric")
    if args.command=="validate":
        require(not any((args.intent,args.other,args.other_id,args.other_head,args.other_session,args.review)),
                "comparison options require compare")
    if args.command == "compare" and args.intent=="overhead":
        require(args.id=="pair" and not any((args.session,args.head,args.other,args.review)),
                "use TARGET_DIRECTORY pair compare --intent overhead")
        data = gate.overhead(args.store/"pair-off",args.store/"pair-summary")
        status = 1
    else:
        data = validate(args.store,args.id,args.head,read(args.log),read(args.basis))
        if args.command=="compare":
            require(args.intent,"declare --intent")
            if args.other:
                other = validate(args.other,args.other_id,args.other_head)
                require(args.session and args.other_session, "supply both session tokens")
                def index(result, sid):
                    matches = [i for i,t in enumerate(result["attempts"]) if t["session"]==sid]
                    require(matches, "unknown attempt or invalid journal")
                    return matches[0]
                data = gate.compare(data,index(data,args.session),other,index(other,args.other_session),
                                    args.intent,ex.read(args.review) if args.review else None)
            else:
                require(not any((args.session,args.review,args.other_head,args.other_session,args.other_id)),
                        "cross-experiment options require --other")
                data = gate.arms(data,args.intent)
            status = int(data["decision"]=="PROHIBITED")
        else:
            if args.session:
                data["attempts"] = [t for t in data["attempts"] if t["session"]==args.session]
                require(data["attempts"],"unknown attempt or invalid journal")
            status = int(data["dimensions"]["ledger"]!="valid" or not data["inputs_checked"] or not data["attempts"] or any(
                t["terminal"]!="successful" or "invalid" in t["dimensions"].values() or
                t["dimensions"]["measurement"]!="valid" for t in data["attempts"]))
    if args.json:
        print(json.dumps(data,sort_keys=True,indent=2,allow_nan=False))
    elif args.command=="compare":
        print(args.intent,data["decision"])
        for pair in data.get("pairs",[data]):
            print(*pair["sessions"],pair["decision"],pair["scope"])
            if "controls" in pair:
                print("PAIR controls",pair["controls"])
            for key,action in pair["actions"].items():
                print(key,action)
            for m in pair["metrics"]:
                if args.metrics or args.metric==m["key"][0]:
                    print(*m["key"],m["decision"],*m["reasons"])
    else:
        print(args.id,data.get("phase","unresolved"),"inputs_checked",data["inputs_checked"])
        for item in [data]+data["attempts"]:
            if "session" in item:
                print(item["arm"],item["session"],item["method"],item["terminal"])
            print(" ".join(k+"="+v for k,v in item["dimensions"].items()))
            for f in item["findings"]:
                print(f["code"],f["observed"],f["action"])
            for m in item.get("metrics",[]):
                r = m["row"]
                if args.metrics or args.metric==r["id"] or (args.unavailable and m["validity"]!="valid"):
                    print(*report.rowkey(r),m["validity"],m["code"],r.get("value","-"),r["unit"])
            if args.unavailable and item.get("inactive"):
                print("inactive",*item["inactive"])
    return status

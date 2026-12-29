"""Local Stage 3 orchestration. No device interfaces."""
import argparse
from contextlib import contextmanager
import sys
if sys.platform != "win32":
    import fcntl
import json
import os
import secrets
from pathlib import Path
import tempfile
import subprocess

import firmware_provenance as fp
import profile_capture as pc
import profile_experiment as ex
from report import require
from transport import encode


def evidence_bytes(path):
    require(path.is_file() and not path.is_symlink(), "expected regular evidence file")
    return path.read_bytes()


def schedule(spec):
    return [ex.ARMS["AB".index(key)] for key in spec["order"]] * (
        2 * spec["runs"] // len(spec["order"]))


def load_image(bundle, manifest):
    tool = manifest["observations"]["tools"]["objcopy"]
    exe = Path(tool["path"]).resolve()
    require(exe.is_relative_to(fp.IDE) and exe.name == "arm-none-eabi-objcopy"
            and fp.sha(exe) == tool["sha256"], "unverified objcopy")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "image"
        subprocess.run([exe, "-O", "binary", bundle/"firmware.elf", out], check=True)
        return out.read_bytes()


def verify_target(ref):
    """Execution readiness is stricter than offline archival inspection."""
    src = ref["source"]
    bundle = ex.local(src["bundle"])
    current = ex.binding("historical", src)
    require(fp.identity(current) == fp.identity(ref), "build or policy drift")
    root = ex.ROOT/"firmware"
    fp.verify(bundle, root, installed=True)
    manifest = ex.read(bundle/"manifest.json")
    require(fp.ruby_inputs(root, fp.tree(root)) == manifest["observations"]["ruby"],
            "source or bytecode mismatch")
    require(fp.digest(load_image(bundle, manifest)) == ref["load"], "load image mismatch")
    return bundle


def resolve(store, name, head=None):
    state = ex.journal(store, name, head=head)
    require(state["phase"] == "prepared", "experiment must be prepared")
    spec = state["manifest"]
    arm = schedule(spec)[state["completed"]]
    ref = spec[arm]
    if spec["origin"] in ("historical", "physical"):
        require(spec["workload"]["parameters"] == {}, "fixed five-task workload has no arguments")
        verify_target(ref)
    return state, arm, ref


def associate(store, name, *, head, log, basis=None, existing=None, ledger=None, record=None):
    """Join a target reservation only. Never program, receive or admit physical data."""
    state, arm, ref = resolve(store, name, head)
    require(head == state["head"] and "ledger" in ref, "expected target plan and pinned head")
    require((existing is None) != (ledger is None), "select existing or new reservation")
    require((existing is None) == (record is not None), "supply programming record only for a new reservation")
    src = ref["source"]
    if existing is None:
        existing = pc.reserve(ex.local(src["bundle"]), ledger, record, log, basis,
                              src["mask"], src["service"])
    path = Path(existing).resolve()
    sid = path.name
    key = path.relative_to(ex.ROOT).as_posix()
    ex.reservation(ref, key, sid)
    info = ex.read(path/"plan.json")
    saved = ex.read(path/"record.json")
    pc._check_record(info, saved, log, basis)
    require(saved.get("service", info["service"]) == info["service"], "record service")
    require(set(p.name for p in path.iterdir()) == {"record.json","request","plan.json"},
            "retired or ambiguous reservation")
    return ex.journal(store, name, dict(action="start", session=sid, arm=arm, ledger=key,
                      evidence=dict(method="reservation",record=fp.identity(saved),raw=None)), head=head)


def recipe(ref):
    bundle = verify_target(ref)
    m = ex.read(bundle/"manifest.json")
    c = m["configuration"]
    spec = c["profile"]
    require(spec["experiment"] in ("pair","none") and ref["ledger"]["experiment"] == spec["experiment"],
            "exclude diagnostics and overlays")
    return dict(mode=m["snapshot"]["mode"], profile=fp.profile_recipe(
        spec["name"],spec["mask"],spec["policy"],spec["experiment"]),
        flags=c["compiler_flags"], tools=ref["expected"]["build"]["tools"],
        workload=ref["expected"]["build"]["workload"], original=fp.identity(m["snapshot"]["original"]),
        mask=ref["source"]["mask"], service=ref["source"]["service"])


def inventory():
    # Include ignored generated trees in the before/after guard, never as build inputs.
    root = ex.ROOT/"firmware"
    return {str(p.relative_to(root)): fp.sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def relative(path):
    return path.resolve().relative_to(ex.ROOT).as_posix()


def rebuild(spec, arm, out):
    """Explicit reproduction. Keep the old arm immutable even if the load matches."""
    ex.validate(spec)
    require(arm in ex.ARMS and spec["origin"] in ("historical","physical"), "target arm required")
    require(spec["workload"]["parameters"] == {}, "unsupported workload parameters")
    require(Path.cwd() == ex.ROOT, "run from repository root")
    require(not out.resolve().is_relative_to(ex.ROOT/"firmware"), "output inside firmware")
    relative(out)
    intent = recipe(spec[arm])
    before = inventory()
    out.mkdir(mode=0o700)
    fp.dump(out/"intent.json",dict(arm=arm, experiment=fp.identity(spec), recipe=intent,
                                  firmware=fp.identity(before)))
    bundle = out/"bundle"
    try:
        fp.collect(bundle, intent["mode"], None, profile=intent["profile"])
        fp.verify(bundle, ex.ROOT/"firmware", installed=True)
        image = load_image(bundle, ex.read(bundle/"manifest.json"))
        with (out/"load.bin").open("xb") as stream:
            stream.write(image)
        row = dict(load_sha256=fp.digest(image),load_bytes=len(image),elf=fp.sha(bundle/"firmware.elf"),
                   manifest=fp.sha(bundle/"manifest.json"))
        fp.dump(out/"audit.json",dict(images={"bundle":row}))
        result = ex.binding(spec["origin"],dict(bundle=relative(bundle),audit=relative(out/"audit.json"),
                            mask=intent["mask"], service=intent["service"]))
        require(recipe(result) == intent, "reproduction configuration differs")
        require(inventory() == before, "firmware changed")
        fp.dump(out/"result.json",dict(binding=result,firmware=fp.identity(before),
                same_load=result["load"] == spec[arm]["load"]))
        return result
    except BaseException as error:
        fp.dump(out/"failure.json",dict(error=repr(error),firmware=fp.identity(inventory())))
        raise


def reuse(out):
    require(not (out/"failure.json").exists() and (out/"result.json").is_file(),
            "failed or interrupted build, preserve it and select a fresh destination")
    intent = ex.read(out/"intent.json")
    result = ex.read(out/"result.json")
    ref = result["binding"]
    require(ex.local(ref["source"]["bundle"]) == (out/"bundle").resolve()
            and ex.local(ref["source"]["audit"]) == (out/"audit.json").resolve()
            and fp.sha(out/"load.bin") == ref["load"] and recipe(ref) == intent["recipe"]
            and result["firmware"] == intent["firmware"], "reuse identity mismatch")
    return ref


def put(path, obj):
    data = obj if isinstance(obj,bytes) else json.dumps(obj,sort_keys=True,allow_nan=False).encode()+b"\n"
    fd = os.open(path.parent,os.O_DIRECTORY)
    try:
        ex.publish(fd,path,data)
    finally:
        os.close(fd)


@contextmanager
def locked(store):
    ops = store/"operations"
    ops.mkdir(mode=0o700,exist_ok=True)
    require(not ops.is_symlink(),"unsafe operations directory")
    fd = os.open(ops,os.O_DIRECTORY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield ops
    finally:
        os.close(fd)


def example(store, name, kind):
    if kind == "synthetic":
        ref = ex.binding(kind,dict(fixture="prototypes/stage1/fixtures/v2/summary.json"))
        refs = [ref,ref]
    else:
        if kind == "execute":
            directory = store/"emitters"
            with (store/"compiler.log").open("xb") as log:
                subprocess.run([sys.executable,"-B","tests/stage2/build_reports.py",directory,"--single"],
                               stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
            sources = [(relative(directory/p),"execute") for p in ("P","C")]
        else:
            base = os.environ.get("MRUBYC_REPLAY_DIR")
            require(base, "set MRUBYC_REPLAY_DIR to the recorded repository-relative emitter directory")
            sources = [(base,case) for case in ("eight","eight_repeat")]
        refs = [ex.binding("native",dict(directory=d,case=c)) for d,c in sources]
    return dict(schema=ex.VERSION,id=name,origin="synthetic" if kind=="synthetic" else "native",
                purpose="Exercise "+kind+" capture lifecycle",hypothesis="Both scheduled frames close",
                workload=dict(name={"synthetic":"scheduler","execute":"five","replay":"eight"}[kind],
                              parameters={},sha256=refs[0]["expected"]["build"]["workload"]),
                runs=1,order="AB",baseline=refs[0],candidate=refs[1],
                reproduce=f"python3 -B profile_pipeline.py NEW_STORE {name} create --kind {kind}")


def begin(store,name,ops,head,method=None,sid=None):
    state, arm, ref = resolve(store,name,head)
    require("ledger" not in ref,"target plans support evidence replay only")
    require(head==state["head"],"scheduled head required")
    if "execution" in ref:
        require(method is None and sid is None,"native execution cannot import")
        method = "native-exec"
    elif "request" in ref:
        method = "native-replay"
        require(sid in (None,ref["request"][:32]),"recorded token mismatch")
        sid = ref["request"][:32]
    else:
        method = method or "generate"
    sid = secrets.token_hex(16) if sid is None else sid
    pc.offline_plan(ref,sid,method,head)
    ledger = store/"ledger"
    ledger.mkdir(mode=0o700,exist_ok=True)
    require(not ledger.is_symlink(),"unsafe ledger")
    path = ledger/sid
    require(not path.exists() and sid not in {a["session"] for a in state["attempts"]},"retired token")
    start = dict(action="start",arm=arm,session=sid,method=method,capture=relative(path))
    put(ops/head,start)
    pc.reserve_offline(path,ref,method,head)
    return ex.journal(store,name,start,head=head)


def produce(store,attempt,ref,path):
    method = attempt["method"]
    if method == "generate":
        return encode(dict(ex.loads(ex.local(ref["source"]["fixture"]).read_bytes()),session=path.name))
    src = ref["source"]
    directory = ex.local(src["directory"])
    if method == "native-replay":
        return (directory/(src["case"]+".raw")).read_bytes()
    require(method=="native-exec" and directory in (store/"emitters/P",store/"emitters/C"),
            "only local single-run emitters")
    with (path/"execution.log").open("xb") as log:
        subprocess.run([directory/"emitter"],cwd=path,input=(path/"request").read_bytes(),
                       stdout=log,stderr=subprocess.STDOUT,timeout=30,check=True)
    require((path/"index.txt").read_bytes()==b"application "+(path/"request").read_bytes(),
            "native request mismatch")
    return (path/"application.raw").read_bytes()


def settle(store,name,state):
    """Finish a published decision without issuing another request."""
    attempt = state["attempts"][-1]
    path = ex.local(attempt["capture"])
    raw = (path/"attempt.raw").read_bytes() if (path/"attempt.raw").exists() else b""
    if (path/"failure.json").exists():
        failure = ex.read(path/"failure.json")
        require(not (path/"receipt.json").exists() and failure["raw_sha256"]==fp.digest(raw)
                and failure["status"] in ("interrupted","failed","incomplete"),"conflicting disposition")
        event = ex.finish(path.name,failure["status"],raw,failure["reason"])
    else:
        require((path/"receipt.json").exists(),"no committed disposition")
        event = ex.finish(path.name,"successful",raw)
    return ex.journal(store,name,event,head=state["head"])


def reject(store,name,state,reason,status="failed"):
    attempt = state["attempts"][-1]
    path = ex.local(attempt["capture"])
    require(not (path/"receipt.json").exists(),"receipt already published")
    if not (path/"rejection").exists():
        put(path/"rejection",dict(reason=reason,status=status))
    if not (path/"attempt.raw").exists():
        partial = path/"application.raw"
        put(path/"attempt.raw",partial.read_bytes() if partial.is_file() else b"")
    put(path/"failure.json",dict(status=status,reason=reason,raw_sha256=fp.sha(path/"attempt.raw")))
    return settle(store,name,state)


def complete(store,name,state):
    attempt = state["attempts"][-1]
    path = ex.local(attempt["capture"])
    ref = state["manifest"][attempt["arm"]]
    try:
        ex.journal(store,name,head=state["head"])
        raw = (path/"attempt.raw").read_bytes()
        receipt = pc.offline_receipt(path,ref,attempt["method"],attempt["prior"],raw)
    except (ValueError,KeyError,OSError,TypeError,IndexError) as err:
        return reject(store,name,state,"admission: "+str(err))
    put(path/"receipt.json",receipt)
    return settle(store,name,state)


def execute(store,name,state,raw=None):
    attempt = state["attempts"][-1]
    path = ex.local(attempt["capture"])
    ref = state["manifest"][attempt["arm"]]
    require(state["phase"]=="active" and path.name==attempt["session"],"active attempt required")
    require((raw is None)==(attempt["method"]!="import") or attempt["method"]=="native-replay",
            "wrong execution method")
    put(path/"issued",dict(active=state["head"]))
    try:
        if raw is None:
            raw = produce(store,attempt,ref,path)
    except (OSError,ValueError,subprocess.SubprocessError) as err:
        return reject(store,name,state,"execution: "+str(err))
    put(path/"attempt.raw",raw)
    return complete(store,name,state)


def replay_target(store,name,head,path,log,basis):
    """Read existing evidence only. A valid envelope still lacks physical admission."""
    state,arm,ref = resolve(store,name,head)
    require("ledger" in ref and path.name not in {a["session"] for a in state["attempts"]},
            "expected unused target reference")
    key = relative(path)
    ex.reservation(ref,key,path.name)
    info = ex.read(path/"plan.json")
    record = ex.read(path/"record.json")
    pc._check_record(info,record,log,basis)
    require(record.get("service",info["service"])==info["service"],"record service mismatch")
    raw = evidence_bytes(path/"attempt.raw")
    require(not ((path/"receipt.json").exists() and (path/"failure.json").exists()),"ledger conflict")
    for disposition in ("failure.json","receipt.json"):
        if (path/disposition).exists():
            require(ex.read(path/disposition)["raw_sha256"]==fp.digest(raw),"recorded raw mismatch")
    if (path/"receipt.json").exists():
        receipt = ex.read(path/"receipt.json")
        require(receipt["record"]==fp.identity(record) and receipt["plan"]==fp.identity(info),
                "receipt provenance mismatch")
    reason = "offline replay only, physical qualification deferred"
    try:
        pc.split(raw,info)
    except (ValueError,TypeError,KeyError,IndexError) as error:
        reason = "replay rejected: "+str(error)
    state = ex.journal(store,name,dict(action="start",arm=arm,session=path.name,ledger=key,
                       evidence=dict(method="target-replay",record=fp.identity(record),raw=fp.digest(raw))),head=head)
    return ex.journal(store,name,ex.finish(path.name,"failed",raw,reason),head=state["head"])


def recover(store,name,ops):
    """Reconcile at most one unfinished slot. Never invoke a producer here."""
    state = ex.journal(store,name,structural=True)
    intent = ops/state["head"]
    if state["phase"] == "prepared" and intent.is_file():
        start = ex.read(intent)
        sid = start["session"]
        path = store/"ledger"/sid
        require(relative(path)==start["capture"] and path.name==sid,"orphan path")
        require(not any((path/f).exists() for f in
                        ("issued","attempt.raw","receipt.json","failure.json")),
                "orphan has evidence of issue, manual review required")
        # Token creation may have stopped halfway. No request may be issued.
        return ex.journal(store,name,dict(action="abandon",session=sid,arm=start["arm"],
                          reason="interrupted before association"),head=state["head"])
    if state["phase"] != "active":
        checked = ex.journal(store,name)
        verify_history(store,checked)
        return checked
    attempt = state["attempts"][-1]
    if "capture" not in attempt:
        require("ledger" in attempt, "unmanaged attempt, inspect original journal")
        raw_path = ex.local(attempt["ledger"])/"attempt.raw"
        raw = raw_path.read_bytes() if raw_path.is_file() else b""
        event = ex.finish(attempt["session"],"interrupted",raw,"unresolved target evidence")
        return ex.journal(store,name,event,head=state["head"])
    path = ex.local(attempt["capture"])
    require(path == store/"ledger"/attempt["session"],"unexpected ledger")
    if (path/"failure.json").exists() or (path/"receipt.json").exists():
        return settle(store,name,state)
    if (path/"attempt.raw").exists():
        # A partial native output from a failed process must never become success
        # if the host died during negative publication.
        if (path/"rejection").exists():
            decision = ex.read(path/"rejection")
            return reject(store,name,state,decision["reason"],decision["status"])
        require(ex.read(path/"issued")==dict(active=state["head"]),"unbound raw capture")
        return complete(store,name,state)
    if (path/"rejection").exists():
        decision = ex.read(path/"rejection")
        return reject(store,name,state,decision["reason"],decision["status"])
    return reject(store,name,state,"no published capture after association","interrupted")


def verify_history(store,state):
    for attempt in state["attempts"]:
        if "capture" not in attempt:
            continue
        path = ex.local(attempt["capture"])
        require(path==store/"ledger"/attempt["session"], "foreign ledger")
        intent = ex.read(store/"operations"/attempt["prior"])
        require(intent==dict(action="start",arm=attempt["arm"],session=attempt["session"],
                method=attempt["method"],capture=attempt["capture"]), "intent mismatch")
        if attempt["status"]=="active":
            continue
        require(fp.sha(path/"attempt.raw")==attempt["raw_sha256"],"capture hash")
        if attempt["status"]!="successful":
            require(not (path/"receipt.json").exists(),"conflicting terminal receipt")
            require(ex.read(path/"failure.json")==dict(reason=attempt["reason"],
                    status=attempt["status"],raw_sha256=attempt["raw_sha256"]), "failure mismatch")


def dispatch(args):
    store,name,cmd = args.store.resolve(),args.id,args.command
    ex.identifier(name)
    relative(store)
    require(Path.cwd()==ex.ROOT, "run from repository root")
    require(store!=ex.ROOT and not store.is_relative_to(ex.ROOT/"firmware"),"private project store required")
    if args.path is not None:
        require(cmd in ("ingest","replay"),"unexpected positional path")
    if cmd=="create":
        require(not (args.plan and args.kind), "choose either plan or kind")
        store.mkdir(mode=0o700)
        spec = ex.read(args.plan) if args.plan else example(store,name,args.kind or "synthetic")
        return ex.journal(store,name,dict(action="create",manifest=spec))
    if cmd=="status":
        state = ex.journal(store,name,structural=True)
        state["pending_intent"] = (store/"operations"/state["head"]).exists()
        state["pending_publications"] = sorted(str(f.relative_to(store)) for f in store.rglob(".pending-*"))
        return state
    if cmd in ("inspect","verify","order","build","reuse"):
        state = ex.journal(store,name,head=args.head)
        spec = state["manifest"]
        if cmd=="order":
            return dict(order=schedule(spec),completed=state["completed"])
        if cmd=="build":
            require(args.out,"--out required")
            return rebuild(spec,args.arm,args.out)
        if cmd=="reuse":
            require(args.out, "--out required")
            ref = reuse(args.out)
            intent = ex.read(args.out/"intent.json")
            require(intent["experiment"] == fp.identity(spec) and intent["arm"] == args.arm
                    and recipe(spec[args.arm]) == intent["recipe"]
                    and ref["load"] == spec[args.arm]["load"]
                    and ref["expected"]["build"]["elf"] == spec[args.arm]["expected"]["build"]["elf"],
                    "review a differing arm or image as a new experiment")
            return ref
        if cmd=="verify":
            require(not (store/"operations"/state["head"]).exists(),"orphan intent, recover first")
            verify_history(store,state)
            for arm in ex.ARMS:
                if "ledger" in spec[arm]:
                    verify_target(spec[arm])
        return state
    with locked(store) as ops:
        if cmd=="recover":
            if args.head:
                ex.journal(store,name,structural=True,head=args.head)
            return recover(store,name,ops)
        state = ex.journal(store,name,head=args.head)
        verify_history(store,state)
        head = state["head"]
        if cmd in ("prepare","resume","archive"):
            for arm in ex.ARMS:
                if "ledger" in state["manifest"][arm]:
                    verify_target(state["manifest"][arm])
            return ex.journal(store,name,dict(action=cmd),head=head)
        if cmd=="replay":
            require(args.path and args.log,"ledger directory and --log required")
            return replay_target(store,name,head,args.path,evidence_bytes(args.log),
                                 evidence_bytes(args.basis) if args.basis else None)
        if cmd=="ingest":
            require(args.path and args.session,"input file and --session required")
            raw = evidence_bytes(args.path)
            if state["phase"]=="prepared":
                state = begin(store,name,ops,head,"import",args.session)
            require(state["phase"]=="active" and state["attempts"][-1]["session"]==args.session,
                    "wrong active session")
            return execute(store,name,state,raw)
        if cmd=="reserve":
            return begin(store,name,ops,head,"import",args.session)
        require(cmd=="run","unknown command")
        return execute(store,name,begin(store,name,ops,head))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store",type=Path)
    parser.add_argument("id")
    parser.add_argument("command",choices="report verify-report legacy resources benchmarks verify-benchmarks bench-prepare bench-run bench-review bench-report analyze summarize validate compare create prepare order inspect status verify build reuse reserve ingest run replay recover resume archive".split())
    parser.add_argument("path",nargs="?",type=Path)
    parser.add_argument("--plan",type=Path)
    parser.add_argument("--kind",choices=("synthetic","execute","replay"))
    parser.add_argument("--arm",choices=ex.ARMS,default="baseline")
    for flag in ("out","log","basis"):
        parser.add_argument("--"+flag,type=Path)
    parser.add_argument("--head")
    parser.add_argument("--session")
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--intent",choices=("repeat","runtime","application","implementation","scaling","overhead"))
    parser.add_argument("--metric")
    parser.add_argument("--task")
    parser.add_argument("--point",choices=("run","open","close"))
    parser.add_argument("--threshold",type=int)
    parser.add_argument("--view",choices=("summary","pairs","observations","exclusions","uncertainty"))
    parser.add_argument("--metrics",action="store_true")
    parser.add_argument("--unavailable",action="store_true")
    parser.add_argument("--other",type=Path)
    parser.add_argument("--other-id")
    parser.add_argument("--other-session")
    parser.add_argument("--other-head")
    parser.add_argument("--review",type=Path)
    args = parser.parse_args()
    try:
        if args.command in ("report","verify-report"):
            from profile_reporting import cli
            return cli(args)
        if args.command=="legacy":
            from profile_legacy import cli
            return cli(args)
        if args.command=="resources":
            import profile_resources as resources
            require(args.id=="plain" and not args.path and not args.intent, "use TARGET plain resources")
            data = resources.resources(args.store)
            if args.json:
                print(json.dumps(data,sort_keys=True,indent=2))
            else:
                resources.display(data)
            return 0
        if args.command.startswith("bench") or args.command=="verify-benchmarks":
            from profile_campaign import cli
            return cli(args)
        if args.command in ("analyze","summarize"):
            from profile_analysis import cli
            return cli(args)
        require(args.threshold is None and not any((args.task,args.point,args.view)), "statistics options require analyze or summarize")
        if args.command in ("validate","compare"):
            from profile_validation import cli
            return cli(args)
        result = dispatch(args)
        if args.json or "phase" not in result or args.command in ("inspect","status"):
            print(json.dumps(result,sort_keys=True,indent=2))
        else:
            print(args.id,result["phase"],"successful slots",result["completed"],"head",result["head"])
            for attempt in result["attempts"]:
                print(attempt["arm"],attempt["session"],attempt.get("method","ledger"),
                      attempt["status"],attempt.get("reason",""))
        return int(result.get("phase")=="paused" and args.command in ("run","ingest","replay","recover"))
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,subprocess.SubprocessError) as error:
        print("refused:",error,file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

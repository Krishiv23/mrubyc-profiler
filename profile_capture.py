#!/usr/bin/env python3
"""Offline sidecar and one-attempt importer. Only explicit record opens UART.

One reservation per reset. The locally reviewed programming log and gap
assurance have to precede issue of the host command. The command is a file.
A recipe banner alone never identifies a final ELF or a physical observation.
"""
import argparse
import json
from pathlib import Path
import re
import secrets
import sys

import firmware_provenance as fp
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"prototypes/stage1"))
from compat import bundle_ids
from policy import Config
from report import BITS, VERSION, CATALOGUE, require, unique, loads
from studio_bridge import aggregate

WORK = ("arithmetic", "control", "method", "yield", "preempt")
QUAL = ("TURN", "SERVICE", "TICK", "ENTER", "RETURN", "MOVE", "COMMIT", "HEARTBEAT",
        "INTENT", "BOUNDARY", "DONE")
IRQ = ("PAIR", "IRQCFG", "IRQTEST", "IRQ", "IRQBODY", "CLOCK", "EMPTY", "MSP")
# Historical images must never enter the production capture protocol.
FROZEN = frozenset({
    "a7a3b6471be93d435d1068d01c4ae27c756dabeef2ed86b05263c789c0032f93",
    "a505ce78da1411dfd4453ffcbc064d84eb6422c69e278a8616d4b96a125394ec",
    "e4b177e21c13e9120c0be51279cb0482d5f741a8d17da03adeaae9f6af746783",
})

def _caps(mask):
    require(type(mask) is int and 0 <= mask <= 127, "unknown SUMMARY mask")
    return [v for bit, v in enumerate(BITS[:7]) if mask & (1 << bit)]


def describe(bundle, mask=None, service="U"):
    ids = bundle_ids(bundle)  # includes offline verification of the complete build/1 bundle
    m = json.loads((bundle/"manifest.json").read_bytes(), object_pairs_hook=unique)
    c, obs = m["configuration"], m["observations"]
    spec = c.get("profile")
    require(spec and spec["embedded"] and ids["elf"] not in FROZEN, "no capture protocol")
    require(obs["target"] == "STM32F401xE" and not c["vm_wrapper"], "unsupported target")
    mask = spec["mask"] if mask is None else mask
    compiled, effective = _caps(spec["mask"]), _caps(mask)
    if spec["name"] in ("HOTSPOT", "TRACE"):
        require(spec["experiment"] in ("pair","probes") and mask == 0, "observation PAIR required")
    else:
        Config(spec["name"], frozenset(compiled), frozenset(effective))
    require(service in ("B", "U", "E"), "unknown timing policy")
    experiment = spec["experiment"]
    require(experiment not in ("pair","probes") or (service=="B" and mask==spec["mask"]), "unmatched trial")
    require(experiment != "qualification" or mask==127, "full diagnostic required")
    # The additional edge stimulus lives only in two temporary source copies.
    # It changes both the wire suffix and which comparisons are meaningful.
    if "Core/mrubyc/profile_latency.inc" in m["snapshot"]["inputs"]:
        require(experiment=="pair", "unexpected IRQ observer")
        experiment="latency"
    scenario = dict(order=[dict(key=k, priority=128, initial="ready", arguments=[],
                                sha256=obs["ruby"]["bench_"+k]["sha256"]) for k in WORK],
                    activation="creation-order", trigger="around-mrbc_run", window="scheduler-v1",
                    success="normal, five single completions, no exceptions or lost tasks")
    if experiment != "none":
        scenario["observer"]=experiment
    flags = c["compiler_flags"]
    opt, = [x for x in flags if x.startswith("-O")]
    build = dict(**ids, scenario=fp.identity(scenario), optimization=opt,
                 debug_info=any(x.startswith("-g") and x!="-g0" for x in flags),
                 override=c["override"], diagnostics=c["runtime_debug"], external_debug=False,
                 assertions=c["assertions"], ndebug=c["ndebug"])
    plan = dict(build=build, mode=spec["name"], compiled=compiled, effective=effective,
                target=dict(mcu="STM32F401RE", board="NUCLEO-F401RE", pool=30720, arena=30376, header=4),
                clock=dict(counter="DWT_CYCCNT", hz=84000000, width=32, tree="HSI-PLL84",
                           service="extended" if service=="E" else "bounded",
                           gap=84000000 if service=="E" else 4294967295, calibration="nominal"),
                window=scenario["window"])
    if spec["name"] == "SUMMARY":
        plan.update(schema=VERSION, catalogue=CATALOGUE)
    return dict(expected=plan, scenario=scenario, recipe=spec["recipe_id"],
                experiment=experiment, mask=mask, service=service)


def _check_record(plan, record, log, basis):
    """Check binding only. Human review still owns the truth of the attestation."""
    expected = plan["expected"]
    require(log and record.get("log_sha256") == fp.digest(log) and
            record.get("board") == expected["target"]["board"] and
            record.get("elf") == expected["build"]["elf"] and
            record.get("program_verify") == "PASS", "programming record mismatch")
    if plan["service"] != "U":
        bound = record.get("max_true_increments")
        require(type(bound) is int and 0 < bound <= expected["clock"]["gap"] and
                record.get("service") == plan["service"] and record.get("reviewed") is True and
                basis and record.get("basis_sha256") == fp.digest(basis), "no reviewed service bound")


def reserve(bundle, ledger, record, log, basis=None, mask=None, service="U"):
    info = describe(bundle, mask, service)
    _check_record(info, record, log, basis)
    sid = secrets.token_hex(16)
    require(re.fullmatch("[a-f0-9]{32}", sid) and int(sid,16), "invalid generated token")
    path = ledger/sid
    path.mkdir(mode=0o700)  # permanent collision and replay guard
    info["expected"]["session"] = sid
    fp.dump(path/"plan.json", info)
    fp.dump(path/"record.json", record)
    with (path/"request").open("xb") as out:
        out.write(f'{sid}{info["mask"]:04x}{service}\n'.encode("ascii"))
    return path


def _extra(data, keys, sid):
    lines=data.splitlines(True)
    require(len(lines)==len(keys), "missing or extra experiment output")
    result={}
    for key, line in zip(keys, lines):
        match=re.fullmatch((key+" "+sid+" "+r"([0-9a-f]{8}) ([0-9a-f]{8}) ([0-9a-f]{8})\n").encode(),line)
        require(match, "experiment framing")
        result[key]=[int(x,16) for x in match.groups()]
    return result


def split(raw, info):
    """One attempted reset, no resync onto a later report or stale preamble."""
    plan = info["expected"]
    sid = plan["session"]
    banner = ("BUILD "+info["recipe"]+"\n").encode("ascii")
    require(len(raw) <= 37200 and raw.startswith(banner), "size or recipe banner")
    body = raw[len(banner):]
    session = None
    if plan["mode"]=="SUMMARY":
        end = body.find(b"\nEND ")
        require(end>=0, "missing END")
        length = body.find(b"\n",end+1)+1
        require(0 < length <= 31488, "incomplete or oversized frame")
        frame, body = body[:length], body[length:]
        item = aggregate(frame,plan,set(),FROZEN)
        session, = item.reports
        require(info["service"] != "U" or session["clock"]["status"]!="ok", "unassured timing")
        require(session["complete"], "incomplete attempt")
        require(session["tasks"] == [dict(id=i,key=k) for i,k in enumerate(WORK,1)],
                "unexpected workload mapping")
        # Recheck compact storage and typed semantic limits with the accepted reader.
        loads(json.dumps(session,separators=(",",":")).encode())
    if plan["mode"] in ("HOTSPOT","TRACE"):
        from profile_observe import parse
        frame, marker, rest = body.partition(b"\nPAIR ")
        require(marker, "missing PAIR")
        obs = parse(frame+b"\n")
        require(obs["mode"] == plan["mode"][0] and obs["tasks"] == 5 and
                obs["token"] == info["recipe"][1:] and obs["complete"], "invalid observation coverage")
        body = b"PAIR " + rest
    keys = {"none": (), "pair": ("PAIR",), "qualification": QUAL, "latency": IRQ}
    keys["probes"] = ("PAIR","SITE","OUTPUT")
    extra = _extra(body,keys[info["experiment"]],sid)
    origin = "synthetic" if plan.get("extensions",{}).get("origin")=="synthetic" else "unverified"
    return session, dict(origin=origin, raw_sha256=fp.digest(raw),
                         m2_range=[len(banner),len(raw)-len(body)] if session else None,
                         extra=extra)


def observations(session, extra, info, record):
    """Flag inconsistent or incomplete physical candidates without losing observations.
    An empty list is never an attestation of physical execution or timing.
    """
    issues=[]
    def check(ok, why):
        if not ok:
            issues.append(why)
    def value(name, task=0):
        return rows.get((name,task))
    if session:
        rows={(r["id"],r["subject"]):r["value"] for r in session["records"]
              if r["point"]=="run" and r["status"]=="measured"}
        check(session["outcome"]=="normal" and not session["loss"] and not session["loss_overflow"],
              "outcome or observation loss")
        check(all(value("task.completed",i)==1 and value("task.exceptions",i)==0
                  and value("task.calls",i) for i in range(1,6)), "task results")
        check(value("vm.unmatched")==0 and value("vm.dispatches") and value("vm.changes") is not None,
              "dispatch coverage")
        check(not any(r["status"] in ("partial","missing","invalid") for r in session["records"]),
              "metric coverage")
        if "alloc" in session["effective"]:
            check(value("alloc.errors")==value("alloc.failures")==0,"allocator results")
        span=value("app.cycles")
        check(session["clock"]["status"]=="ok" and span, "timing unavailable")
        if span is not None and info["service"]=="B":
            check(span<=record["max_true_increments"],"observed window above reviewed bound")
        if span is not None and "state" in session["effective"]:
            for i in range(1,6):
                states=[value("task."+key,i) for key in ("ready","running","waiting","suspended","dormant")]
                check(None not in states and sum(states)==span, "state partition "+str(i))
    if "PAIR" in extra:
        cost,code,status=extra["PAIR"]
        check(code==0 and status==1 and 0<cost<=record["max_true_increments"],"pair result")
        if session:
            check(span is not None and cost<=span, "bracket outside session")
    if "SITE" in extra:
        count, low, high = extra["SITE"]
        prep, encode, transmit = extra["OUTPUT"]
        check(0 < count < 0xffffffff and 0 < low <= high <= extra["PAIR"][0], "site probe")
        check(min(prep,encode,transmit) > 0 and
              prep + encode + transmit + extra["PAIR"][0] <= record["max_true_increments"],
              "probe window above reviewed bound")
    if "IRQCFG" in extra:
        period,end,errors=extra["IRQCFG"]
        base,delayed,held=extra["IRQTEST"]
        count,shortest,longest=extra["IRQ"]
        body,ticks,gap=extra["IRQBODY"]
        inner,timer,outer=extra["CLOCK"]
        n,minimum,maximum=extra["EMPTY"]
        stack,seen,guard=extra["MSP"]
        check(period==99733 and not errors and count==end//period and count>0,
              "compare events or observer fault")
        check(0<base<held and 1024<=held<=delayed<period, "controlled mask")
        check(0<shortest<=longest<period and 0<body<period, "IRQ response")
        check(ticks>0 and 0<gap<=84000000, "tick opportunity gap")
        check(0<cost<=inner<=timer<=outer<=record["max_true_increments"] and timer<=end,
              "timer bracket")
        check(n==16 and 0<minimum<=maximum, "empty call")
        check(0<guard<=stack<8192 and 0<seen<8192 and ((stack|seen|guard)&3)==0, "MSP probe")
    if "DONE" in extra:
        start,end,turns=extra["TURN"]
        calls,maximum,high=extra["SERVICE"]
        watermark,uart,low=extra["DONE"]
        elapsed=(high<<32)|low
        check(calls and 0<maximum<=84000000 and turns and elapsed>0xffffffff and
              (start+elapsed)&0xffffffff==end and turns <= (start+elapsed)>>32 <= turns+1,
              "rollover or service discrepancy")
        check(0<watermark<8192 and uart,"stack or reporting probe")
        check(extra["BOUNDARY"]==[8,1,2],"post-session capacity or fault check")
        check(extra["ENTER"][0]==extra["RETURN"][0]==value("vm.dispatches"),"hook correspondence")
        check(extra["TICK"][0]==extra["HEARTBEAT"][0] and extra["TICK"][0]>0,
              "tick observations")
        for k in ("ENTER","RETURN","MOVE","COMMIT","HEARTBEAT","INTENT"):
            n,minimum,maximum=extra[k]
            check(0<n<0xffffffff and 0<minimum<=maximum, "probe "+k)
    return issues


def ingest(bundle, path, raw, log, basis=None):
    # One decision even on failure. A retry always gets a new host token.
    with (path/"attempt.raw").open("xb") as out:
        out.write(raw)
    try:
        info = json.loads((path/"plan.json").read_bytes(),object_pairs_hook=unique)
        trusted = describe(bundle, info["mask"], info["service"])
        require(re.fullmatch("[a-f0-9]{32}",path.name) and int(path.name,16), "token")
        trusted["expected"]["session"] = path.name
        require(fp.identity(info)==fp.identity(trusted), "mismatched reservation")
        record=json.loads((path/"record.json").read_bytes(),object_pairs_hook=unique)
        _check_record(trusted, record, log, basis)
        cmd=f'{path.name}{info["mask"]:04x}{info["service"]}\n'.encode("ascii")
        require((path/"request").read_bytes()==cmd, "altered command")
        session, meta=split(raw,trusted)
        meta['review_flags']=observations(session,meta['extra'],trusted,record)
        if session:
            with (path/"session.json").open("xb") as out:
                out.write(json.dumps(session,separators=(",",":")).encode())
        fp.dump(path/"receipt.json",dict(**meta, record=fp.identity(record), plan=fp.identity(trusted)))
        return meta
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        fp.dump(path/"failure.json",dict(error=str(error), raw_sha256=fp.digest(raw)))
        raise


def offline_plan(ref, sid, method, head):
    require(re.fullmatch("[0-9a-f]{32}", sid) and int(sid,16), "offline token")
    require(method in ("generate","native-exec","native-replay","import"), "offline method")
    return dict(schema="mrubyc-profiler/offline-reservation/1", method=method,
                experiment_head=head, binding=fp.identity(ref),
                expected=dict(ref["expected"],session=sid))


def offline_request(ref, sid):
    if "execution" in ref:
        return (sid+"007fB\n").encode()
    if "request" in ref:
        require(ref["request"][:32] == sid, "wrong replay token")
        return (ref["request"]+"\n").encode()
    return b""  # synthetic frames have no UART exchange


def reserve_offline(path, ref, method, head):
    """Use the ledger's exclusive token directory, without a programming attestation."""
    plan = offline_plan(ref,path.name,method,head)
    path.mkdir(mode=0o700)
    fp.dump(path/"plan.json",plan)
    with (path/"request").open("xb") as out:
        out.write(offline_request(ref,path.name))


def verify_offline(path, ref, method, head):
    plan = offline_plan(ref,path.name,method,head)
    actual = json.loads((path/"plan.json").read_bytes(),object_pairs_hook=unique)
    require(fp.identity(plan)==fp.identity(actual) and
            (path/"request").read_bytes()==offline_request(ref,path.name), "offline reservation mismatch")
    return plan


def decode_offline(raw, ref, plan):
    expected = plan["expected"]
    if "execution" in ref:
        require(plan["method"] == "native-exec", "native execution required")
        session, _ = split(raw, dict(expected=expected,recipe=ref["recipe"],service="B",experiment="none"))
    else:
        if "request" in ref:
            require(fp.digest(raw)==ref["raw_sha256"], "recorded capture mismatch")
            raw = raw.removeprefix(("BUILD "+ref["recipe"]+"\n").encode())
        session, = aggregate(raw,expected,set(),FROZEN).reports
    require(session["complete"] and session["outcome"]=="normal" and not session["loss"]
            and not session["loss_overflow"], "unusable result")
    require(not ref.get("request","").endswith("U") or session["clock"]["status"]!="ok",
            "unassured timing")
    return session


def offline_receipt(path, ref, method, head, raw):
    plan = verify_offline(path,ref,method,head)
    require((path/"attempt.raw").read_bytes()==raw and not (path/"failure.json").exists(),
            "offline capture conflict")
    require(not (path/"rejection").exists(), "pending negative disposition")
    if method=="native-exec":
        require((path/"application.raw").read_bytes()==raw and
                (path/"index.txt").read_bytes()==b"application "+offline_request(ref,path.name),
                "native evidence mismatch")
    session = decode_offline(raw,ref,plan)
    receipt = dict(plan=fp.identity(plan),raw_sha256=fp.digest(raw),measurement=fp.identity(session),
                   method=method,clock_origin="synthetic", eligibility="blocked")
    if ref.get("execution") in ("mixed-v1", "environment-v1"):
        from profile_workloads import check_result
        receipt["result_sha256"] = check_result(path,ref["benchmark"],path.name)
    return receipt


def record_uart(bundle, path, log, basis, port):
    """One previously reserved request, no programming, reset or retry."""
    import serial
    require(re.fullmatch("[0-9a-f]{32}",path.name) and int(path.name,16), "invalid session")
    info = describe(bundle,service="B")
    require(info["experiment"] in ("pair","probes"), "expected bounded experiment")
    info["expected"]["session"] = path.name
    require(json.loads((path/"plan.json").read_bytes(),object_pairs_hook=unique) == info, "wrong plan")
    record = json.loads((path/"record.json").read_bytes(),object_pairs_hook=unique)
    _check_record(info,record,log,basis)
    command = f'{path.name}{info["mask"]:04x}B\n'.encode()
    require(command == (path/"request").read_bytes() and not (path/"attempt.raw").exists(),
            "missing, changed or used reservation")
    banner = ("BUILD "+info["recipe"]+"\n").encode()
    for name, content in (("program.log",log),("basis.txt",basis)):
        with (path/name).open("xb") as dst:
            dst.write(content)
    with (path/"serial.raw").open("xb") as raw:
        link = serial.Serial(port=None,baudrate=115200,timeout=15,write_timeout=2)
        link.port = port
        link.dtr = link.rts = False
        try:
            link.open()
            print("Waiting for reserved BUILD banner",flush=True)
            data = link.read(len(banner))
            raw.write(data)
            raw.flush()
            require(data == banner, "unexpected BUILD banner")
            require(link.write(command) == len(command), "incomplete request")
            link.timeout = 60
            while raw.tell() <= 37200:
                chunk = link.read(min(4096,link.in_waiting or 1))
                if not chunk:
                    break
                raw.write(chunk)
                raw.flush()
                link.timeout = 2
        finally:
            link.close()
    return ingest(bundle,path,(path/"serial.raw").read_bytes(),log,basis)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("reserve","ingest","record"))
    p.add_argument("bundle",type=Path)
    p.add_argument("directory",type=Path,help="existing ledger for reserve, its token subdirectory for ingest")
    p.add_argument("input",help="programming record for reserve, raw file for ingest or UART port for record")
    p.add_argument("--log",type=Path,required=True,help="program verification log")
    p.add_argument("--basis",type=Path,help="reviewed service evidence, mandatory for B and E")
    p.add_argument("--service",choices=("U","B","E"),default="U")
    p.add_argument("--mask",type=lambda s:int(s,0))
    a=p.parse_args()
    log=a.log.read_bytes()
    basis=a.basis.read_bytes() if a.basis else None
    if a.action=="record":
        print(record_uart(a.bundle,a.directory,log,basis,a.input))
    elif a.action=="reserve":
        print(reserve(a.bundle,a.directory,json.loads(Path(a.input).read_bytes(),object_pairs_hook=unique),
                      log,basis,a.mask,a.service))
    else:
        print(ingest(a.bundle,a.directory,Path(a.input).read_bytes(),log,basis))


if __name__=="__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"attempt rejected: {error}")

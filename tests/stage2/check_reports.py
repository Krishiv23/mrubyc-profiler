"""Exercise the accepted Stage 1 host oracle on real production output bytes."""
from pathlib import Path
import hashlib
import sys
import json
from zlib import crc32

sys.path[:0] = ['.', 'prototypes/stage1', 'studio/src']
import firmware_provenance as fp
from compat import compare
from report import CAT, BITS, CATALOGUE, VERSION, MAX_JSON, loads, rowkey
from studio_bridge import aggregate, gate, legacy
from transport import decode, encode
from policy import Config
from test_bridge import ELFS, STUDIO

key = ("app.cycles",0,"run")


def host_plan(directory, side, name, cmd):
    # These are simulated observations, including the counter domain.
    cap = int(cmd[32:36],16)
    ext = cmd[36]=="E"
    debug = "-DNDEBUG" not in side["flags"]
    plan = dict(schema=VERSION,session=cmd[:32],catalogue=CATALOGUE,
                mode="SUMMARY",compiled=BITS[:7],effective=[k for i,k in enumerate(BITS) if cap & 1<<i],
                window="scheduler-v1",target=dict(mcu="host_fixture",board="none",pool=30720,arena=30048,header=4),
                clock=dict(counter="DWT_CYCCNT",hz=84000000,tree="synthetic",width=32,
                           service="extended" if ext else "bounded",gap=84000000 if ext else 4294967295,
                           calibration="nominal"),extensions=dict(origin="synthetic"))
    plan["build"]=dict(elf=side["elf"],manifest=fp.sha(directory/"native.json"),
                       inputs=fp.identity(side["firmware"]),
                       runtime=fp.identity({k:v for k,v in side["firmware"].items() if k.startswith(fp.VM)}),
                       tools=fp.identity({"cc":side["compiler"]}),
                       workload=fp.identity({k:v["sha256"] for k,v in side["ruby"].items()}),
                       scenario=fp.identity(["host-serialized-v1",name.removesuffix("_repeat")]),
                       optimization="-O1",debug_info=True,override=str(int(debug)),external_debug=False,
                       diagnostics=debug,ndebug=not debug,assertions=debug)
    return plan


def reject(call, part=None):
    try:
        call()
    except ValueError as e:
        if part:
            assert part in str(e), e
        return
    raise AssertionError("unexpectedly accepted")


def change(frame, src, dst):
    assert src in frame
    body, end = frame.rsplit(b"END ",1)
    trailer = end.split()
    body = body.replace(src,dst,1)
    return body + b"END %s %s %d %08x\n" % (trailer[0],trailer[1],len(body),crc32(body))


def verify(path, results):
    results.mkdir()
    side=json.loads((path/"native.json").read_text())
    tag=side["tag"]
    assert fp.sha(path/"emitter")==side["elf"] and tag.encode() in (path/"emitter").read_bytes()
    assert tag=="p"+fp.identity({k:v for k,v in side.items() if k not in ("tag","elf")})
    assert side["elf"] not in ELFS
    frames, seen, rows = {}, set(), {}
    attempts=(path/"index.txt").read_text().splitlines()
    for entry in attempts:
        name,cmd=entry.split()
        raw=(path/(name+".raw")).read_bytes()
        if name=="application":
            banner,raw=raw.split(b"\n",1)
            assert banner==b"BUILD "+tag.encode()
        plan=host_plan(path,side,name,cmd)
        if name in ("failed","tail_failed"):
            reject(lambda: decode(raw,plan,set()))
            assert b"END " not in raw
            continue
        record=aggregate(raw,plan,seen,ELFS)
        assert record.origin=="synthetic"
        d=record.reports[0]
        assert encode(d)==raw
        blob=json.dumps(d,separators=(",",":")).encode()
        assert len(blob)<=MAX_JSON and loads(blob)==d
        (results/(name+".json")).write_bytes(blob)
        frames[name]=record
        rows[name]={rowkey(r):r for r in d["records"]}
        lines=raw.splitlines(True)
        assert len(raw)<=31488 and max(map(len,lines))<=160 and len(rows[name])<=224
        print(name,"bytes",len(raw),"maxline",max(map(len,lines)),"logical",len(rows[name]),"json",len(blob))
        if name=="minimal":
            reject(lambda: decode(raw,plan,seen),"duplicate")
            reject(lambda: decode(raw,dict(plan,session="9"*32),set()),"capture identity")
            for i in range(len(raw)):
                reject(lambda: decode(raw[:i],plan,set()))
                r=bytearray(raw)
                r[i]^=1
                reject(lambda: decode(bytes(r),plan,set()))
            reject(lambda: decode(change(raw,b"run cycles",b"run count"),plan,set()),"definition")
            reject(lambda: decode(change(raw,b"measured 0",b"measured -1"),plan,set()),"integer")
            reject(lambda: decode(change(raw,b"measured 0",b"measured 00"),plan,set()),"integer")
            reject(lambda: decode(change(raw,b"M2 ",b"M3 "),plan,set()),"version")
            reject(lambda: decode(change(raw,b"SUMMARY",b"SUMMARY"+b"x"*160),plan,set()),"line")
            reject(lambda: decode(raw+b"x"*36000,plan,set()),"oversized")
            reject(lambda: decode(raw.replace(b"measured 0",b"measured 1",1),plan,set()),"CRC")
            reject(lambda: decode(raw,dict(plan,effective=BITS[:7]),set()),"policy")
            print("PASS malformed controls, all prefixes and one flipped bit at each byte",len(raw))
    assert len(attempts)==33 and len(seen)==31
    assert len([x for x in rows if x.startswith("effective")])==15
    assert rows["minimal"][key]["value"]==0 and rows["minimal"]["sched.idle",0,"run"]["status"]=="disabled"
    assert len(rows["eight"])==188 and rows["eight"]["task.wake_max",1,"run"]["status"]=="unavailable"
    assert {r[0] for r in rows["eight"]}=={k for k,v in CAT.items() if v["phase"]=="mvp"}
    r=rows["partial"]["vm.changes",0,"run"]
    assert (r["status"],r["seen"],r["expected"],r["value"])==("partial",7,8,7)
    assert frames["partial"].reports[0]["loss"]==1
    assert rows["full"]["heap.fragment",0,"close"]["reason"]=="no_free"
    assert rows["full"]["heap.pressure",0,"close"]["value"]==1000000
    assert rows["broken"]["alloc.peak",0,"run"]["status"]=="invalid"
    assert rows["replace"]["heap.pressure",0,"close"]["status"]=="unavailable"
    assert rows["maximum"][key]["value"]==2**64-1
    assert rows["overflow"][key]["reason"]=="overflow"
    assert rows["wide"]["alloc.requested",0,"run"]["reason"]=="overflow"
    assert frames["wide"].reports[0]["loss_overflow"]
    assert rows["cut"]["task.cycles",1,"run"]["status"]=="invalid"
    assert rows["exception"]["task.exceptions",1,"run"]["value"]==1
    for name in ("gap","unknown","overflow"):
        assert all(r["status"]=="invalid" and "value" not in r for r in rows[name].values() if r["unit"]=="cycles")
        assert rows[name]["vm.dispatches",0,"run"]["status"]=="measured"
    a=rows["application"]
    assert a["vm.dispatches",0,"run"]["value"]==20 and a["vm.unmatched",0,"run"]["value"]==0
    assert a["alloc.errors",0,"run"]["value"]==0
    assert all(a["task.completed",i,"run"]["value"]==1 for i in range(1,6))
    assert a["task.yields",4,"run"]["value"]==10 and a["task.preempt",5,"run"]["value"]==5
    assert gate(frames["eight"],frames["eight_repeat"],key)[0]=="qualified"
    assert gate(frames["eight"],frames["gap"],key)[0]=="incompatible"
    assert gate(frames["application"],legacy(STUDIO.read_bytes()),key)[0]=="incompatible"
    assert compare(frames["eight"].reports[0],frames["eight_repeat"].reports[0],key,verified=True)[0]=="direct"
    print("PASS 31 production frames, 2 interrupted sinks, 40 metric IDs, 15 effective masks, role",path.name)


if __name__=="__main__":
    assert __debug__
    dest=Path(sys.argv[2])
    dest.mkdir()
    for role in ("P","C"):
        verify(Path(sys.argv[1])/role,dest/role)

"""Independent expected values for an exact event chronology. No model under test
is used to calculate the expected timestamps, sizes or availability.
"""
import json
import shutil
import sys
from pathlib import Path

sys.path[:0]=[".", "prototypes/stage1"]
import firmware_provenance as fp
from catalogue import CAT
from report import CATALOGUE, VERSION, BITS, loads
from transport import decode,encode


def oracle():
    values={}
    def add(prefix,subject,point="run",**metrics):
        for name,val in metrics.items():
            values[prefix+name,subject,point]=val
    add("app.",0,cycles=53)
    add("vm.",0,dispatches=4,unmatched=0,changes=1)
    add("sched.",0,idle=14-10)
    # Lifetime 1 [0,53]. Calls [4,10], [16,21], [36,40]. Wake at 13.
    add("task.",1,calls=3,cycles=6+5+4,completed=1,exceptions=1,
        ready=3+2+3+5,running=5+7+6,waiting=5,suspended=3,dormant=2+12,
        ready_n=3,ready_max=5,wake_n=1,wake_max=2,censored=1,late_ticks=4-1,
        yields=2,preempt=1,slice=2,response_n=2,response_max=max(10-5,21-17))
    # Lifetime 2 [42,52], no previous wait, no request.
    add("task.",2,calls=1,cycles=49-45,completed=1,exceptions=0,
        ready=2,running=6,waiting=0,suspended=0,dormant=2,
        ready_n=1,ready_max=2,wake_n=0,wake_max=None,censored=0,late_ticks=None,
        yields=0,preempt=0,slice=0,response_n=0,response_max=None)
    # Physical extent includes one four-byte used header per block.
    # Initial used 124, free remainder, terminal used 4. Closing free
    # 164+100 (coalesced), used 516, free remainder, terminal used 68.
    for point,used,holes,edges,small in [("open",124+4,1,2,0),("close",516+68,2,3,260)]:
        free=30048-used-4*holes
        add("heap.",0,point,live=used-8,occupied=used,free=free,largest=free-small,
            holes=holes,edges=edges,pressure=used*1000000//30048,fragment=small*1000000//free)
    add("alloc.",0,requested=160+96+512+63,peak=160+96+512,new=3,freed=2,
        resizes=2,failures=0,errors=0)
    return values


def main(root,out):
    out.mkdir()
    cc=Path(shutil.which("cc")).resolve()
    inputs=fp.tree(Path('firmware'))
    fixture={p:fp.sha(Path(p)) for p in ("tests/stage2/test_values.c","tests/stage2/inventory.c",
             "tests/stage2/port.c","tests/stage2/port.h","tests/stage2/run_values.sh",
             "tests/stage2/common.sh","tests/stage0/host/main.h")}
    side=dict(elf=fp.sha(root/"injected"),tool=fp.sha(cc),inputs=inputs,fixture=fixture,
              kind="host-only deterministic hook injection with actual allocator")
    fp.dump(out/"native.json",side)
    plan=dict(schema=VERSION,session="eee00000000000000000000000000001",catalogue=CATALOGUE,
              mode="SUMMARY",compiled=BITS[:7],effective=BITS[:7],window="scheduler-v1",
              target=dict(mcu="host_fixture",board="none",pool=30720,arena=30048,header=4),
              clock=dict(counter="DWT_CYCCNT",hz=84000000,tree="synthetic",width=32,
                         service="bounded",gap=4294967295,calibration="nominal"),
              extensions=dict(origin="synthetic"),
              build=dict(elf=side["elf"],manifest=fp.sha(out/"native.json"),inputs=fp.identity([inputs,fixture]),
                         runtime=fp.identity({k:v for k,v in inputs.items() if k.startswith(fp.VM)}),
                         tools=fp.identity({"cc":side["tool"]}),workload=fixture["tests/stage2/test_values.c"],
                         scenario=fp.identity(["injected",fixture]),optimization="-O1",debug_info=True,
                         override="0",diagnostics=False,external_debug=False,assertions=False,ndebug=True))
    raw=(root/"values.raw").read_bytes()
    session=decode(raw,plan,set())
    assert encode(session)==raw and session["clock"]["status"]=="ok"
    assert session["complete"] and session["outcome"]=="exception" and not session["loss"]
    table=oracle()
    assert {k[0] for k in table}=={k for k,m in CAT.items() if m["phase"]=="mvp"}
    assert len(table)==len(session["records"])==68
    for row in session["records"]:
        key=(row["id"],row["subject"],row["point"])
        n=table.pop(key)
        expected=("unavailable","no_events",None) if n is None else ("measured",None,n)
        actual=(row["status"],row.get("reason"),row.get("value"))
        assert actual==expected,(key,actual,expected)
        print(*key,*expected)
    assert not table
    compact=json.dumps(session,separators=(",",":")).encode()
    assert loads(compact)==session
    (out/"session.json").write_bytes(compact)
    print("PASS 68 exact row value/status/reason comparisons across all 40 IDs")
    print("Synthetic timing, host geometry. No target observation.")


if __name__=="__main__":
    assert __debug__
    main(Path(sys.argv[1]),Path(sys.argv[2]))

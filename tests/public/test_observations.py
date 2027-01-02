"""OBS1 test frames are synthetic."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import zlib

import pytest

from profiler_core import firmware as fp
from profiler_core import capture
from profiler_core import observations as obs
from profiler_core import overhead as costs
from profiler_core import compiler as work
from mrubyc_profiler_studio.web import service

FIX = Path(__file__).resolve().parents[2]/"studio/samples"
TOKEN = "a"*64


def frame(rows, mode="H", cap=10, lost=0, token=TOKEN, count=2):
    header = f"OBS1 {mode} {token} {count} {cap} 1 {1000 if mode=='H' else 84000000} {len(rows)} {lost} 0 0 0\n"
    payload = (header+"".join(f"O {i} {t} {c} {x}\n" for i,(t,c,x) in enumerate(rows))).encode()
    return payload + f"END1 {len(rows)} {zlib.crc32(payload):08x}\n".encode()


def test_native_demo():
    data = obs.inspect((FIX/"native-hotspot.obs").read_bytes())
    assert data["comparison"] == "PROHIBITED" and data["timing"] == "synthetic"
    h = data["observation"]
    assert h["attributed"] == sum(row["count"] for row in h["samples"]) == h["opportunities"]
    assert {(r["task"], r["method"]) for r in h["samples"]} == {
        (1,"main"),(1,"odd_value"),(1,"accumulate"),(2,"main")}
    for row in h["samples"]:
        text = h["sources"][row["file"]].splitlines()[row["line"]-1]
        assert text.strip() and not text.startswith("#")
    t = obs.inspect((FIX/"native-timeline.obs").read_bytes())["observation"]
    assert t["complete"] and {e["event"] for e in t["events"]} >= {
        "yield","ready","sleep","slice request","preemption request","complete"}
    assert any(e.get("changed") for e in t["events"])
    assert sum(e["event"] == "complete" for e in t["events"]) == 2
    assert all(e["end"] >= e["time"] for e in t["intervals"])


def test_missing_map_and_loss():
    h = obs.parse(frame([(1,0,0),(2,1,50)],cap=2,lost=3))
    assert h["attributed"] == 0 and h["unattributed"] == 2
    assert h["opportunities"] == 5 and not h["complete"]
    assert obs.parse(frame([]))["opportunities"] == 0


def test_source_join_cross_task():
    pack = json.loads((FIX/"native-hotspot.obs").read_bytes()[len(obs.PACK):])
    m = pack["mapping"]
    blob = frame([(2,1,231),(1,0,0)],token=fp.identity(m))
    h = obs.parse(blob,m,{})
    assert h["samples"][0] == dict(task=2,file="math.rb",method="odd_value",base=227,line=3,count=1)
    assert h["attributed"] == h["unattributed"] == 1
    with pytest.raises(ValueError,match="instruction"):
        obs.parse(frame([(1,1,228)],token=fp.identity(m)),m,{})
    with pytest.raises(ValueError,match="text mismatch"):
        obs.parse(blob,m,{"math.rb":"wrong"})
    m["tasks"][0]["bytecode_sha256"] = "0"*64
    with pytest.raises(ValueError,match="identity mismatch"):
        obs.parse(blob,m,{})


@pytest.mark.parametrize("data", [
    frame([(0,0,0)]),frame([(3,1,48)]),frame([(1,3,48)]),frame([(2,0,1)]),
    frame([(1,1,0)]),frame([],lost=1),frame([],cap=2049),frame([],cap=0),
    frame([]).replace(b"OBS1",b"OBS2"),frame([])[:-1],frame([])*2,
    frame([(1,0,0)]).replace(b"O 0",b"O 2"),frame([(1,0,0)]).replace(b" 1 0 0\nEND",b" 2 0 0\nEND"),
    frame([(1,2,0)],"T"),frame([(1,0,4),(1,1,3)],"T"),frame([(1,0,4),(2,1,5)],"T"),
    frame([(1,0,0),(1,1,0),(2,2,0)],"T"),frame([(1,15,1)],"T"),frame([(1,3,1)],"T"),
    obs.PACK+b'{"mapping":[]}',obs.PACK+b'{"demo":true,"demo":false}'
])
def test_invalid(data):
    with pytest.raises(ValueError):
        obs.inspect(data)


def test_order_equal_timestamps_and_open_tail():
    rows = [(1,0,3),(1,1,3),(1,3,4),(1,2,4),(1,11,4),(2,0,5),(2,1,5),(2,7,6)]
    data = obs.parse(frame(rows,"T",len(rows),1))
    assert not data["complete"] and data["dropped"] == 1
    assert len(data["intervals"]) == 1 and data["intervals"][0]["end"] == 4
    assert data["events"][6]["changed"]
    assert not obs.parse(frame(rows,"T"))["complete"]


def test_summary_and_observation_are_distinct():
    for mode in fp.MODES[:4]:
        flags, _ = fp.profile_flags(fp.profile_recipe(mode,None,"P","pair"),"Release",{})
        assert {"MRBC_RUNTIME_DEBUG=0","NDEBUG","MRBC_EXPERIMENT_PAIR=1"} <= set(flags)
    for mode,harness in [("DIAGNOSTIC","pair"),("OFF","probes"),("TRACE","qualification")]:
        with pytest.raises(ValueError):
            fp.profile_recipe(mode,None,"P",harness)


def test_pair_and_probe_split():
    sid = "b"*32
    info = dict(recipe="p"+TOKEN, expected=dict(mode="TRACE",session=sid), experiment="probes")
    rows = [(i,c,20*i+c) for i in range(1,6) for c in (0,1,2,12)]
    raw = b"BUILD p"+TOKEN.encode()+b"\n"+frame(rows,"T",30,count=5)
    for name,a,b,c in [("PAIR",1000,0,1),("SITE",20,1,3),("OUTPUT",5,20,70)]:
        raw += f"{name} {sid} {a:08x} {b:08x} {c:08x}\n".encode()
    session, result = capture.split(raw, info)
    assert not session and result["origin"] == "unverified"
    assert not capture.observations(None,result["extra"],info,dict(max_true_increments=1200))
    assert capture.observations(None,result["extra"],info,dict(max_true_increments=1000))
    with pytest.raises(ValueError):
        capture.split(raw,dict(info,experiment="pair"))


def test_resource_and_effects(monkeypatch):
    blob = (FIX/"linked-overhead.obs").read_bytes()
    m = costs.inspect(blob)
    assert m["comparison"]=="PROHIBITED" and m["overhead"]["timing"] is None
    a,b,h,t,_ = m["overhead"]["images"]
    assert b["ram"]-a["ram"]==1608 and h["buffer"]==t["buffer"]==512*8
    assert costs.stats.change(0,15,"app.cycles")["percent"] == {"unavailable":"ZERO_BASELINE"}
    monkeypatch.setattr(costs,"image",lambda p:(p,a))
    with pytest.raises(ValueError,match="Unmatched"):
        costs.compare(["different","controls"])
    monkeypatch.setattr(capture,"describe",lambda p,service:dict(experiment="pair",name=p))
    def fake(value,plan,seen,slot):
        if value is None:
            raise ValueError("absent")
        return value
    monkeypatch.setattr(costs,"attempt",fake)
    pairs = costs.paired(["A","B"],[100,115,212,200])
    assert [r["percent"] for r in pairs["pairs"]] == [15,6]
    assert pairs["summary"]["paired_difference"]["median"] == "27/2"
    assert costs.paired(["A","B"],[None,1,3,2])["summary"]["incomplete"] == 1


def test_no_synthetic_timing(tmp_path):
    path = tmp_path/("1"*32)
    path.mkdir()
    (path/"plan.json").write_text(json.dumps(dict(expected=dict(session=path.name),mask=0)))
    (path/"request").write_bytes((path.name+"0000B\n").encode())
    (path/"record.json").write_text('{"origin":"synthetic"}')
    with pytest.raises(ValueError,match="physical"):
        costs.attempt(path,dict(expected={},mask=0),set(),1)


def test_retained_invalid_and_valid(monkeypatch,tmp_path):
    monkeypatch.setenv("MRUBYC_STUDIO_STORE",str(tmp_path))
    data = frame([(2,0,0)])
    for raw, status in [(data,"inspected"),(data[:-2],"invalid")]:
        item = service.ingest("uart",raw,"input.txt")
        assert item["status"] == status
        assert service.checked_raw(service.inspection(item["id"])) == raw


@pytest.mark.skipif(not shutil.which(os.getenv("MRBC","mrbc")),reason="needs mrbc 4")
def test_debug_compilation(tmp_path):
    tool,_ = work.compiler()
    src = b"# heading\n\ndef recurse(n)\n  n > 0 ? recurse(n - 1) : 0\nend\nrecurse(2)\n"
    raw, loc = work.generate(tool,"trial.rb",src,True)
    assert loc[1]["method"]=="recurse" and [4,4] in loc[1]["points"]
    (tmp_path/"trial.rb").write_bytes(src)
    subprocess.run([tool,"-g","-od.mrb","trial.rb"],cwd=tmp_path,check=True)
    debug = bytearray((tmp_path/"d.mrb").read_bytes())
    with pytest.raises(ValueError):
        work.validate(debug)
    debug[loc[1]["base"]+1] ^= 1
    with pytest.raises(ValueError,match="mismatch"):
        work.source_map(raw,debug,"trial.rb")


def test_reserved_uart_mock(tmp_path,monkeypatch):
    import serial
    from unittest.mock import Mock
    info = dict(recipe="p"+TOKEN,mask=0,service="B",experiment="pair",
                expected=dict(mode="OFF",build={"elf":TOKEN},target={"board":"fixture"},
                              clock={"gap":5000}))
    monkeypatch.setattr(capture,"describe",lambda *a,**k: json.loads(json.dumps(info)))
    log,basis=b"mock log",b"mock service"
    record = dict(board="fixture",log_sha256=fp.digest(log),basis_sha256=fp.digest(basis),
                  reviewed=True,service="B",max_true_increments=4000,elf=TOKEN,
                  program_verify="PASS",origin="synthetic")
    path = capture.reserve(None,tmp_path,record,log,basis,service="B")
    port = Mock(in_waiting=0)
    port.read.side_effect=[f"BUILD p{TOKEN}\n".encode(),
                           f"PAIR {path.name} 0000000a 00000000 00000001\n".encode(),b""]
    port.write.return_value=38
    monkeypatch.setattr(serial,"Serial",lambda **kwargs:port)
    result = capture.record_uart(None,path,log,basis,"mock")
    assert result["extra"]["PAIR"] == [10,0,1] and not result["review_flags"]
    assert (path/"serial.raw").read_bytes()==(path/"attempt.raw").read_bytes()
    with pytest.raises(ValueError):
        capture.record_uart(None,path,log,basis,"mock")
    port.write.assert_called_once_with((path.name+"0000B\n").encode())
    with pytest.raises(ValueError,match="physical"):
        costs.attempt(path,info,set(),1)


def test_build_configuration():
    from profiler_core import build
    assert build.valid_config("1111111")
    assert not build.valid_config("0001000")
    assert not build.valid_config("0000001")
    header = "".join(f"#define {key} 1\n" for key, _ in build.BIT_FIELDS)
    assert build.set_header_config(header, "0000000") == header.replace(" 1", " 0")
    assert build.parse_size(" 10 20 30 60 3c firmware.elf") == (10, 20, 30)


def test_annotation_cli(tmp_path):
    import sys
    sample = json.loads((FIX/"native-hotspot.obs").read_bytes()[len(obs.PACK):])
    mapping, raw, output = (tmp_path / name for name in ("map.json", "raw.txt", "out.obs"))
    mapping.write_text(json.dumps(sample["mapping"]))
    raw.write_bytes(sample["capture"].encode())
    root = FIX.parents[1]
    subprocess.run([sys.executable, root/"profiler.py", "annotate", raw, mapping,
                    "--source", root/"workloads/observe", "--output", output], check=True)
    result = obs.inspect(output.read_bytes())
    assert result["comparison"] == "PROHIBITED"
    assert result["observation"]["sources"] == sample["sources"]

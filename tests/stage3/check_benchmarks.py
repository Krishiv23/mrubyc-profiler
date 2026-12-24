"""Independent mixed-v1 suite oracle. Uses only the standard library and retained files."""
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import zlib

assert __debug__


def digest(data):
    return sha256(data).hexdigest()


def identity(data):
    return digest(json.dumps(data, sort_keys=True, separators=(",",":")).encode())


def read(path):
    return json.loads(path.read_bytes())


def calculated(n):
    arithmetic = sum(range(n*4))
    control = sum(1 if i<n else 2 for i in range(2*n))
    scores = sum(sum(range(i,i+4)) for i in range(n))
    return [arithmetic,control,scores,10,5]


def check_build(folder,kind,n):
    m = read(folder/"native.json")
    binary = (folder/"emitter").read_bytes()
    assert m["elf"]==digest(binary)
    assert m["tag"]=="p"+identity({k:v for k,v in m.items() if k not in ("tag","elf")})
    assert m["tag"].encode() in binary
    assert {"-O1","-g","-DMRBC_RUNTIME_DEBUG=0","-DNDEBUG","-DMRBC_PROFILE_MODE=1",
            "-DMRBC_PROFILE_MASK=127","-fsanitize=address,undefined"}<=set(m["flags"])
    assert m["mrbc"]["sha256"]=="ae589e7889863f1ae74268a0354e0f661675b00fa69d54f3afce3c4d0b018028"
    for task in ("arithmetic","control","method","yield","preempt"):
        item = m["ruby"]["bench_"+task]
        template = "method_"+kind if task=="method" else task
        text = (Path("benchmarks/mixed_v1")/(template+".rb")).read_text().replace("items = 64",f"items = {n}")
        assert (folder/"workload"/item["ruby"]).read_text()==text
        assert digest(text.encode())==item["ruby_sha256"]
        c = (folder/"workload"/item["c"]).read_bytes()
        assert digest(c)==item["c_sha256"]
        payload = bytes(int(b,16) for b in re.findall(rb"0x([0-9a-fA-F]{2})",c))
        assert digest(payload)==item["sha256"] and binary.count(payload)==1
        assert int.from_bytes(payload[8:12],"big")==len(payload)
    return m


def check_frame(folder,sid,tag,n):
    output = (folder/"results.txt").read_bytes()
    line = output.decode().split()
    assert line[:2]==["RESULTS/1",sid] and list(map(int,line[2:]))==calculated(n)
    receipt = read(folder/"receipt.json")
    assert receipt["result_sha256"]==digest(output) and receipt["clock_origin"]=="synthetic"
    assert receipt["method"]=="native-exec"
    assert (folder/"request").read_bytes()==(sid+"007fB\n").encode()
    assert not (folder/"execution.log").read_bytes()
    raw = (folder/"attempt.raw").read_bytes()
    assert digest(raw)==receipt["raw_sha256"] and raw==(folder/"application.raw").read_bytes()
    banner,report = raw.split(b"\n",1)
    assert banner==("BUILD "+tag).encode()
    body,tail = report.rsplit(b"END ",1)
    token,num,length,crc = tail.split()
    assert token==sid.encode() and len(body)==int(length) and zlib.crc32(body)==int(crc,16)
    lines = body.decode().splitlines()
    assert lines[0].split()[:2]==["M2",sid] and lines[2]=="S 1 normal ok 0 0"
    assert lines[3:8]==[f"T {i} {k}" for i,k in enumerate(["arithmetic","control","method","yield","preempt"],1)]
    rows = [r.split() for r in lines[8:]]
    assert len(rows)==int(num)==124
    obs = {(r[1],int(r[2]),r[3]):int(r[6]) for r in rows if r[5]=="measured"}
    def value(key,i=0,point="run"):
        return obs[key,i,point]
    for i in range(1,6):
        assert value("task.completed",i)==1 and value("task.exceptions",i)==0
    assert value("vm.dispatches")==sum(value("task.calls",i) for i in range(1,6))
    assert value("task.yields",4)==10 and value("task.preempt",5)==5
    assert value("alloc.failures")==value("alloc.errors")==0
    assert value("heap.live",0,"close")<=value("alloc.peak")<=30048
    return raw,[value(k) for k in ("vm.dispatches","alloc.requested","alloc.new","alloc.peak")]


def main(root, first_failure=False):
    # Predetermined order, independent of campaign.json.
    labels = ["fresh-64","reuse-64","fresh-32","fresh-128","retain-64"]
    order = [labels[i] for i in (0,1,1,0,2,3,3,2,0,4,4,0)]
    tokens,common,starts = set(),None,{}
    for label in labels:
        store = root/label
        kind,items = label.split("-")
        n = int(items)
        side = check_build(store/"emitters/P",kind,n)
        controls = {k:side[k] for k in ("firmware","flags","sources","fixture","cc","compiler","mrbc","version")}
        assert common is None or common==controls
        common = controls
        previous,active = None,None
        observations = []
        starts[label] = []
        for i,path in enumerate(sorted(store.glob("mixed.*.json"))):
            assert path.name==f"mixed.{i:08}.json"
            record = read(path)
            assert record["previous"]==previous
            previous = record.pop("sha256")
            assert identity(record)==previous
            e = record["event"]
            if i==0:
                assert e["manifest"]["origin"]=="native"
                assert e["manifest"]["baseline"]==e["manifest"]["candidate"]
                assert e["manifest"]["baseline"]["recipe"]==side["tag"]
            if e["action"]=="start":
                sid = e["session"]
                assert active is None and sid not in tokens and e["method"]=="native-exec"
                starts[label].append((record["previous"],sid))
                active = sid
                tokens.add(sid)
            if e["action"]=="failed":
                assert first_failure and label=="fresh-64" and len(starts[label])==1
                assert active==e["session"]
                folder=store/"ledger"/active
                raw=base64.b64decode(e["raw"])
                assert raw==(folder/"attempt.raw").read_bytes()
                assert digest(raw)==e["sha256"]==read(folder/"failure.json")["raw_sha256"]
                assert not (folder/"receipt.json").exists()
                assert b"LeakSanitizer" in (folder/"execution.log").read_bytes()
                active=None
            if e["action"]=="successful":
                assert active==e["session"]
                raw,obs = check_frame(store/"ledger"/active,active,side["tag"],n)
                assert base64.b64decode(e["raw"])==raw and digest(raw)==e["sha256"]
                observations.append(obs)
                active = None
        assert len(observations)==order.count(label) and not active
        print(label,"expected and observed",calculated(n),"[dispatches, requested, new, peak]",observations)
    launches = order[:1]+order if first_failure else order
    assert len(list((root/"order").iterdir()))==len(launches)
    for i,label in enumerate(launches):
        prior,session = starts[label].pop(0)
        assert read(root/"order"/f"{i:04}.json")==dict(slot=max(0,i-int(first_failure)),condition=label,prior=prior,session=session)
    assert len(tokens)==len(launches)
    print("PASS 5 builds, 25 generated arrays, 12 successful native executions, 3 ABBA blocks")


if __name__=="__main__":
    main(Path(sys.argv[1]), sys.argv[2:]==["--initial-lsan-failure"])

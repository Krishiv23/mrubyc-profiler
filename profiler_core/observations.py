"""Strict OBS1 reader and host-only source joins. Imported paths are never opened."""
from collections import Counter
import json
import re
import zlib

from profiler_core.firmware import digest, identity, require

EVENTS = ("dispatch", "VM enter", "VM return", "yield", "preemption request",
          "slice request", "sleep", "mutex", "join", "suspend", "blocked", "ready",
          "complete", "terminate", "exception")
PACK = b"OBS-PACK1\n"
HEX = r"[0-9a-f]{64}"


def unique(items):
    data = dict(items)
    require(len(data) == len(items), "Duplicate JSON key")
    return data


def package(raw, mapping, files, demo=False):
    sources = {}
    for path in files:
        require(path.name not in sources and not path.is_symlink() and path.stat().st_size <= 262144,
                "Duplicate or oversized source")
        sources[path.name] = path.read_bytes().decode()
    obj = dict(capture=raw.decode("ascii"), mapping=json.loads(mapping, object_pairs_hook=unique),
               sources=sources, demo=demo)
    payload = PACK + json.dumps(obj, separators=(",", ":")).encode()
    inspect(payload)
    return payload


def locations(mapping, sources, token, count):
    require(identity(mapping) == token, "Source map identity mismatch")
    require(mapping["format"] == "RITE0400" and len(mapping["tasks"]) == count,
            "Incompatible source map")
    lookup, names = {}, []
    for n, task in enumerate(mapping["tasks"], 1):
        name = task["file"]
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,14}\.rb", name) and name not in names and
                re.fullmatch(HEX, task["bytecode_sha256"]) and re.fullmatch(HEX, task["source_sha256"]),
                "Invalid file identity")
        names.append(name)
        if name in sources:
            require(digest(sources[name].encode()) == task["source_sha256"], "Source text mismatch")
        last = 0
        for body in task["ireps"]:
            base, method = body["base"], body["method"]
            require(type(base) is int and 48 <= base <= 0xffffffff and body["points"] and
                    body["points"][0][0] == 0 and type(method) is str and 0 < len(method) <= 255,
                    "Invalid IREP")
            for offset, line in body["points"]:
                require(type(offset) is int and 0 <= offset < 65535 and base+offset > last and
                        type(line) is int and 0 <= line <= 65535, "Invalid mapping point")
                last = base + offset
                lookup[n,last] = (name, method, base, line or None)
    require(set(sources) <= set(names), "Unexpected source file")
    return lookup, names


def trace(rows, partial, count):
    events, intervals, waiting = [], [], {}
    active = dispatch = previous = None
    last = 0
    done = set()
    terminated = set()
    for i, (task, code, t) in enumerate(rows):
        require(code < len(EVENTS) and t >= last, "Invalid event or decreasing timestamp")
        last = t
        name = EVENTS[code]
        events.append(dict(task=task, event=name, time=t, index=i))
        if task in done and not (code == 2 and task in terminated):
            require(code == 11, "Event after task completion")
            done.remove(task)
            terminated.discard(task)
        if code == 13:
            terminated.add(task)
        if code == 0:
            require(active is None and dispatch is None and task not in waiting, "Invalid dispatch")
            dispatch = task
        elif code == 1:
            require(dispatch == task and active is None, "Unmatched VM entry")
            events[-1]["changed"] = previous is not None and previous != task
            previous, active, dispatch = task, events[-1], None
        elif code == 2:
            require(active and active["task"] == task, "Unmatched VM return")
            intervals.append(dict(**active, end=t, stop=i, kind="execution"))
            active = None
        elif code == 3:
            require(active and active["task"] == task, "Yield outside VM")
        elif 6 <= code <= 10:
            if code in (6,7,8):
                require(active and active["task"] == task and task not in waiting, "Invalid blocking event")
            waiting.setdefault(task, events[-1])
        elif code in (11,12,13,14):
            start = waiting.pop(task, None)
            if start:
                intervals.append(dict(**start, end=t, stop=i, kind="waiting"))
            if code in (12,13,14):
                require(code == 13 or (not active and previous == task), "Invalid completion")
                done.add(task)
    complete = not partial and not waiting and not active and dispatch is None and len(done) == count
    return dict(events=events, intervals=intervals, complete=complete)


def parse(raw, mapping=None, sources=None):
    require(0 < len(raw) <= 131072 and raw.endswith(b"\n"), "Missing or oversized observation frame")
    lines = raw.decode("ascii").split("\n")[:-1]
    head = lines[0].split(" ")
    require(len(head) == 12 and head[0] == "OBS1" and head[1] in ("H","T") and
            re.fullmatch(HEX,head[2]), "Unsupported observation header")
    mode, token = head[1:3]

    def numbers(fields):
        require(all(re.fullmatch(r"0|[1-9][0-9]{0,9}", s) and int(s) <= 0xffffffff for s in fields),
                "Invalid unsigned field")
        return map(int, fields)

    tasks, cap, period, hz, used, lost, outside, invalid, rc = numbers(head[3:])
    require(1 <= tasks <= 5 and 1 <= cap <= 2048 and 1 <= period <= 65535 and
            hz == (1000 if mode == "H" else 84000000) and used <= cap and
            (not lost or used == cap) and (mode == "H" or not outside) and
            used+lost+outside+invalid <= 0xffffffff and rc <= 255, "Impossible counters or configuration")
    crc = zlib.crc32(raw[:raw.rfind(b"\n",0,-1)+1])
    require(len(lines) == used+2 and lines[-1] == f"END1 {used} {crc:08x}", "Incomplete frame or CRC mismatch")
    rows = []
    for i, line in enumerate(lines[1:-1]):
        fields = line.split(" ")
        require(len(fields) == 5 and fields[0] == "O", "Malformed record")
        sequence, task, detail, value = numbers(fields[1:])
        require(sequence == i and 1 <= task <= tasks, "Sequence or task mismatch")
        rows.append((task,detail,value))
    lookup, names = locations(mapping, sources, token, tasks) if mapping else ({}, [])
    out = dict(mode=mode, token=token, tasks=tasks, capacity=cap, period=period, hz=hz,
               recorded=used, dropped=lost, outside=outside, invalid=invalid, result=rc,
               files=names, sources=sources or {}, complete=not (rc or invalid or lost))
    if mode == "T":
        out.update(trace(rows, not out["complete"], tasks))
        if invalid:
            out["intervals"] = []
    else:
        counts = Counter()
        for task, image, pc in rows:
            require(image <= tasks and (pc >= 48 if image else pc == 0), "Invalid image or offset")
            loc = lookup.get((image,pc))
            if mapping and image:
                require(loc, "Offset is not an instruction boundary")
            counts[(task, *(loc or (None,None,None,None)))] += 1
        samples = [dict(task=t,file=f,method=m,base=b,line=l,count=n) for (t,f,m,b,l),n in counts.items()]
        attributed = sum(r["count"] for r in samples if r["method"])
        out.update(samples=samples, opportunities=used+lost+outside+invalid, attributed=attributed,
                   unattributed=used-attributed+outside)
    return out


def inspect(raw):
    require(len(raw) <= 4194304, "Oversized observation package")
    demo = False
    try:
        if raw.startswith(PACK):
            obj = json.loads(raw[len(PACK):], object_pairs_hook=unique)
            demo = obj["demo"]
            require(type(demo) is bool and type(obj["sources"]) is dict and obj["mapping"], "Invalid package")
            data = parse(obj["capture"].encode("ascii"), obj["mapping"], obj["sources"])
        else:
            data = parse(raw)
    except (TypeError, AttributeError, KeyError, IndexError, RecursionError) as exc:
        raise ValueError("Malformed observation package") from exc
    return dict(status="inspected" if data["complete"] else "partial", comparison="PROHIBITED",
                timing="synthetic" if demo else "unassured", observation=data,
                origin="Native demo · synthetic ticks" if demo else "OBS1 · unverified", findings=[])

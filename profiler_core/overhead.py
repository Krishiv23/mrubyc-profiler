"""Compare verified isolated images and revalidate optional ordered PAIR attempts."""
import json
from pathlib import Path
import re

from profiler_core import firmware as fp
from profiler_core.firmware import require
from profiler_core import analysis as stats
from profiler_core import capture
from profiler_core.observations import unique

PREFIX = b"COST1\n"


def image(path):
    fp.verify(path)
    m = fp.manifest(path)
    c, o = m["configuration"], m["observations"]
    spec = c["profile"]
    require(spec["experiment"] in ("none","pair") and o["target"] == "STM32F401xE",
            "Expected plain or PAIR firmware")
    controls = [m["snapshot"]["original"], m["snapshot"]["mode"], spec["policy"],
                spec["experiment"], o["ruby"], c["target_flags"], c["ndebug"], c["assertions"],
                c["runtime_debug"], {k:v["sha256"] for k,v in o["tools"].items()}]
    symbols = (path/"inspection/symbols.txt").read_text()
    buffer = re.search(r"^\w+ (\w+) b observations$",symbols,re.M)
    require(bool(buffer) == (spec["name"] in ("HOTSPOT","TRACE")), "Buffer selection error")
    if spec["name"] == "OFF":
        require(not re.search(r"\bobs_\w+|\bobservations\b",symbols), "OFF instrumentation retained")
    sizes = m["size_bytes"]
    return fp.identity(controls), dict(mode=spec["name"], harness=spec["experiment"],
        elf=m["build_id"], flash=sizes["flash"], ram=sizes["static_ram"],
        buffer=int(buffer[1],16) if buffer else 0)


def attempt(directory, plan, seen, slot):
    """Recheck original attempt, command, review binding and receipt. No device access."""
    path = Path(directory)
    sid = path.name
    require(re.fullmatch("[a-f0-9]{32}",sid) and int(sid,16) and sid not in seen, "duplicate or invalid token")
    seen.add(sid)
    info = dict(plan, expected=dict(plan["expected"], session=sid))

    def read(name):
        return json.loads((path/name).read_bytes(), object_pairs_hook=unique)

    require(read("plan.json") == info and (path/"request").read_bytes() ==
            f'{sid}{info["mask"]:04x}B\n'.encode(), "reservation mismatch")
    record = read("record.json")
    require(record.get("origin") == "physical" and record.get("slot") == slot, "physical slot required")
    review = read("review.json")
    require(review == dict(functional_check="PASS",session=sid,raw_sha256=fp.sha(path/"attempt.raw")),
            "physical functional review required")
    capture._check_record(info,record,(path/"program.log").read_bytes(),(path/"basis.txt").read_bytes())
    session, meta = capture.split((path/"attempt.raw").read_bytes(), info)
    flags = capture.observations(session,meta["extra"],info,record)
    require(not flags and read("receipt.json") == dict(meta,review_flags=flags,
            record=fp.identity(record),plan=fp.identity(info)), "failed or inconsistent attempt")
    require(meta["origin"] == "unverified", "synthetic timing")
    return meta["extra"]["PAIR"][0]


def paired(paths, attempts):
    require(type(attempts) is list and len(paths) == 2 and 4 <= len(attempts) <= 256 and len(attempts)%4 == 0,
            "Expected two PAIR images and full ABBA blocks, use null for missing attempts")
    plans = dict(zip(stats.ARMS, [capture.describe(p,service="B") for p in paths]))
    require(all(x["experiment"] == "pair" for x in plans.values()), "No independent timing bracket")
    order = [stats.ARMS[i] for i in (0, 1, 1, 0)] * (len(attempts)//4)
    pairs, seen = [], set()
    for i in range(0,len(order),2):
        row = dict(order="AB" if order[i]=="baseline" else "BA", reasons=[])
        for j in (i,i+1):
            arm = order[j]
            try:
                row[arm] = attempt(attempts[j],plans[arm],seen,j+1)
            except (OSError,TypeError,KeyError,ValueError,AttributeError,IndexError) as exc:
                reason = str(exc) if type(exc) is ValueError else type(exc).__name__
                row["reasons"].append(f"Slot {j+1} excluded ({reason[:100]})")
        pairs.append(row)
    return dict(summary=stats.effects(pairs,"app.cycles"), pairs=pairs)


def compare(paths, attempts=None):
    controls, images = zip(*(image(p) for p in paths))
    require(len(set(controls)) == 1 and images[0]["mode"] == "OFF" and
            len(images) >= 2 and len(set(i["mode"] for i in images)) == len(images),
            "Unmatched controls or missing OFF baseline")
    return PREFIX + json.dumps(dict(images=images, timing=paired(paths,attempts)
                                    if attempts is not None else None)).encode()


def inspect(raw):
    """An imported projection cannot authorize or qualify a measurement."""
    require(len(raw) <= 512000, "Oversized overhead projection")
    try:
        obj = json.loads(raw[len(PREFIX):],object_pairs_hook=unique)
        images = obj["images"]
        require(type(images) is list and 2 <= len(images) <= len(fp.MODES) and
                images[0]["mode"] == "OFF" and len(set(i["mode"] for i in images)) == len(images),
                "Expected OFF and distinct modes")
        for row in images:
            require(row["mode"] in fp.MODES and row["harness"] in ("none","pair") and
                    row["harness"] == images[0]["harness"] and re.fullmatch("[0-9a-f]{64}",row["elf"]) and
                    all(type(row[k]) is int and 0 <= row[k] <= 2**32 for k in ("flash","ram","buffer")),
                    "Invalid resource row")
        timing = obj["timing"]
        if timing is not None:
            require(images[0]["harness"] == "pair" and len(images)==2, "Missing PAIR controls")
            pairs = timing["pairs"]
            require(type(pairs) is list and 2 <= len(pairs) <= 128 and len(pairs)%2 == 0, "Incomplete order")
            for idx,p in enumerate(pairs):
                require(p["order"] == ("AB","BA")[idx%2] and type(p["reasons"]) is list and
                        all(type(x) is str for x in p["reasons"]), "Invalid order or reasons")
                for key in ("percent","relative","delta","speedup","reduction_percent"):
                    p.pop(key,None)
                for arm in stats.ARMS:
                    if arm in p or not p["reasons"]:
                        require(type(p[arm]) is int and 0 < p[arm] < 2**32, "Invalid cycles")
            require(timing["summary"] == stats.effects(pairs,"app.cycles"), "Timing arithmetic mismatch")
    except (TypeError,KeyError,AttributeError,IndexError) as e:
        raise ValueError("Invalid overhead projection") from e
    return dict(status="limited", origin="Imported linked images · provenance unverified",
                comparison="PROHIBITED", timing="unqualified", overhead=obj, findings=[])

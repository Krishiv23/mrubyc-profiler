"""Recreate artificial sessions in a NEW directory. No historical identities reused."""
from pathlib import Path
import hashlib
import json
import sys
from report import CATALOGUE, VERSION, CAT, required_rows
from metrics import Scheduler, walk
from policy import SUMMARY
from transport import encode

FIXTURES = Path(__file__).with_name("fixtures")


def artificial(word):
    return hashlib.sha256(("invented example " + word).encode()).hexdigest()


def base():
    build = {k: artificial(k) for k in ("elf", "manifest", "runtime", "workload", "inputs", "scenario", "tools")}
    build.update(optimization="-Os", debug_info=False, override="0", external_debug=False,
                 diagnostics=False, ndebug=True, assertions=False)
    return dict(schema=VERSION, session="a" * 32, catalogue=CATALOGUE, build=build,
                target=dict(mcu="STM32F401RE", board="NUCLEO-F401RE", pool=30720, arena=30376, header=4),
                clock=dict(counter="DWT_CYCCNT", hz=84000000, tree="HSI-PLL84",
                           width=32, service="extended", gap=84000000, calibration="nominal", status="ok"),
                mode="DIAGNOSTIC", window="scheduler-v1", compiled=["window"], effective=["window"],
                complete=True, outcome="normal", loss=0, loss_overflow=False, tasks=[], extensions={"origin": "synthetic"},
                records=[dict(id="app.cycles", subject=0, point="run", unit="cycles",
                              status="measured", value=0)])


def order_ratios(obj):
    obj["records"].sort(key=lambda r: (r["unit"] == "ppm",
                                      r["unit"] == "ppm" and r["point"] == "close",
                                      r["id"] == "heap.fragment"))


def summary():
    obj = base()
    obj.update(mode="SUMMARY", compiled=sorted(SUMMARY), effective=sorted(SUMMARY),
               session="b" * 32, outcome="exception", records=[])
    s = Scheduler()
    for event in json.loads((FIXTURES / "scheduler.json").read_text())["events"]:
        s.event(*event)
    heap = walk([(True, 24), (False, 30348), (True, 4)], 30376)
    s.counts.update(heap)
    s.counts["alloc.peak"] = heap["heap.live"]
    obj["tasks"] = [dict(id=task.number, key=key) for key, task in s.ids.items()]
    for key, sub, point in required_rows(SUMMARY, (1, 2)):
        row = dict(id=key, subject=sub, point=point, unit=CAT[key]["unit"])
        stats = s.history[sub-1].stats if sub else s.counts
        if (key.endswith("_max") or key == "task.late_ticks") and key not in stats:
            row.update(status="unavailable", reason="no_observation")
        else:
            row.update(status="measured", value=stats[key])
        obj["records"].append(row)
    order_ratios(obj)
    return obj


def successful():
    """Second synthetic scenario. A ends normally in its final dispatch."""
    obj = summary()
    obj.update(session="d" * 32, outcome="normal")
    obj["build"]["scenario"] = artificial("normal exit")
    for r in obj["records"]:
        if r["subject"] == 1 and r["id"] in ("task.exceptions", "task.completed"):
            r["value"] = int(r["id"] == "task.completed")
    return obj


def cases():
    yield "minimal", base()
    yield "summary", successful()
    yield "exception", summary()
    partial = summary()
    partial.update(session="c" * 32, loss=1)
    for row in partial["records"]:
        if row["id"] == "vm.changes":
            row.update(status="partial", value=1, reason="gap", seen=2, expected=3)
    partial["records"].append(dict(id="opcode.fetch", subject=0, point="run", unit="count",
                                   status="disabled", reason="not_compiled"))
    partial["records"].append(dict(id="sample.hits", subject=0, point="run", unit="count",
                                   status="unsupported", reason="no_provider"))
    order_ratios(partial)
    yield "availability", partial


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir()
    for name, obj in cases():
        frame = encode(obj)
        logical = json.dumps(obj, indent=2, sort_keys=True) + "\n"
        (out / (name + ".json")).write_text(logical)
        (out / (name + ".m2")).write_bytes(frame)
        print(name, len(obj["records"]), "records", len(frame), "wire bytes")

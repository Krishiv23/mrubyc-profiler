"""Synthetic eight-lifetime workload with every SUMMARY quantity populated."""
from catalogue import CAT
from examples import base, artificial, order_ratios
from metrics import Scheduler, Ledger, walk
from policy import SUMMARY
from report import required_rows


def active():
    obj = base()
    obj.update(mode="SUMMARY", compiled=sorted(SUMMARY), effective=sorted(SUMMARY),
               session="8" * 32, records=[])
    obj["build"]["scenario"] = artificial("8 active tasks")
    s = Scheduler()
    for i in range(8):
        s.event(0, "seed", i, "ready")
    for turn, cause in enumerate(("yields", "slice", "preempt", "sleep")):
        for i in range(8):
            t = turn * 80 + i * 10
            s.event(t + 1, "select", i)
            s.event(t + 2, "enter", i)
            s.event(t + (6 if cause == "sleep" else 4), cause, i)
            s.event(t + 7, "return", i, 0)
            if cause != "sleep":
                s.event(t + 8, "rotate", i)
    s.event(320, "idle")
    for i in range(8):
        s.event(330, "wake", i, (2, 0xffffffff))
    s.event(331, "busy")
    for i in range(8):
        t = 332 + i * 10
        s.event(t, "select", i)
        s.event(t + 1, "enter", i)
        s.event(t + 5, "return", i, 1)
        s.event(t + 6, "end", i)
    s.event(410, "close")
    start = walk([(True, 24), (False, 30348), (True, 4)], 30376)
    final = walk([(True, 24), (True, 36), (False, 30312), (True, 4)], 30376)
    book = Ledger(start["heap.live"], 30376)
    book.event("alloc", 12, new=12)
    book.event("realloc")
    book.event("resize", 20, old=12, new=20)
    book.event("realloc")
    book.event("alloc", 31, new=32)
    book.event("free", old=20)
    if not book.reconcile(final["heap.live"]) or s.invalid or s.partial:
        raise ValueError("fixture integrity")
    obj["tasks"] = [dict(id=x.number, key=f"task{x.number}") for x in s.history]
    stats = {"open": start, "close": final, "run": s.counts + book.stats}
    for key, sub, point in required_rows(SUMMARY, range(1, 9)):
        source = s.history[sub-1].stats if sub else stats[point]
        obj["records"].append(dict(id=key, subject=sub, point=point, unit=CAT[key]["unit"],
                                   status="measured", value=source[key]))
    order_ratios(obj)
    return obj

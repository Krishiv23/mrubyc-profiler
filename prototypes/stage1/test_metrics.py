import json
import unittest
from pathlib import Path
from catalogue import CAT
from policy import SUMMARY, CAPS
from metrics import Ledger, Scheduler, STATE, checked, irq_union, late_ticks, walk


def replay(*events):
    s = Scheduler()
    for event in events:
        s.event(*event)
    return s


class Metrics(unittest.TestCase):
    def test_catalogue(self):
        self.assertEqual({r["cap"] for r in CAT.values()}, CAPS)
        self.assertEqual({r["cap"] for r in CAT.values() if r["phase"] == "mvp"}, SUMMARY)
        for key, row in CAT.items():
            self.assertRegex(key, r"^[a-z]+\.[a-z_]+$")
            self.assertEqual(len(row["availability"]), 7)
            self.assertTrue(row["test"] and row["boundary"] and row["source"])
            self.assertIn(row["phase"], ("mvp", "later"))

    def test_dispatch_timeline(self):
        fixture = json.loads(Path(__file__).with_name("fixtures").joinpath("scheduler.json").read_text())
        s = replay(*fixture["events"])
        self.assertFalse(s.partial)
        self.assertEqual(s.counts, fixture["session"])
        for name in ("A", "B"):
            self.assertEqual(+s.ids[name].stats, fixture[name])
            self.assertEqual(sum(s.ids[name].stats["task." + state] for state in STATE), 30)
        self.assertEqual(sum(t.stats["task.calls"] for t in s.history), s.counts["vm.dispatches"])

    def test_termination_and_reuse(self):
        s = replay((0, "seed", 12, "dormant"), (4, "start", 12), (5, "end", 12),
                   (7, "delete", 12), (8, "create", 12, "ready"), (12, "close"))
        self.assertEqual([task.number for task in s.history], [1, 2])
        self.assertEqual(s.history[0].stats["task.dormant"], 6)
        self.assertEqual(s.history[1].stats["task.ready"], 4)
        self.assertEqual([t.stats["task.censored"] for t in s.history], [1, 1])
        with self.assertRaises(ValueError):
            s.event(12, "close")

    def test_suspend_and_wait(self):
        s = replay((0, "seed", 1, "running"), (3, "block", 1), (4, "suspend", 1),
                   (9, "resume_wait", 1), (11, "suspend", 1), (13, "clear_wait", 1),
                   (14, "resume", 1), (15, "select", 1), (17, "close"))
        self.assertEqual([s.ids[1].stats["task." + state] for state in STATE], [0, 1, 5, 3, 8])
        self.assertEqual(s.ids[1].stats["task.wake_n"], 0)
        self.assertNotIn("task.wake_max", s.ids[1].stats)

    def test_unknown_breaks_adjacency(self):
        s = replay((0, "seed", 1, "running"), (1, "enter", 1), (3, "return", 1, 0),
                   (4, "rotate", 1), (5, "enter", 99), (8, "return", 99, 0),
                   (9, "create", 2, "ready"), (10, "select", 2), (11, "enter", 2),
                   (12, "close"))
        self.assertEqual(s.counts["vm.changes"], 0)
        self.assertEqual(s.counts["vm.dispatches"], 3)
        self.assertEqual(s.counts["vm.unmatched"], 1)
        self.assertTrue(s.partial)
        self.assertEqual(s.ids[2].stats["task.cycles"], 1)

    def test_slot_limit(self):
        s = replay(*[(0, "seed", n, "ready") for n in range(9)])
        self.assertTrue(s.partial)
        self.assertEqual(len(s.history), 8)
        self.assertNotIn(8, s.ids)

    def test_idle_and_inactive_request(self):
        s = replay((0, "idle"), (10, "create", "A", "ready"), (12, "busy"),
                   (13, "slice", "A"), (13, "select", "A"), (14, "enter", "A"),
                   (14, "yields", "A"), (14, "return", "A", 0), (15, "close"))
        self.assertEqual(s.counts["sched.idle"], 12)
        self.assertEqual(s.ids["A"].stats["task.slice"], 1)
        self.assertEqual(s.ids["A"].stats["task.response_n"], 1)
        self.assertIn("task.response_max", s.ids["A"].stats)
        self.assertEqual(s.ids["A"].stats["task.response_max"], 0)

    def test_bad_pairs(self):
        for bad in [(1, "return", 1, 1), (2, "wake", 1), (3, "delete", 1),
                    (4, "enter", 1), (-1, "close")]:
            with self.assertRaises(ValueError):
                replay((0, "seed", 1, "ready"), bad)

    def test_tick_lateness(self):
        self.assertEqual(late_ticks(1, 0xfffffffe), 3)
        for t in [0, 1 << 31, 0xffffffff]:
            with self.assertRaises(ValueError):
                late_ticks(t, 0)

    def test_seeded_sleep_and_timer_wake(self):
        s = replay((0, "seed", 1, "waiting", "sleep"), (1, "suspend", 1),
                   (4, "resume_wait", 1), (7, "wake", 1, (2, 0xffffffff)),
                   (10, "select", 1), (15, "close"))
        self.assertEqual(s.ids[1].stats["task.late_ticks"], 3)
        self.assertEqual(s.ids[1].stats["task.wake_max"], 3)
        self.assertEqual(s.ids[1].stats["task.waiting"], 4)
        with self.assertRaises(ValueError):
            replay((0, "seed", 1, "waiting"))

    def test_irq_nesting(self):
        events = [(1, True, 1), (3, True, 2), (7, False, 2), (10, False, 1)]
        self.assertEqual(irq_union(events), 9)
        for bad in (events[:-1], events[2:], events[:2] + [events[3]]):
            with self.assertRaises(ValueError):
                irq_union(bad)
        with self.assertRaisesRegex(ValueError, "depth"):
            irq_union(events, 1)

    def test_counter_overflow(self):
        for key in ("task.ready", "task.preempt"):
            top = CAT[key]["limit"]
            self.assertEqual(checked(key, top - 1, 1), (top, False))
            self.assertEqual(checked(key, top, 1), (top, True))
        s = replay((0, "seed", "A", "running"))
        s.ids["A"].stats["task.preempt"] = 0xffffffff
        s.event(3, "preempt", "A")
        self.assertIn("task.preempt", s.ids["A"].invalid)


class Allocations(unittest.TestCase):
    def test_walk(self):
        x = walk([(False, 20), (True, 24), (False, 36), (True, 4)], 84)
        self.assertEqual(x["heap.live"], 20)
        self.assertEqual(x["heap.occupied"], 28)
        self.assertEqual(x["heap.free"], 48)
        self.assertEqual(x["heap.holes"], 2)
        self.assertEqual(x["heap.edges"], 3)
        self.assertEqual(x["heap.fragment"], 333333)
        self.assertEqual(x["heap.pressure"], 333333)
        self.assertEqual(x["heap.largest"], 32)
        self.assertIsNone(walk([(True, 84)], 84)["heap.fragment"])
        self.assertEqual(walk([(False, 80), (True, 4)], 84)["heap.fragment"], 0)

    def test_walk_rejects_invalid(self):
        for geometry in ([(True, 19)], [(False, 4), (True, 16)], [(False, 20)], []):
            with self.assertRaises(ValueError):
                walk(geometry, 20)

    def test_move_then_shrink(self):
        book = Ledger(20, 128)
        book.event("realloc")
        book.event("alloc", 31, new=32)
        book.event("free", old=20)
        book.event("realloc")
        book.event("resize", 10, old=32, new=12)
        self.assertEqual(book.stats, {"alloc.new": 1, "alloc.resizes": 2,
                       "alloc.freed": 1, "alloc.peak": 52, "alloc.requested": 41})
        self.assertTrue(book.reconcile(walk([(True, 16), (False, 108), (True, 4)], 128)["heap.live"]))

    def test_null_zero_tail(self):
        book = Ledger(8, 96)
        book.event("realloc")
        book.event("alloc", 10, new=12)
        book.event("realloc")
        book.event("free", old=12)
        book.event("tail", 5, old=8, new=16)
        self.assertTrue(book.reconcile(walk([(False, 76), (True, 20)], 96)["heap.live"]))
        self.assertEqual(book.stats["alloc.requested"], 15)
        self.assertEqual(book.stats["alloc.peak"], 20)

    def test_terminal_and_error(self):
        book = Ledger(20, 48)
        book.event("realloc")
        book.event("failure", 60)
        self.assertEqual(book.live, 20)
        self.assertEqual(book.stats["alloc.failures"], 1)
        self.assertEqual(book.stats["alloc.requested"], 0)
        with self.assertRaisesRegex(ValueError, "after fatal"):
            book.event("free", old=20)
        book = Ledger(0, 48)
        with self.assertRaisesRegex(ValueError, "invalid live"):
            book.event("free", old=4)
        self.assertFalse(book.reconcile(4))
        self.assertEqual(book.stats["alloc.errors"], 2)

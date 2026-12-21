"""Check interactions between scope, policy, coverage, accounting and wire budgets."""
from copy import deepcopy
import json
import itertools
import unittest

from catalogue import CAT
from examples import summary, successful, order_ratios
from compat import compare
from policy import Config, SUMMARY
from report import BITS, required_rows, MAX_JSON, validate
from transport import plan, encode, decode, MAX_FRAME, MAX_LINE


def populated(n):
    """Add synthetic dormant lifetimes. For sizing only, not workload predictions."""
    obj = summary()
    for subject in range(3, n+1):
        obj["tasks"].append({"id": subject, "key": "slot" + str(subject)})
        rows = [deepcopy(r) for r in obj["records"] if r["subject"] == 1]
        for r in rows:
            r.update(subject=subject)
            if r["id"].endswith("_max"):
                r.pop("value", None)
                r.update(status="unavailable", reason="no_observation")
            elif "value" in r:
                r["value"] = 30 if r["id"] == "task.dormant" else 0
        obj["records"].extend(rows)
    order_ratios(obj)
    return obj


def projected(obj, mode, caps):
    obj = deepcopy(obj)
    obj.update(mode=mode, effective=sorted(caps))
    if "vm" not in caps:
        obj["tasks"] = []
    obj["records"] = [r for r in obj["records"] if CAT[r["id"]]["cap"] in caps]
    return obj


class Integration(unittest.TestCase):
    def test_all_mvp_subsets(self):
        # Existing full mask compiled. Independent dependency oracle for each subset.
        options = sorted(SUMMARY)
        counts = {}
        for mode in ("SUMMARY", "DIAGNOSTIC"):
            accepted = 0
            for choices in itertools.product((False, True), repeat=len(options)):
                caps = frozenset(itertools.compress(options, choices))
                expected = ("window" in caps and ("vm" in caps or mode == "DIAGNOSTIC")
                            and ("state" not in caps or "vm" in caps)
                            and (not caps.intersection({"latency", "requests"}) or "state" in caps)
                            and ("alloc" not in caps or "heap" in caps))
                obj = projected(summary(), mode, caps)
                if not expected:
                    with self.assertRaises(ValueError):
                        Config(mode, SUMMARY, caps)
                    continue
                self.assertEqual(decode(encode(obj), plan(obj), set()), obj)
                accepted += 1
            counts[mode] = accepted
        self.assertEqual(counts, {"SUMMARY": 15, "DIAGNOSTIC": 18})

    def test_bounds(self):
        self.assertEqual(BITS[:7], ["window","vm","state","latency","requests","heap","alloc"])
        for n in (2, 5, 8):
            obj = populated(n)
            raw = encode(obj)
            self.assertEqual(len(obj["records"]), 28 + n * 20)
            self.assertEqual(len(list(required_rows(SUMMARY, range(1,n+1)))), 28 + n * 20)
            self.assertLessEqual(len(raw), MAX_FRAME)
            self.assertLessEqual(len(json.dumps(obj, separators=(",", ":"))), MAX_JSON)
            self.assertLessEqual(max(map(len, raw.splitlines(True))), MAX_LINE)
            self.assertEqual(decode(raw, plan(obj), set()), obj)
        with self.assertRaises(ValueError):
            validate(populated(9))

    def test_capacity_failure(self):
        obj = populated(8)
        for i in range(37):
            obj["records"].append(dict(id="opcode.fetch", subject=i, point="run", unit="count",
                                       status="disabled", reason="off"))
        with self.assertRaisesRegex(ValueError, "length"):
            encode(obj)

    def test_cross_field_regressions(self):
        for changes in ({"task.wake_max":5}, {"task.response_max":14},
                        {"heap.holes":0, "heap.free":30348, "heap.largest":30348},
                        {"heap.edges":1000}):
            obj = summary()
            for key, value in changes.items():
                next(r for r in obj["records"] if r["id"] == key)["value"] = value
            with self.assertRaises(ValueError, msg=changes):
                validate(obj)

    def test_stable_workload_gate(self):
        a = successful()
        key = ("app.cycles", 0, "run")
        for variation in ("scenario", "task", "outcome", "completions"):
            b = deepcopy(a)
            b["session"] = "3"*32
            if variation == "scenario":
                b["build"]["scenario"] = "d"*64
            elif variation == "task":
                b["tasks"][1]["key"] = "replaced"
            elif variation == "outcome":
                b["outcome"] = "exception"
            else:
                next(r for r in b["records"] if r["id"] == "task.completed")["value"] = 0
            self.assertEqual(compare(a, b, key, True)[0], "incompatible")
        bad = summary()
        bad["outcome"] = "normal"
        with self.assertRaisesRegex(ValueError, "terminal outcome"):
            validate(bad)

    def test_independent_crc(self):
        # Reflected bitwise reference, independent of the zlib encoder.
        for obj in (summary(), successful(), populated(8)):
            frame = encode(obj)
            payload, end = frame.rsplit(b"END ", 1)
            register = 0xffffffff
            for byte in payload:
                register ^= byte
                for _ in range(8):
                    register = (register >> 1) ^ (0xedb88320 if register & 1 else 0)
            self.assertEqual(register ^ 0xffffffff, int(end.split()[-1], 16))

    def test_layout_counts(self):
        def count(scope, bits, snapshot):
            return sum(1 for m in CAT.values() if m["phase"] == "mvp" and m["scope"] == scope
                       and m["bits"] == bits and m["unit"] != "ppm"
                       and (m["window"] == "snapshot") == snapshot)
        # Number of accumulators in the resource_probe.c hypothesis.
        self.assertEqual([count("task", b, False) for b in (32, 64)], [11, 9])
        self.assertEqual([count("session", b, False) for b in (32, 64)], [9, 3])
        self.assertEqual(count("session", 32, True), 6)


if __name__ == "__main__":
    for n in (2, 5, 8):
        obj = populated(n)
        raw = encode(obj)
        print(n, "synthetic tasks", len(obj["records"]), "logical rows",
              len(raw), "wire bytes,", max(map(len, raw.splitlines(True))),
              "longest line,", round(len(raw)*10/115200, 4), "nominal minimum UART seconds")

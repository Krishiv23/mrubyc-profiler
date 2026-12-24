import json
from copy import deepcopy
from pathlib import Path
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")
from zlib import crc32

from catalogue import CAT, STATES
from compat import reference_capture, compare, bundle_ids
from examples import base, summary, successful, FIXTURES
from policy import CAPS
from report import BITS, STRUCTURE, loads, validate
from transport import MAX_LINE, MAX_FRAME, plan, encode, decode


def select(obj, key):
    return next(r for r in obj["records"] if r["id"] == key)


def no_value(row, state, reason):
    row.update(status=state, reason=reason)
    row.pop("value", None)


class Logical(unittest.TestCase):
    def test_checked_in(self):
        found = set()
        for path in sorted((FIXTURES / "v2").glob("*.json")):
            obj = loads(path.read_bytes())
            self.assertEqual(encode(obj), path.with_suffix(".m2").read_bytes())
            self.assertEqual(decode(encode(obj), plan(obj), set()), obj)
            found.add(path.stem)
        self.assertEqual(found, {"minimal", "summary", "exception", "availability"})

    def test_zero_and_uint64(self):
        for number in (0, 2**53 + 1, 2**64 - 1):
            obj = base()
            obj["records"][0]["value"] = number
            self.assertEqual(decode(encode(obj), plan(obj), set()), obj)

    def test_width_and_type(self):
        for value in (-1, 2**64, 1.0, True, "1", None):
            obj = base()
            obj["records"][0]["value"] = value
            with self.assertRaises(ValueError):
                validate(obj)
        obj = summary()
        select(obj, "task.calls")["value"] = 2**32
        with self.assertRaisesRegex(ValueError, "width"):
            validate(obj)

    def test_status_shape(self):
        row = base()["records"][0]
        for state in STATES:
            obj = base()
            r = obj["records"][0]
            r.update(status=state)
            if state != "measured":
                with self.assertRaises(ValueError):
                    validate(obj)
            else:
                self.assertEqual(validate(obj)["records"][0], row)
        self.assertEqual(set(STATES), set(STRUCTURE["properties"]["records"]["items"]["properties"]["status"]["enum"]))
        self.assertEqual(set(BITS), CAPS)

    def test_clock_and_overflow(self):
        obj = base()
        obj["clock"]["status"] = "gap"
        with self.assertRaisesRegex(ValueError, "invalid timebase"):
            validate(obj)
        no_value(obj["records"][0], "invalid", "gap")
        self.assertEqual(decode(encode(obj), plan(obj), set()), obj)
        obj = summary()
        no_value(select(obj, "task.yields"), "invalid", "overflow")
        validate(obj)
        obj["loss_overflow"] = True
        with self.assertRaisesRegex(ValueError, "loss saturation"):
            validate(obj)
        obj["loss"] = 2**32 - 1
        validate(obj)

    def test_no_disabled_zero(self):
        obj = base()
        row = dict(id="vm.changes", subject=0, point="run", unit="count",
                   status="disabled", reason="off")
        obj["records"].append(row)
        validate(obj)
        row.update(value=0)
        with self.assertRaisesRegex(ValueError, "record shape"):
            validate(obj)

    def test_host_ratios(self):
        obj = summary()
        self.assertNotIn(b" ppm ", encode(obj))
        no_value(select(obj, "heap.free"), "invalid", "corrupt")
        no_value(select(obj, "heap.fragment"), "unavailable", "inputs")
        self.assertEqual(decode(encode(obj), plan(obj), set()), obj)
        obj = summary()
        for k, v in (("free", 0), ("largest", 0), ("holes", 0), ("edges", 0),
                     ("occupied", 30376), ("pressure", 1000000), ("live", 30372)):
            select(obj, "heap." + k)["value"] = v
        select(obj, "alloc.peak")["value"] = 30372
        no_value(select(obj, "heap.fragment"), "unavailable", "no_free")
        self.assertEqual(decode(encode(obj), plan(obj), set()), obj)

    def test_partial(self):
        obj = summary()
        r = select(obj, "vm.changes")
        r.update(status="partial", seen=2, expected=3, reason="gap")
        validate(obj)
        for seen in (0, 3, 4):
            r.update(seen=seen)
            with self.assertRaisesRegex(ValueError, "coverage"):
                validate(obj)

    def test_missing(self):
        obj = base()
        no_value(obj["records"][0], "missing", "no_close")
        with self.assertRaisesRegex(ValueError, "missing value"):
            validate(obj)
        obj["complete"] = False
        validate(obj)
        obj = summary()
        obj["records"].pop()
        with self.assertRaisesRegex(ValueError, "missing required"):
            validate(obj)

    def test_structure_and_version(self):
        for field in STRUCTURE["required"]:
            obj = base()
            del obj[field]
            with self.assertRaises(ValueError):
                validate(obj)
        for field, bad in [("schema", "session/9"), ("catalogue", "0"*64), ("mystery", True),
                           ("compiled", ["window", "window"]), ("session", "0"*32)]:
            obj = base()
            obj[field] = bad
            with self.assertRaises(ValueError):
                validate(obj)

    def test_optional_extension(self):
        obj = base()
        obj["extensions"]["future"] = "ignored"
        self.assertEqual(decode(encode(obj), plan(obj), set()), obj)
        obj["extensions"]["unbounded"] = "a"*33
        with self.assertRaises(ValueError):
            validate(obj)

    def test_duplicate_and_malformed(self):
        obj = base()
        obj["records"].append(dict(obj["records"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate record"):
            validate(obj)
        for raw in (b'{"schema":1,"schema":2}', b'\xff', b'['*3000, b' '*65537):
            with self.assertRaises(ValueError):
                loads(raw)

    def test_invalid_metric(self):
        for key, value in [("id", "bad.id"), ("unit", "ticks"), ("point", "close"), ("subject", 1)]:
            obj = base()
            obj["records"][0][key] = value
            with self.assertRaises(ValueError):
                validate(obj)

    def test_invalid_policy(self):
        for key, value in [("ndebug", False), ("override", "1"), ("external_debug", True)]:
            obj = base()
            obj["build"][key] = value
            with self.assertRaises(ValueError):
                validate(obj)
        obj = base()
        obj["mode"] = "HOTSPOT"
        obj["effective"] = obj["compiled"] = ["window", "sample"]
        with self.assertRaisesRegex(ValueError, "later profile"):
            validate(obj)

    def test_invariants(self):
        for key, value in [("heap.fragment", 1), ("heap.free", 2), ("heap.pressure", 100),
                           ("task.cycles", 29), ("task.running", 27), ("alloc.peak", 0),
                           ("vm.dispatches", 0), ("vm.changes", 4), ("task.wake_n", 0)]:
            obj = summary()
            select(obj, key)["value"] = value
            with self.assertRaises(ValueError, msg=key):
                validate(obj)

    def test_time_policy(self):
        obj = base()
        obj["clock"]["service"] = "bounded"
        obj["clock"]["gap"] = 2**32 - 1
        obj["records"][0]["value"] = 2**32 - 1
        validate(obj)
        obj["records"][0]["value"] += 1
        with self.assertRaisesRegex(ValueError, "bounded session"):
            validate(obj)
        obj["clock"]["service"] = "extended"
        with self.assertRaisesRegex(ValueError, "extended service"):
            validate(obj)

    def test_causal_limits(self):
        for key in ("task.ready_n", "task.response_n", "task.wake_n", "alloc.errors"):
            obj = summary()
            select(obj, key)["value"] = 100
            with self.assertRaises(ValueError, msg=key):
                validate(obj)

    def test_schema_coverage(self):
        keys = {"$schema", "$id", "title", "$defs", "$ref", "type", "minimum", "maximum",
                "maxLength", "pattern", "maxProperties", "required", "properties", "propertyNames",
                "additionalProperties", "items", "minItems", "maxItems", "uniqueItems", "const", "enum"}
        def recurse(node):
            self.assertLessEqual(node.keys(), keys)
            for field in ("properties", "$defs"):
                for val in node.get(field, {}).values():
                    recurse(val)
            for field in ("additionalProperties", "items", "propertyNames"):
                if type(node.get(field)) is dict:
                    recurse(node[field])
        recurse(STRUCTURE)
        for key, meta in CAT.items():
            self.assertLessEqual(len(key), 24)
            self.assertIn(meta["unit"], STRUCTURE["properties"]["records"]["items"]["properties"]["unit"]["enum"])


class Framing(unittest.TestCase):
    def test_truncated_every_byte(self):
        obj = base()
        raw = encode(obj)
        saved = set()
        for i in range(len(raw)):
            with self.assertRaises(ValueError):
                decode(raw[:i], plan(obj), saved)
        self.assertFalse(saved)

    def test_duplicate_and_concatenation(self):
        obj = base()
        raw, saved = encode(obj), set()
        decode(raw, plan(obj), saved)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            decode(raw, plan(obj), saved)
        for item in (raw + raw, b"noise\n" + raw, raw + b"extra\n"):
            with self.assertRaises(ValueError):
                decode(item, plan(obj), set())

    def test_corruption(self):
        obj = base()
        raw = encode(obj)
        for i in range(len(raw)):
            bad = raw[:i] + bytes([raw[i] ^ 1]) + raw[i+1:]
            with self.assertRaises(ValueError, msg=str(i)):
                decode(bad, plan(obj), set())

    def test_wrong_policy_or_id(self):
        obj = base()
        for k, v in (("mode", "SUMMARY"), ("session", "b"*32)):
            bad = plan(obj)
            bad[k] = v
            with self.assertRaises(ValueError):
                decode(encode(obj), bad, set())

    def test_forged_crc(self):
        obj = base()
        raw = encode(obj)
        first, last = raw.rsplit(b"END ", 1)
        for body in (first.replace(b" 0 -", b" X -"), first.replace(b"cycles measured", b"ticks measured"),
                     first.replace(b"R app", b"Z app"), first.replace(b" 0 -", b" 00 -")):
            bad = body + f'END {obj["session"]} 1 {len(body)} {crc32(body):08x}\n'.encode()
            with self.assertRaises(ValueError):
                decode(bad, plan(obj), set())

    def test_limits(self):
        obj = base()
        raw = encode(obj)
        for extra in (b"X"*MAX_LINE+b"\n", b"Y"*MAX_FRAME+b"\n"):
            with self.assertRaises(ValueError):
                decode(raw + extra, plan(obj), set())


class Compatibility(unittest.TestCase):
    @archive
    def test_original_archive(self):
        data = Path("baseline_results/b0_official_10runs.txt").read_bytes()
        result = reference_capture(data)
        self.assertEqual(len(result["occurrences"]), 10)
        self.assertEqual([x["labels"]["Total cycles"] for x in result["occurrences"]], [15211998]*10)
        for broken in (data[:-80], data.replace(b"181095", b"181096"), data.replace(b"DISABLED", b"ENABLED")):
            with self.assertRaises(ValueError):
                reference_capture(broken)

    @archive
    def test_real_provenance(self):
        c, p = [bundle_ids("stage0_results/s05_ref01/c/R0-" + name + "1") for name in "CP"]
        self.assertNotEqual(c["elf"], p["elf"])
        self.assertEqual(c["workload"], p["workload"])
        self.assertEqual(c["tools"], p["tools"])
        self.assertEqual(p["elf"], "e4b177e21c13e9120c0be51279cb0482d5f741a8d17da03adeaae9f6af746783")

    def test_comparison(self):
        a = successful()
        b = deepcopy(a)
        key = ("app.cycles", 0, "run")
        self.assertEqual(compare(a, b, key)[0], "incompatible")
        b["session"] = "f"*32
        self.assertEqual(compare(a, b, key)[0], "qualified")
        self.assertEqual(compare(a, b, key, True)[0], "direct")
        b["build"].update(diagnostics=True, override="1", assertions=True, ndebug=False, elf="1"*64)
        self.assertEqual(compare(a, b, key, True)[0], "qualified")
        b["tasks"][0]["key"] = "unknown"
        self.assertEqual(compare(a, b, ("task.cycles", 1, "run"), True)[0], "incompatible")
        b["window"] = "scheduler-slice-v1"
        self.assertEqual(compare(a, b, key, True)[0], "incompatible")

    def test_no_optimization_claim(self):
        key = ("app.cycles", 0, "run")
        a = base()
        for field in ("loss", "workload", "unavailable", "partial"):
            b = base()
            b["session"] = "f"*32
            if field == "loss":
                b["loss"] = 1
            elif field == "workload":
                b["build"]["workload"] = "e"*64
            elif field == "partial":
                b["records"][0].update(status="partial", reason="gap", seen=1, expected=2)
            else:
                no_value(b["records"][0], "unavailable", "no_source")
            self.assertEqual(compare(a, b, key, True)[0], "incompatible")

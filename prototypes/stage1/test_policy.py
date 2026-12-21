import itertools
import unittest
from dataclasses import FrozenInstanceError
from policy import CAPS, Config, MODES, SUMMARY, legacy_valid, runtime_debug
from run_profiler_build_matrix import valid_config


class Policy(unittest.TestCase):
    def test_legacy(self):
        bits = ["".join(v) for v in itertools.product("01", repeat=7)]
        self.assertEqual([legacy_valid(b) for b in bits], [valid_config(b) for b in bits])
        self.assertEqual(sum(map(legacy_valid, bits)), 72)
        self.assertFalse(any(map(legacy_valid, ["", "000000", "00000000", "2000000"])))

    def test_modes(self):
        for mode, (required, allowed) in MODES.items():
            self.assertIsInstance(Config(mode, allowed, required).admit(required), Config)
            for cap in required:
                with self.assertRaises(ValueError):
                    Config(mode, allowed, required - {cap})
            for cap in CAPS - allowed:
                with self.assertRaises(ValueError):
                    Config(mode, allowed | {cap}, allowed)
        self.assertEqual(len(MODES), 5)

    def test_dependencies(self):
        base = frozenset({"window"})
        details = MODES["DIAGNOSTIC"][1]
        for invalid in ["state", "vm requests", "vm latency", "alloc", "heap check", "vm segments"]:
            with self.assertRaisesRegex(ValueError, "dependency"):
                Config("DIAGNOSTIC", details, base.union(invalid.split()))
        for valid in ["opcode_time", "opcode_count", "heap", "irq", "vm state"]:
            Config("DIAGNOSTIC", details, base.union(valid.split()))

    def test_session(self):
        core = frozenset({"window", "vm"})
        with self.assertRaisesRegex(ValueError, "absent"):
            Config("SUMMARY", core, SUMMARY)
        with self.assertRaisesRegex(ValueError, "port"):
            Config("SUMMARY", SUMMARY, SUMMARY).admit(core)
        with self.assertRaises(FrozenInstanceError):
            Config("SUMMARY", SUMMARY, core).effective = SUMMARY
        with self.assertRaises(ValueError):
            Config("OFF", set(), set())
        with self.assertRaises(ValueError):
            Config("other", core, core)

    def test_independent_dimensions(self):
        for token, expected in [(None, (True, False)), ("0", (False, False)), ("1", (True, True))]:
            self.assertEqual(tuple(runtime_debug(token, nd, False) for nd in (False, True)), expected)
        self.assertTrue(runtime_debug(None, True, True))
        self.assertTrue(runtime_debug("1", False, True))
        with self.assertRaisesRegex(ValueError, "contradicts"):
            runtime_debug("0", True, True)
        for invalid in [0, 1, "1+0", "foo", "", "-1"]:
            with self.assertRaisesRegex(ValueError, "token"):
                runtime_debug(invalid, False, False)

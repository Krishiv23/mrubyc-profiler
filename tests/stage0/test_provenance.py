"""Run from project root with python3 -B -m unittest discover -s tests/stage0 -p test_provenance.py."""
import copy
from pathlib import Path
import tempfile
import unittest

import firmware_provenance as p


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_deterministic_inventory(self):
        (self.root/"a").write_text("A")
        (self.root/"b").write_text("B")
        before = p.tree(self.root)
        self.assertEqual(p.identity(before), p.identity(dict(reversed(list(before.items())))))
        (self.root/"a").touch()
        self.assertEqual(before, p.tree(self.root))
        (self.root/"b").write_text("C")
        self.assertNotEqual(before, p.tree(self.root))

    def test_invalid_array(self):
        f = self.root/"array.c"
        for text in ("", "const uint8_t test[] = {0x01,};", "const uint8_t test[] = {bad};"):
            f.write_text(text)
            with self.assertRaises(ValueError):
                p.bytecode(f)

    def test_declared_length(self):
        c = Path("firmware/Core/mrubyc/bench_arithmetic.c")
        bad = self.root/"bad.c"
        bad.write_text(c.read_text().replace("0x7a,", "0x7b,", 1))
        with self.assertRaises(ValueError):
            p.bytecode(bad)

    def test_unavailable_mrbc(self):
        self.assertIsNone(p.candidate_mrbc(None))
        self.assertIsNone(p.candidate_mrbc(self.root/"missing"))

    def test_isolation(self):
        project = self.root/".cproject"
        project.write_text('<root><configuration artifactExtension="elf" '
                           'prebuildStep="cd /elsewhere"/></root>')
        with self.assertRaisesRegex(ValueError, "unexpected prebuild"):
            p.check_build_copy(self.root)

    def test_malformed_inputs(self):
        for fn, val in [(p.commands, ""), (p.linkage, "LOAD /test"), (p.policy, {})]:
            with self.assertRaises(ValueError):
                fn(val)

    def test_inconsistent_macros(self):
        macros = {k: v for (k,_), v in zip(p.BIT_FIELDS, "1111110")}
        macros.update(MRBC_SRC_VM_CONFIG_H_="", MRBC_DEBUG="", **{"assert":"__assert_func"})
        units = {"a":{"macros":macros}, "b":{"macros":dict(macros)}}
        self.assertTrue(p.policy(units)["runtime_debug"])
        for key in ("MRBC_DEBUG", "NDEBUG", "assert", "MRBC_ENABLE_MEMORY_REPORT"):
            edited = copy.deepcopy(units)
            if key == "MRBC_DEBUG":
                del edited["a"]["macros"][key]
            else:
                edited["a"]["macros"][key] = "0"
            with self.assertRaises(ValueError):
                p.policy(edited)

    def test_missing_process(self):
        with self.assertRaises(KeyError):
            p.toolchain([])

    def test_manifest_schema(self):
        p.dump(self.root/"manifest.json", {"schema":"future"})
        with self.assertRaisesRegex(ValueError, "unsupported"):
            p.verify(self.root)

    def test_exclusive_write(self):
        p.dump(self.root/"data", {})
        with self.assertRaises(FileExistsError):
            p.dump(self.root/"data", {})

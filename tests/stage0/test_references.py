"""Reference selection and fail-closed checks, run from the repository root."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import firmware_provenance as fp


class ReferenceTests(unittest.TestCase):
    def test_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xml = root / ".cproject"
            for ref in ("R0-C", "R0-P"):
                xml.write_bytes(Path("firmware/.cproject").read_bytes())
                fp.select_reference(root, ref)
                self.assertEqual(xml.read_text().count("MRBC_RUNTIME_DEBUG="), 1)
                self.assertEqual(xml.read_text().count('value="NDEBUG"'), int(ref == "R0-P"))
            xml.write_text("")
            with self.assertRaises(ValueError):
                fp.select_reference(root, "R0-P")

    def test_mismatches(self):
        config = dict(bits="0000000", override="0", ndebug=True, runtime_debug=False)
        row = ["a.c", "-Os", "-DMRBC_RUNTIME_DEBUG=0", "-DNDEBUG"]
        fp.check_reference("R0-P", "Release", config, [row])
        for change in [dict(bits="1111110"), dict(ndebug=False), dict(runtime_debug=True),
                       dict(override=None)]:
            with self.assertRaises(ValueError):
                fp.check_reference("R0-P", "Release", config | change, [row])
        for bad in [row[:-1], row + ["-O0"], row[:2]]:
            with self.assertRaises(ValueError):
                fp.check_reference("R0-P", "Release", config, [row, bad])

    def test_conflicts(self):
        for mode, bits in [("Debug", None), ("Release", "1111110")]:
            with self.assertRaisesRegex(ValueError, "invalid reference options"):
                fp.collect(None, mode, None, bits, "R0-C")

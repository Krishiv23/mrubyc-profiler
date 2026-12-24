from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import os

archive = unittest.skipUnless(os.environ.get("MRUBYC_ARCHIVE_TESTS") == "1", "requires original integration archive")

from build_demo import specification
import profile_pipeline as p


@archive
class Builds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = specification()

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)/"trial"

    def test_failed_build(self):
        with patch.object(p.fp,"collect",side_effect=RuntimeError("compiler stopped")), self.assertRaises(RuntimeError):
            p.rebuild(self.spec,"candidate",self.out)
        self.assertIn("compiler stopped",(self.out/"failure.json").read_text())
        self.assertEqual(p.ex.read(self.out/"intent.json")["recipe"]["profile"]["mask"],3)
        with self.assertRaises(ValueError):
            p.reuse(self.out)
        with self.assertRaises(FileExistsError):
            p.rebuild(self.spec,"baseline",self.out)

    def test_interrupted(self):
        self.out.mkdir()
        (self.out/"result.json.pending").write_text("{")
        with self.assertRaisesRegex(ValueError,"interrupted"):
            p.reuse(self.out)

    def test_wrong_workload(self):
        spec = dict(self.spec,workload=dict(self.spec["workload"],sha256="0"*64))
        with self.assertRaisesRegex(ValueError,"workload mismatch"):
            p.rebuild(spec,"baseline",self.out)
        self.assertFalse(self.out.exists())

    def test_inside_source(self):
        with self.assertRaisesRegex(ValueError,"inside firmware"):
            p.rebuild(self.spec,"baseline",Path("firmware/no-build"))

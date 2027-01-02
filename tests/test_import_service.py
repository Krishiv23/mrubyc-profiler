import json
import tempfile
import unittest

from pathlib import Path

from mrubyc_profiler_studio.importer.import_service import (
    import_capture,
)


FIXTURE = (
    Path(__file__).parents[1]
    / "studio/samples"
    / "five_task_run_01.txt"
)


class TestImportService(unittest.TestCase):

    def test_complete_import_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = import_capture(
                FIXTURE,
                Path(tmp) / "sessions",
                report_index=1,
            )

            self.assertEqual(result.report_count, 4)
            self.assertTrue(result.json_path.is_file())
            self.assertTrue(result.capture_path.is_file())

            exported = json.loads(
                result.json_path.read_text(encoding="utf-8")
            )

            self.assertEqual(exported["schema_version"], 1)
            self.assertEqual(len(exported["tasks"]), 5)
            self.assertEqual(
                exported["system"]["total_dispatches"], 40
            )

    def test_original_capture_preserved_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = import_capture(
                FIXTURE,
                Path(tmp) / "sessions",
            )

            self.assertEqual(
                result.capture_path.read_bytes(),
                FIXTURE.read_bytes(),
            )

    def test_duplicate_report_can_be_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = import_capture(
                FIXTURE,
                Path(tmp) / "sessions",
                report_index=2,
            )

            self.assertEqual(
                result.session.source.report_index, 2
            )
            self.assertEqual(
                result.session.source.duplicate_of, 1
            )

            self.assertTrue(
                any(
                    "duplicates report 1" in warning
                    for warning in result.session.diagnostics.warnings
                )
            )

    def test_invalid_report_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                import_capture(
                    FIXTURE,
                    Path(tmp) / "sessions",
                    report_index=10,
                )

    def test_missing_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                import_capture(
                    Path(tmp) / "missing.txt",
                    Path(tmp) / "sessions",
                )


if __name__ == "__main__":
    unittest.main()

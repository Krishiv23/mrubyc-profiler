import unittest
from pathlib import Path

from mrubyc_profiler_studio.importer.report_splitter import split_reports


FIXTURE = (
    Path(__file__).parents[1]
    / "studio/samples"
    / "five_task_run_01.txt"
)


class TestReportSplitter(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.text = FIXTURE.read_text(encoding="utf-8")

    def test_detects_four_reports(self):
        result = split_reports(self.text)
        self.assertEqual(len(result.reports), 4)

    def test_report_boundaries(self):
        result = split_reports(self.text)

        self.assertEqual(
            [r.start_line for r in result.reports],
            [2, 232, 462, 692],
        )

        self.assertEqual(
            [r.end_line for r in result.reports],
            [230, 460, 690, 920],
        )

    def test_all_reports_are_complete(self):
        result = split_reports(self.text)

        self.assertTrue(
            all(report.complete for report in result.reports)
        )

    def test_detects_duplicate_reports(self):
        result = split_reports(self.text)

        self.assertEqual(
            [r.duplicate_of for r in result.reports],
            [None, 1, 1, 1],
        )

        self.assertEqual(len(result.warnings), 3)

    def test_fingerprints_match(self):
        result = split_reports(self.text)

        fingerprints = {
            report.sha256 for report in result.reports
        }

        self.assertEqual(len(fingerprints), 1)

    def test_crlf_and_missing_final_newline(self):
        converted = self.text.replace("\n", "\r\n").rstrip("\r\n")

        result = split_reports(converted)

        self.assertEqual(len(result.reports), 4)
        self.assertTrue(all(r.complete for r in result.reports))

        self.assertEqual(
            len({r.sha256 for r in result.reports}),
            1,
        )

    def test_detects_incomplete_last_report(self):
        closing_separator = "========================================"
        incomplete = self.text.rsplit(closing_separator, 1)[0]

        result = split_reports(incomplete)

        self.assertEqual(len(result.reports), 4)
        self.assertTrue(
            all(r.complete for r in result.reports[:3])
        )
        self.assertFalse(result.reports[-1].complete)

    def test_no_report_header(self):
        result = split_reports("Booting STM32...\nApplication output\n")

        self.assertEqual(len(result.reports), 0)
        self.assertTrue(result.warnings)


if __name__ == "__main__":
    unittest.main()

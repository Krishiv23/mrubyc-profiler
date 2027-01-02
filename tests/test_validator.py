import unittest
from pathlib import Path

from mrubyc_profiler_studio.importer.report_splitter import split_reports
from mrubyc_profiler_studio.importer.parser import parse_report
from mrubyc_profiler_studio.importer.validator import validate_session


FIXTURE = (
    Path(__file__).parents[1]
    / "studio/samples"
    / "five_task_run_01.txt"
)


class TestProfilerValidator(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        capture = FIXTURE.read_text(encoding="utf-8")
        report = split_reports(capture).reports[0]

        cls.session = parse_report(
            report,
            capture,
            FIXTURE.name,
        )

    def setUp(self):
        # Give each test an independent session.
        import copy
        self.session = copy.deepcopy(self.session_template)

    @classmethod
    def setUpClass(cls):
        capture = FIXTURE.read_text(encoding="utf-8")
        report = split_reports(capture).reports[0]
        cls.session_template = parse_report(
            report, capture, FIXTURE.name
        )

    def test_reference_capture_passes(self):
        checks = validate_session(self.session)

        self.assertGreaterEqual(len(checks), 10)

        failed = [
            check for check in checks
            if check.status == "failed"
        ]

        self.assertEqual(failed, [])

    def test_task_cycle_mismatch_detected(self):
        self.session.tasks[0].execution.total_vm_cycles += 1

        checks = validate_session(self.session)
        result = next(
            check for check in checks
            if check.code == "task_vm_cycle_sum"
        )

        self.assertEqual(result.status, "failed")

    def test_opcode_count_mismatch_detected(self):
        self.session.opcode_distribution[0].executions += 10

        checks = validate_session(self.session)
        result = next(
            check for check in checks
            if check.code == "opcode_fetch_sum"
        )

        self.assertEqual(result.status, "failed")

    def test_missing_values_generate_warnings(self):
        self.session.execution.system_clock_hz = None

        checks = validate_session(self.session)
        result = next(
            check for check in checks
            if check.code == "execution_time"
        )

        self.assertEqual(result.status, "warning")

    def test_memory_mismatch_detected(self):
        self.session.allocation.block_walk_usable_bytes_after += 1

        checks = validate_session(self.session)
        result = next(
            check for check in checks
            if check.code == "live_memory_after"
        )

        self.assertEqual(result.status, "failed")


if __name__ == "__main__":
    unittest.main()

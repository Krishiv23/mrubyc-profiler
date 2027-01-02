import copy
import unittest
from pathlib import Path

from mrubyc_profiler_studio.importer.parser import parse_report
from mrubyc_profiler_studio.importer.report_splitter import split_reports
from mrubyc_profiler_studio.comparison import compare_sessions


FIXTURE = (
    Path(__file__).parents[1]
    / "studio/samples"
    / "five_task_run_01.txt"
)


class TestComparisonEngine(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        capture = FIXTURE.read_text(encoding="utf-8")
        report = split_reports(capture).reports[0]

        session = parse_report(
            report,
            capture,
            FIXTURE.name,
        )

        cls.baseline = session.to_dict()

    def setUp(self):
        self.baseline = copy.deepcopy(self.baseline_template)
        self.candidate = copy.deepcopy(self.baseline_template)

    @classmethod
    def setUpClass(cls):
        capture = FIXTURE.read_text(encoding="utf-8")
        report = split_reports(capture).reports[0]
        parsed = parse_report(report, capture, FIXTURE.name)
        cls.baseline_template = parsed.to_dict()

    def test_identical_sessions_have_zero_deltas(self):
        result = compare_sessions(self.baseline, self.candidate)

        total = next(
            row for row in result["execution"]
            if row["label"] == "Whole benchmark cycles"
        )

        self.assertEqual(total["delta"], 0)
        self.assertEqual(total["delta_percent"], 0)

    def test_execution_delta(self):
        self.candidate["execution"]["total_cycles"] += 1000

        result = compare_sessions(self.baseline, self.candidate)

        total = next(
            row for row in result["execution"]
            if row["label"] == "Whole benchmark cycles"
        )

        self.assertEqual(total["delta"], 1000)
        self.assertAlmostEqual(
            total["delta_percent"],
            1000 / 18473433 * 100,
        )

    def test_opcode_delta(self):
        candidate_opcode = next(
            row for row in self.candidate["opcode_cycle_cost"]
            if row["name"] == "OP_ADD"
        )

        candidate_opcode["total_cycles"] += 50000

        result = compare_sessions(self.baseline, self.candidate)

        opcode = next(
            row for row in result["opcodes"]
            if row["name"] == "OP_ADD"
        )

        self.assertEqual(opcode["total_cycles"]["delta"], 50000)

    def test_candidate_only_opcode(self):
        self.candidate["opcode_cycle_cost"].append({
            "name": "OP_NEW",
            "executions": 10,
            "total_cycles": 1000,
            "average_cycles": 100.0,
            "cycle_share_percent": 0.5,
        })

        result = compare_sessions(self.baseline, self.candidate)

        opcode = next(
            row for row in result["opcodes"]
            if row["name"] == "OP_NEW"
        )

        self.assertEqual(opcode["presence"], "candidate_only")
        self.assertIsNone(opcode["total_cycles"]["baseline"])

    def test_task_delta(self):
        self.candidate["tasks"][2]["execution"]["total_vm_cycles"] += 250000

        result = compare_sessions(self.baseline, self.candidate)

        task = next(
            row for row in result["tasks"]
            if row["name"] == "arithmetic"
        )

        self.assertEqual(task["total_vm_cycles"]["delta"], 250000)

    def test_memory_comparison(self):
        self.candidate["allocation"]["peak_live_usable_bytes"] = 14000

        result = compare_sessions(self.baseline, self.candidate)

        metric = next(
            row for row in result["memory"]
            if row["label"] == "Peak live usable bytes"
        )

        self.assertEqual(metric["delta"], 14000 - 12352)

    def test_scheduler_totals(self):
        result = compare_sessions(self.baseline, self.candidate)

        yields = next(
            row for row in result["scheduler"]
            if row["label"] == "Voluntary yields"
        )

        self.assertEqual(yields["baseline"], 10)
        self.assertEqual(yields["candidate"], 10)

    def test_system_clock_mismatch_warning(self):
        self.candidate["execution"]["system_clock_hz"] = 72000000

        result = compare_sessions(self.baseline, self.candidate)

        codes = {
            warning["code"]
            for warning in result["compatibility"]["warnings"]
        }

        self.assertIn("system_clock", codes)

    def test_missing_target_is_reported(self):
        result = compare_sessions(self.baseline, self.candidate)

        codes = {
            warning["code"]
            for warning in result["compatibility"]["warnings"]
        }

        self.assertIn("target_unknown", codes)

    def test_identical_capture_warning(self):
        result = compare_sessions(self.baseline, self.candidate)

        codes = {
            warning["code"]
            for warning in result["compatibility"]["warnings"]
        }

        self.assertIn("identical_capture", codes)

    def test_zero_baseline_has_no_percentage(self):
        self.baseline["execution"]["total_cycles"] = 0
        self.candidate["execution"]["total_cycles"] = 100

        result = compare_sessions(self.baseline, self.candidate)

        metric = next(
            row for row in result["execution"]
            if row["label"] == "Whole benchmark cycles"
        )

        self.assertEqual(metric["delta"], 100)
        self.assertIsNone(metric["delta_percent"])


if __name__ == "__main__":
    unittest.main()

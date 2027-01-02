import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from mrubyc_profiler_studio.comparison import compare_sessions
from mrubyc_profiler_studio.comparison_export import (
    comparison_to_csv,
    create_comparison_document,
    save_comparison,
)
from mrubyc_profiler_studio.importer.parser import parse_report
from mrubyc_profiler_studio.importer.report_splitter import split_reports


FIXTURE = (
    Path(__file__).parents[1]
    / "studio/samples"
    / "five_task_run_01.txt"
)


class TestComparisonExport(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        capture = FIXTURE.read_text(encoding="utf-8")
        report = split_reports(capture).reports[0]

        parsed = parse_report(report, capture, FIXTURE.name)
        cls.baseline = parsed.to_dict()

        cls.candidate = json.loads(json.dumps(cls.baseline))
        cls.candidate["metadata"]["session_id"] = "candidate-test-session"
        cls.candidate["execution"]["total_cycles"] += 1000

        cls.analysis = compare_sessions(
            cls.baseline,
            cls.candidate,
        )

    def setUp(self):
        self.document = create_comparison_document(
            self.analysis,
            self.baseline,
            self.candidate,
            title="Arithmetic workload experiment",
            notes="Double arithmetic loop iteration count.",
            changed_variables=["Arithmetic loop: 5000 -> 10000"],
            controlled_variables=["System clock: 84 MHz"],
        )

    def test_comparison_document_metadata(self):
        self.assertEqual(
            self.document["comparison_schema_version"], 1
        )
        self.assertEqual(
            self.document["title"],
            "Arithmetic workload experiment",
        )
        self.assertEqual(
            self.document["experiment"]["changed_variables"],
            ["Arithmetic loop: 5000 -> 10000"],
        )

    def test_session_provenance_is_preserved(self):
        references = self.document["session_references"]

        self.assertEqual(
            references["baseline"]["capture_sha256"],
            self.baseline["source"]["capture_sha256"],
        )

        self.assertEqual(
            references["candidate"]["session_id"],
            "candidate-test-session",
        )

    def test_json_save_and_reload(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = save_comparison(self.document, tmp)

            self.assertTrue(path.is_file())

            restored = json.loads(
                path.read_text(encoding="utf-8")
            )

            self.assertEqual(
                restored["comparison_id"],
                self.document["comparison_id"],
            )

            self.assertIn("analysis", restored)

    def test_csv_contains_all_analysis_categories(self):
        content = comparison_to_csv(self.document)
        rows = list(csv.DictReader(io.StringIO(content)))

        categories = {row["category"] for row in rows}

        self.assertEqual(
            categories,
            {"execution", "opcode", "task", "memory", "scheduler"},
        )

    def test_csv_contains_opcode_measurements(self):
        content = comparison_to_csv(self.document)
        rows = list(csv.DictReader(io.StringIO(content)))

        add_row = next(
            row for row in rows
            if row["category"] == "opcode"
            and row["entity"] == "OP_ADD"
            and row["metric"] == "Total measured cycles"
        )

        self.assertEqual(add_row["baseline"], "326417")
        self.assertEqual(add_row["unit"], "cycles")

    def test_csv_retains_candidate_only_presence(self):
        modified = json.loads(json.dumps(self.document))

        modified["analysis"]["opcodes"].append({
            "name": "OP_NEW",
            "presence": "candidate_only",
            "total_cycles": {
                "label": "Total measured cycles",
                "baseline": None,
                "candidate": 100,
                "delta": None,
                "delta_percent": None,
                "unit": "cycles",
            },
        })

        rows = list(
            csv.DictReader(
                io.StringIO(comparison_to_csv(modified))
            )
        )

        new_row = next(
            row for row in rows
            if row["entity"] == "OP_NEW"
        )

        self.assertEqual(new_row["presence"], "candidate_only")
        self.assertEqual(new_row["baseline"], "")

    def test_existing_comparison_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            save_comparison(self.document, tmp)

            with self.assertRaises(FileExistsError):
                save_comparison(self.document, tmp)


if __name__ == "__main__":
    unittest.main()

"""Stage 4 service checks using public fixtures and a private temporary store."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mrubyc_profiler_studio.web import api, jobs, service
import profile_environment
import profile_validation


class LocalStudio(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict("os.environ", {"MRUBYC_STUDIO_STORE": self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.fixture = service.ROOT / "studio/tests/fixtures/five_task_run_01.txt"
        self.m2 = service.ROOT / "prototypes/stage1/fixtures/v2/summary.m2"

    def upload(self, kind, payload, name="capture.txt"):
        return service.ingest(kind, payload, name)

    def test_health_and_all_definitions(self):
        self.assertEqual(api.health()["summary_metrics"], 40)
        metrics = api.metrics()
        self.assertEqual(set(metrics), set(profile_validation.MVP))
        self.assertEqual(metrics["app.cycles"]["limit"], "18446744073709551615")

    def test_uart_grouping_and_duplicate_store(self):
        raw = self.fixture.read_bytes() * 2
        first = self.upload("uart", raw)
        second = self.upload("uart", raw, "different-name.txt")
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(api.imports()["imports"]), 1)
        inspection = api.inspection(first["id"])
        self.assertEqual(inspection["timing"], "unassured")
        self.assertEqual(inspection["reports"][1]["source"]["duplicate_of"], 1)
        self.assertEqual((Path(self.temp.name) / "imports" / first["id"] / "capture.txt").read_bytes(), raw)

    def test_m2_without_provenance_and_truncated_frame(self):
        raw = self.m2.read_bytes()
        record = self.upload("m2", raw)
        data = api.inspection(record["id"])
        self.assertEqual((data["comparison"], data["timing"]), ("PROHIBITED", "unknown"))
        self.assertEqual(data["findings"][0]["code"], "NO_CAPTURE_PLAN")
        self.assertTrue(data["wire_fields"]["records"])
        truncated = self.upload("m2", raw.split(b"END ")[0])
        self.assertEqual(truncated["status"], "incomplete")
        data = api.inspection(truncated["id"])
        self.assertEqual(data["findings"][0]["code"], "MISSING_END")
        self.assertNotIn("wire_fields", data)

    def test_refuses_paths_unsupported_operations_and_oversized_input(self):
        with self.assertRaisesRegex(ValueError, "plain filename"):
            self.upload("uart", b"x", "../secret")
        with self.assertRaisesRegex(ValueError, "within 16 MiB"):
            self.upload("m2", b"x" * (service.MAX_UPLOAD + 1))
        with self.assertRaisesRegex(ValueError, "Invalid evidence ID"):
            service.inspection("invalid-key")
        with self.assertRaisesRegex(ValueError, "choose suite"):
            jobs.create("arbitrary-command", "Purpose", "Hypothesis")
        self.assertEqual(api.imports(), {"imports": []})

    def test_unsupported_session_and_report_versions(self):
        for kind in ("session", "report"):
            item = self.upload(kind, b'{"schema":"unknown/1"}')
            self.assertEqual(item["status"], "invalid")

    def test_private_storage_and_report_determinism(self):
        item = self.upload("uart", self.fixture.read_bytes())
        first = service.directory("imports", item["id"])
        self.assertTrue(first.is_relative_to(Path(self.temp.name)))
        from mrubyc_profiler_studio.web.api import uart_report
        doc = uart_report(item["id"], False)
        self.assertEqual(doc, uart_report(item["id"], True))
        package = Path(self.temp.name) / "reports" / item["id"]
        self.assertTrue((package / "index.html").is_file())
        (package / "report.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "report mismatch"):
            uart_report(item["id"], True)

    def test_synthetic_clock_and_unavailable_rows(self):
        session = json.loads(self.m2.with_suffix(".json").read_text())
        self.assertEqual(profile_validation.timing(session, "U", False), "invalid")
        self.assertEqual(profile_validation.timing(session, "E", True), "limited")
        self.assertEqual(len(service.summaries({})), 40)
        self.assertTrue(all("value" not in m["row"] for m in service.summaries({})))
        self.assertEqual(service.wire([2**64-1, "17/9"]), ["18446744073709551615", "17/9"])

    def test_case_oracle_matches_independent_known_answers(self):
        rows = profile_environment.oracle()
        self.assertEqual((rows[0]["sample"], rows[3]["filtered"], rows[-1]["checksum"]), (195, 220, 562028))
        first = profile_environment.definition("fresh")
        second = profile_environment.definition("ring")
        self.assertEqual(first["expected"], second["expected"])
        self.assertEqual(list(first["expected"].values()), [116688, 116323, 233, 150977, 562028])


    def test_archive_flag_does_not_change_evidence(self):
        raw = self.fixture.read_bytes()
        item = self.upload("uart", raw)
        identifier = item["id"]
        before = service.inspection(identifier)
        self.assertTrue(service.set_archived(identifier, True)["archived"])
        self.assertTrue(service.imports()[0]["archived"])
        self.assertFalse(service.set_archived(identifier, False)["archived"])
        self.assertEqual(service.inspection(identifier), before)
        retained = service.directory("imports", identifier) / "capture.txt"
        self.assertEqual(retained.read_bytes(), raw)

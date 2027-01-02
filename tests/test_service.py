import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from profiler_core import validation
from mrubyc_profiler_studio.web import api, service

ROOT = service.ROOT


class LocalStudio(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict("os.environ", {"MRUBYC_STUDIO_STORE": self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.fixture = service.ROOT / "studio/samples/five_task_run_01.txt"
        self.m2 = service.ROOT / "tests/fixtures/summary.m2"

    def upload(self, kind, payload, name="capture.txt"):
        return service.ingest(kind, payload, name)

    def test_health_and_all_definitions(self):
        self.assertEqual(api.health()["summary_metrics"], 40)
        metrics = api.metrics()
        self.assertEqual(set(metrics), set(service.MVP))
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
        self.assertEqual(api.imports(), {"imports": []})

    def test_unsupported_session_and_report_versions(self):
        for kind in ("session", "report"):
            item = self.upload(kind, b'{"schema":"unknown/1"}')
            self.assertEqual(item["status"], "invalid")

    def test_private_storage_and_report_determinism(self):
        item = self.upload("uart", self.fixture.read_bytes())
        first = service.directory("imports", item["id"])
        store = Path(self.temp.name).resolve(strict=True)
        self.assertTrue(first.is_relative_to(store))
        from mrubyc_profiler_studio.web.api import uart_report
        doc = uart_report(item["id"], False)
        self.assertEqual(doc, uart_report(item["id"], True))
        package = store / "reports" / item["id"]
        self.assertTrue((package / "index.html").is_file())
        (package / "report.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "report mismatch"):
            uart_report(item["id"], True)

    def test_synthetic_clock_and_unavailable_rows(self):
        session = json.loads(self.m2.with_suffix(".json").read_text())
        self.assertEqual(validation.timing(session, "U", False), "invalid")
        self.assertEqual(validation.timing(session, "E", True), "limited")
        self.assertEqual(service.wire([2**64-1, "17/9"]), ["18446744073709551615", "17/9"])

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
    def test_m2_failure_report_exact_bytes_and_eligibility(self):
        frame = (ROOT/"tests/fixtures/summary.m2").read_bytes()
        cases = {
            "MISSING_END": frame.split(b"END ")[0],
            "CRC": frame[:-2] + (b"0" if frame[-2:-1] != b"0" else b"1") + b"\n",
            "REJECT_DEBUG": b"BUILD sample\nREJECT DEBUG\n",
            "PARTIAL_FRAME": b"fragment\n",
        }
        for code, raw in cases.items():
            with self.subTest(code=code):
                item = service.ingest("m2", raw, "capture.m2")
                observed = service.inspection(item["id"])
                self.assertEqual(observed["findings"][0]["code"], code)
                document = api.uart_report(item["id"], False)
                self.assertIn("PROHIBITED", document["summary"])
                self.assertEqual(document, api.uart_report(item["id"], True))
                output = service.directory("reports", document["studio_report_id"])
                for file in ("summary.txt", "diagnosis.csv", "index.html", "report.md", "report.json"):
                    self.assertIn(code, (output/file).read_text())
                self.assertEqual(observed["raw_sha256"], service.fp.digest(raw))

    def test_zip_package_integrity_without_extraction(self):
        item = service.ingest("m2", b"M2 partial\n", "sample.m2")
        doc = api.uart_report(item["id"], False)
        output = service.directory("reports", doc["studio_report_id"])

        def package(extra=None, tamper=False):
            stream = io.BytesIO()
            with ZipFile(stream,"w") as archive:
                for path in output.iterdir():
                    content = b"changed" if tamper and path.name == "report.md" else path.read_bytes()
                    archive.writestr(path.name, content)
                if extra:
                    archive.writestr(extra, b"arbitrary")
            return stream.getvalue()

        valid = service.ingest("package", package(), "capture.zip")
        self.assertEqual(service.inspection(valid["id"])["integrity"], "Checksums match; original inputs unverified")
        self.assertEqual(set(p.name for p in service.directory("imports",valid["id"]).iterdir()),
                         {"report.zip", "inspection.json"})
        for raw in (package("../elsewhere"), package(tamper=True), b"not a package"):
            self.assertEqual(service.ingest("package", raw, "capture.zip")["status"], "invalid")


    def test_old_manifest_is_never_reinterpreted(self):
        item = self.upload("uart", self.fixture.read_bytes())
        uid = item["id"]
        old = service.directory("reports", uid)
        old.mkdir(parents=True)
        manifest = b'{"schema":"mrubyc-profiler/report-input/1"}'
        (old / "manifest.json").write_bytes(manifest)
        with self.assertRaisesRegex(ValueError, "Historical report"):
            api.uart_report(uid, True)
        current = api.uart_report(uid, False)
        self.assertNotEqual(current["studio_report_id"], uid)
        self.assertEqual(current, api.uart_report(uid, True))
        self.assertEqual((old / "manifest.json").read_bytes(), manifest)

    def test_summary_transport(self):
        from profiler_core.contracts import transport, report
        session = report.loads(self.m2.with_suffix(".json").read_bytes())
        frame = self.m2.read_bytes()
        self.assertEqual(transport.encode(session), frame)
        plan = transport.plan(session)
        seen = set()
        decoded = transport.decode(frame, plan, seen)
        self.assertEqual(decoded["session"], session["session"])
        with self.assertRaisesRegex(ValueError, "duplicate session"):
            transport.decode(frame, plan, seen)
        with self.assertRaisesRegex(ValueError, "capture identity"):
            transport.decode(frame, dict(plan, session="f"*32), set())

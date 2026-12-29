"""Corrective Studio regression cases using only maintained fixtures."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import profile_campaign as campaign
from mrubyc_profiler_studio.web import api, jobs, service

ROOT = service.ROOT


class Corrective(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        env = patch.dict("os.environ", {"MRUBYC_STUDIO_STORE": str(self.root)})
        env.start()
        self.addCleanup(env.stop)

    def test_registered_repetitions_are_bounded_and_ordered(self):
        design = campaign.plan("repeat-32-2-ba")
        self.assertEqual([step["arm"] for step in design["steps"]],
                         ["candidate", "baseline", "candidate", "baseline"])
        self.assertEqual(set(design["conditions"]), {"fresh-32"})
        for name in ("repeat-32-1-abba", "repeat-256-8-ab", "repeat-64-16-ab", "repeat-64-1-a"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                campaign.plan(name)

    def test_m2_failure_report_exact_bytes_and_eligibility(self):
        frame = (ROOT/"prototypes/stage1/fixtures/v2/summary.m2").read_bytes()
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

    def test_registered_report_is_read_only_and_label_bound(self):
        item = service.ingest("m2", b"M2 partial\n", "sample.m2")
        doc = api.uart_report(item["id"], False)
        root = service.directory("reports",doc["studio_report_id"])
        with patch.dict("os.environ", {"MRUBYC_STUDIO_EVIDENCE": json.dumps({"original":str(root)})}):
            self.assertEqual(api.registered_evidence(), {"labels":["original"]})
            evidence = service.registered_inspection("original")
            self.assertEqual(evidence["comparison"], "PROHIBITED")
            with self.assertRaises(FileNotFoundError):
                service.registered_inspection(str(root))

    def test_stale_stop_cannot_affect_new_revision(self):
        identifier = "e"*64
        root = jobs.job_path(identifier)
        folder = root/"operation-0000"
        folder.mkdir(parents=True)
        (root/"experiment.json").write_text(json.dumps({"plan":"repeat","id":identifier}))
        (folder/"request.json").write_text(json.dumps({"action":"run","revision":1}))
        with (folder/".active").open("a") as active:
            fcntl.flock(active, fcntl.LOCK_EX)
            self.assertEqual(jobs.detail(identifier)["operations"][0]["status"],"running")
            with self.assertRaises(ValueError):
                jobs.stop(identifier, 2)
            self.assertFalse((folder/"stop").exists())
            with ThreadPoolExecutor(2) as executor:
                requests = [executor.submit(jobs.stop, identifier, 1) for _ in range(2)]
                self.assertEqual(sum(f.exception() is None for f in requests),1)
            self.assertTrue((folder/"stop").exists())
        self.assertEqual(jobs.detail(identifier)["operations"][0]["status"],"interrupted")
        self.assertTrue(jobs.archive(identifier,1,True)["archived"])
        self.assertFalse(jobs.archive(identifier,1,False)["archived"])

    @unittest.skipUnless(shutil.which("ruby"), "optional Ruby host trace interpreter unavailable")
    def test_controller_handoffs_against_independent_host_oracle(self):
        run = subprocess.run(["ruby",str(ROOT/"studio/tests/fixtures/environment_trace.rb")],
                             check=True, capture_output=True, text=True, timeout=15)
        self.assertEqual(len(run.stdout.splitlines()),4)
        self.assertTrue(all("32 samples, 8 packets, 5 completions" in line for line in run.stdout.splitlines()))

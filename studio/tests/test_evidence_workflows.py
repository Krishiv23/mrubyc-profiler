"""Host-only regression tests with disposable local records."""
import fcntl
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from mrubyc_profiler_studio.web import api, app, jobs, service


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("MRUBYC_STUDIO_STORE", str(tmp_path / "empty"))


def test_contended_creation_and_fresh_store():
    with patch.object(jobs.EXECUTOR, "submit") as submit:
        identifier = jobs.create("repeat", "test", "test")
        _, _, folder, _, lock, active = submit.call_args.args
        try:
            assert (folder / "request.json").is_file()
            with pytest.raises(ValueError, match="already active"):
                jobs.create("repeat", "second", "second")
            assert [row["id"] for row in jobs.list_jobs()] == [identifier]
        finally:
            active.close()
            lock.close()
    assert jobs.detail(identifier)["operations"][0]["status"] == "interrupted"


def test_interrupted_review_kept_and_invalid_retry_rejected():
    path = jobs.job_path("f"*64)
    path.mkdir(parents=True)
    (path / "experiment.json").write_text("{}")
    (path / "review.pending.json").write_bytes(b"{")
    with patch.object(jobs, "run_worker", side_effect=ValueError("invalid")):
        with pytest.raises(ValueError, match="refused"):
            jobs.install_review(path.name, b"invalid")
    assert next(path.glob("interrupted-review-*")).read_bytes() == b"{"
    assert next(path.glob("rejected-review-*")).read_bytes() == b"invalid"
    assert not (path / "review.json").exists()


def test_busy_reader_fails_closed():
    path = jobs.job_path("e"*64)
    path.mkdir(parents=True)
    with (path / ".worker.lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        with pytest.raises(ValueError, match="busy"):
            jobs.run_worker(path, "inspect")


def test_uart_pair_identity_duplicate_export_and_raw_drift():
    raw = (Path(__file__).parent / "fixtures/five_task_run_01.txt").read_bytes()
    identifier = service.ingest("uart", raw, "five.txt")["id"]
    assert service.ingest("uart", raw, "renamed.txt")["duplicate"]
    choices = service.imports()[0]["occurrences"]
    key = choices[0]["session_id"]
    assert identifier in key
    assert api.export_import(identifier).body == raw
    baseline = service.comparison_import(key)
    assert baseline["metadata"]["session_id"] == key
    with pytest.raises(HTTPException, match="Identical"):
        app.compare(app.CompareRequest(baseline_session_id=key, candidate_session_id=choices[1]["session_id"]))
    service.set_archived(identifier, True)
    assert service.imports()[0]["occurrences"] == []
    service.set_archived(identifier, False)
    (service.directory("imports", identifier) / "capture.txt").write_bytes(b"changed")
    with pytest.raises(ValueError, match="identity"):
        service.comparison_import(key)
    with pytest.raises(HTTPException):
        api.export_import(identifier)


def test_incomplete_capture_and_corrupt_index():
    identifier = service.ingest("uart", b"partial", "partial.txt")["id"]
    assert service.imports()[0]["occurrences"] == []
    path = service.directory("imports", identifier) / "inspection.json"
    path.write_text(json.dumps({"id": "0"*64, "kind": "uart"}))
    assert service.imports()[0]["status"] == "unavailable"
    with pytest.raises(ValueError, match="identity"):
        service.inspection(identifier)


def test_missing_compiler_refused_before_publication(monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(ValueError, match="C compiler"):
        jobs.create("repeat", "test", "test")
    assert jobs.list_jobs() == []

"""Portable developer checks, without device discovery or a physical target."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
import serial
import serial.tools.list_ports

import profiler
import workload_tools as work
import profile_legacy

ROOT = profiler.ROOT
FIX = ROOT / "studio/tests/fixtures"
A = (FIX / "five_task_run_01.txt").read_bytes()
B = (FIX / "five_task_arithmetic_2x.txt").read_bytes()


def test_cli(tmp_path):
    def cli(*args, success=True):
        result = subprocess.run([sys.executable, ROOT / "profiler.py", *args], cwd=tmp_path,
                                capture_output=True, text=True, timeout=30)
        assert (result.returncode == 0) == success, result
        return result.stdout + result.stderr

    assert profiler.__version__ in cli("--version")
    assert "capture" in cli("--help")
    assert "OPTIONAL" in cli("doctor", "--no-ports", "--mrbc", "missing-tool")
    assert "Cannot find" in cli("compile", ROOT / "workloads/examples/method.rb", "--mrbc", "missing-tool",
                                success=False)


def test_ports(monkeypatch, capsys):
    monkeypatch.setattr(serial.tools.list_ports, "comports", lambda: [Mock(device="COM12", description="VCP")])
    profiler.ports()
    assert "COM12" in capsys.readouterr().out


@pytest.mark.parametrize("chunks,error", [
    ([A, B, b""], None), ([B, KeyboardInterrupt()], None),
    ([b""], "Empty"), ([A, B[:100], b""], "incomplete"),
    ([b"\xff", serial.SerialException("disconnected")], "disconnected"),
])
def test_serial(tmp_path, monkeypatch, chunks, error):
    output = tmp_path / "raw capture.txt"
    link = Mock(in_waiting=4096)
    link.read.side_effect = chunks
    device = Mock(return_value=link)
    monkeypatch.setattr(serial, "Serial", device)
    args = Mock(output=output, preview=False, port="COM12", baud=115200, timeout=1)
    with pytest.raises(ValueError, match=error) if error else contextlib.nullcontext():
        profiler.capture(args)
    device.assert_called_once_with(port=None, baudrate=115200, bytesize=8, parity="N", stopbits=1, timeout=1)
    assert link.port == "COM12" and not link.dtr and not link.rts
    link.write.assert_not_called()
    link.close.assert_called_once()
    with pytest.raises(FileExistsError):
        profiler.capture(args)
    assert output.read_bytes() == b"".join(x for x in chunks if isinstance(x, bytes))


def test_open_failure(tmp_path, monkeypatch):
    device = Mock()
    device.return_value.open.side_effect = serial.SerialException("busy")
    monkeypatch.setattr(serial, "Serial", device)
    with pytest.raises(ValueError, match="permissions"):
        profiler.capture(Mock(output=tmp_path / "raw", port="/dev/mock", baud=115200, timeout=0))


def test_names_and_limits(tmp_path):
    for name in ["not-ok.rb", "2bad.rb", "too_long_for_task.rb", "bad.RB"]:
        f = tmp_path / name
        f.touch()
        with pytest.raises(ValueError):
            work.discover(f)
    assert work.RESERVED.fullmatch("COM3")
    assert work.RESERVED.fullmatch("nul")
    for n in range(6):
        (tmp_path / f"ok{n}.rb").touch()
    with pytest.raises(ValueError, match="1 to 5"):
        work.discover(tmp_path)
    with pytest.raises(ValueError, match="RITE"):
        work.validate(b"RITE0300")


@pytest.mark.parametrize("count,names", [("one", ["arithmetic"]), ("two", ["fresh", "reuse"]),
                                        ("five", ["arithmetic", "control", "method", "preempt", "yield"])])
def test_current_legacy(count, names):
    raw = (FIX / f"host_{count}.txt").read_bytes()
    report = profile_legacy.inspect(raw, "host.txt")["reports"][0]
    assert [t["name"] for t in report["tasks"]] == names
    assert report["status"] == "partial"  # inert DWT, shares N/A
    assert all("unavailable field" in w for w in report["diagnostics"]["warnings"])
    assert report["execution"]["average_cycles_per_fetch"] is None
    assert report["execution"]["average_measured_cycles"] == 0
    if count == "five":
        assert report["tasks"][4]["outcomes"]["voluntary_yields"] == 10
        assert report["tasks"][3]["outcomes"]["scheduler_preemption_requests"] == 5
    # Synthetic parser exercise only. Keep the original fixture unchanged.
    filled = raw.replace(b"N/A", b"0.0%")
    assert profile_legacy.inspect(filled, "example")["reports"][0]["status"] == "descriptive"
    broken = filled.replace(b"Accounting errors:     0", b"Accounting errors:     1")
    assert profile_legacy.inspect(broken, "bad")["reports"][0]["status"] == "invalid"


@contextlib.contextmanager
def server(tmp_path, mode="studio", *, interrupt=False):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        log = tmp_path / "launch.txt"
        with log.open("wb") as out:
            proc = subprocess.Popen([sys.executable, ROOT / "profiler.py", mode, "--store",
                                     tmp_path / "new store", "--no-browser", "--port", str(port)],
                                    cwd=tmp_path, stdout=out, stderr=subprocess.STDOUT,
                                    env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"})
        try:
            for _ in range(300):
                lines = log.read_bytes().decode(errors="replace").splitlines()
                url = next((line.split()[-1] for line in lines if line.startswith("Profiler Studio http")), None)
                if url or proc.poll() is not None:
                    break
                time.sleep(0.1)
            assert url and url.startswith("http://127.0.0.1:") and url != f"http://127.0.0.1:{port}/", lines

            def request(path, body=None, raw=False):
                kind = "application/octet-stream"
                if isinstance(body, dict):
                    body, kind = json.dumps(body).encode(), "application/json"
                req = Request(url + path, body, {"Content-Type": kind, "X-Profiler-Studio": "1"})
                with urlopen(req, timeout=15) as response:
                    return response.read() if raw else json.load(response)

            yield request
            if interrupt:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(timeout=10) == 0, log.read_text(errors="replace")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)


def test_public_journey(tmp_path):
    with server(tmp_path) as request:
        assert request("api/v1/imports") == {"imports": []}
        assert b"app.js" in request("", raw=True)
        assert b"sessionList" in request("static/app.js", raw=True)
        ids = []
        for raw in (A, B):
            path = "api/v1/imports/uart?filename=log.txt"
            item = request(path, raw)
            uid = item["id"]
            assert uid == hashlib.sha256(b"uart\0" + raw).hexdigest()
            assert request(path, raw)["duplicate"]
            assert request(f"api/v1/imports/{uid}/export", raw=True) == raw
            ids.append(uid)
        assert len(request("api/v1/imports/" + ids[0])["reports"]) == 4
        pair = dict(baseline_session_id=f"uart-{ids[0]}-1", candidate_session_id=f"uart-{ids[1]}-1")
        with pytest.raises(HTTPError) as failure:
            request("api/compare", dict(pair, candidate_session_id=f"uart-{ids[0]}-2"))
        assert failure.value.code == 400
        assert "4744021" in json.dumps(request("api/compare", pair))
        saved = request("api/comparisons", pair)["comparison_id"]
        package = f"api/v1/reports/{ids[0]}/"
        request(package + "generate", b"")
        assert request(package + "files/index.html", raw=True)
        for raw, status in [(B[:160], "incomplete"), (b"\xff", "invalid"),
                            (B[:B.index(b"--- MEMORY")] + B[B.index(b"========== MRUBY"):], "partial")]:
            record = request(path, raw)
            inspected = request("api/v1/imports/" + record["id"])
            assert (inspected.get("reports") or [inspected])[0]["status"] == status
    with server(tmp_path, "examples") as request:
        export = f"api/comparisons/{saved}/export."
        refs = request(export + "json")["session_references"]
        for side, raw in (("baseline", A), ("candidate", B)):
            assert refs[side]["session_id"] == pair[side + "_session_id"]
            assert refs[side]["capture_sha256"] == hashlib.sha256(raw).hexdigest()
        assert request(export + "csv", raw=True)
        assert request(package + "verify", b"")["studio_report_id"] == ids[0]


def test_controlled_task_inventory(monkeypatch):
    # The standalone legacy checksum task must never enter a five-file campaign overlay.
    import build_reports
    monkeypatch.setattr(build_reports.shutil, "which", lambda name: sys.executable)
    sources = build_reports.recipe(False, single=True)["sources"]
    names = {Path(name).stem for name in sources if Path(name).name.startswith("bench_")}
    assert names == {"bench_arithmetic", "bench_control", "bench_yield", "bench_method", "bench_preempt"}


@pytest.mark.skipif(os.name != "posix", reason="Requires POSIX SIGINT delivery")
def test_ctrl_c_shutdown(tmp_path):
    with server(tmp_path, interrupt=True) as request:
        assert request("api/v1/health")["status"] == "ok"
    log = (tmp_path / "launch.txt").read_bytes()
    assert b"Application shutdown complete" in log
    assert b"Traceback" not in log

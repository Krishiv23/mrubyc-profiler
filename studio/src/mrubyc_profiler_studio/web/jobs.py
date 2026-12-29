"""Isolated native jobs backed by the Stage 3 campaign and journal authorities."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
if sys.platform != "win32":
    import fcntl
import json
import os
import shutil
import signal
import subprocess
import tempfile
from uuid import uuid4

import firmware_provenance as fp

from .service import ROOT, directory, private_store
from profile_campaign import plan as campaign_plan

ACTIONS = {"prepare", "run", "recover"}
WORKER = Path(__file__).with_name("worker.py")
EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="studio-native")


def init_workspace(workspace):
    original = fp.tree(ROOT / "firmware/Core")
    workspace.mkdir(mode=0o700)
    entries = ("firmware/Core", "benchmarks", "prototypes/stage1", "tests/stage2",
               "tests/stage3", "tests/stage0/host", "studio/src")
    for entry in entries:
        source = ROOT / entry
        if any(item.is_symlink() for item in source.rglob("*")):
            raise ValueError("Native source copy contains a symbolic link")
        shutil.copytree(source, workspace / entry, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "*.log", "*.elf", "*.map", "build", "results"))
    effective = fp.tree(workspace / "firmware/Core")
    if original != effective or original != fp.tree(ROOT / "firmware/Core"):
        raise ValueError("Native firmware inputs changed during isolation")
    fp.dump(workspace.parent / "native-inputs.json",
            dict(scope="firmware/Core", original=original, effective=effective))
    for source in [*ROOT.glob("profile_*.py"), ROOT / "firmware_provenance.py",
                   ROOT / "run_profiler_build_matrix.py"]:
        shutil.copy2(source, workspace / source.name)


def job_path(identifier):
    return directory("experiments", identifier)


def config(path):
    from profile_experiment import read

    if not path.is_dir():
        raise FileNotFoundError("Experiment not found")
    return read(path / "experiment.json")


def environment(workspace):
    paths = (".", "tests/stage2", "studio/src", "prototypes/stage1")
    return dict(os.environ, PYTHONPATH=os.pathsep.join(str(workspace / p) for p in paths))


def run_worker(path, operation, *args, output=None, error=None, locks=()):
    # Even validation takes nonblocking ledger locks. Serialize it with mutation
    # and keep the guard alive in a child if the server exits.
    with (path / ".worker.lock").open("a") as guard:
        if operation in ACTIONS:
            fcntl.flock(guard, fcntl.LOCK_EX)
        else:
            try:
                fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("Experiment busy. Retry after the current operation.") from exc
        return _worker(path, operation, args, output, error, (*locks, guard))


def _worker(path, operation, args, output, error, locks):
    workspace = path / "workspace"
    command = [sys.executable, "-B", str(WORKER), operation, config(path)["plan"], *args]
    process = subprocess.Popen(command, cwd=workspace, env=environment(workspace),
                               stdin=subprocess.DEVNULL, stdout=output or subprocess.PIPE,
                               stderr=error or output or subprocess.PIPE, start_new_session=True,
                               pass_fds=tuple(lock.fileno() for lock in locks))
    try:
        stdout, _ = process.communicate(timeout=600 if operation in ACTIONS else 60)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise ValueError("Worker deadline exceeded. Inspect retained evidence before recovery.")
    if process.returncode:
        if process.returncode < 0:
            raise InterruptedError("Worker interrupted. Reconcile the attempt before resuming.")
        raise ValueError("Worker failed. Inspect the experiment log and attempt history.")
    return json.loads(stdout) if stdout is not None else None


def state(path):
    info = config(path)
    operations = []
    for folder in sorted(path.glob("operation-*")):
        if folder.is_dir():
            record = json.loads((folder / "request.json").read_bytes())
            result = folder / "result.json"
            record["status"] = json.loads(result.read_bytes())["status"] if result.exists() else "interrupted"
            operations.append(record)
    progress = path / "workspace/run/order"
    return dict(info, operations=operations, launched=len(list(progress.glob("*.json"))),
                planned=len(campaign_plan(info["plan"])["steps"]))


def create(plan, purpose, hypothesis, notes="", controls=""):
    campaign_plan(plan)
    if not shutil.which("cc"):
        raise ValueError("Native preparation needs a C compiler. Make cc available on PATH and retry.")
    identifier = uuid4().hex + uuid4().hex
    info = dict(id=identifier, plan=plan, purpose=purpose, hypothesis=hypothesis,
                notes=notes, controls=controls, origin="native")
    submit(identifier, "prepare", 0, creation=info)
    return identifier


def execute(path, folder, action, lock, active):
    status = "failed"
    try:
        with (folder / "worker.log").open("xb") as log:
            try:
                if action == "prepare":
                    init_workspace(path / "workspace")
                args = (str(folder / "stop"),) if action == "run" else ()
                # Leave stdout as a bounded structured result and retain its exact projection.
                data = run_worker(path, action, *args, error=log, locks=(lock, active))
                log.write((json.dumps(data) + "\n").encode())
                if data.get("stopped"):
                    status = "paused"
                elif action == "run" and data["completed"] != data["planned"]:
                    status = "failed"
                elif action == "recover" and data["phase"] == "completed":
                    status = "exhausted"
                else:
                    status = "completed"
            except InterruptedError as exc:
                log.write((str(exc) + "\n").encode())
                status = "interrupted"
            except Exception as exc:
                log.write((str(exc) + "\n").encode())
    finally:
        try:
            pipe_result(folder, status)
        finally:
            active.close()
            lock.close()


def pipe_result(folder, status):
    temporary = folder / ".result"
    temporary.write_text(json.dumps(dict(status=status)))
    temporary.rename(folder / "result.json")


def submit(identifier, action, expected, *, creation=None):
    path = job_path(identifier)
    store_lock = private_store() / ".native.lock"
    store_lock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = store_lock.open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if creation is not None:
            operations = []
        else:
            operations = state(path)["operations"]
        if len(operations) != expected:
            raise ValueError("Experiment has changed. Refresh before submitting another operation.")
        previous = operations[-1] if operations else {}
        if (path / "archived").exists():
            raise ValueError("Restore the archived experiment before execution")
        if action == "prepare" and previous:
            raise ValueError("Preparation is single-use")
        if action == "run" and not (previous.get("status") == "completed" and
                                     previous.get("action") in ("prepare", "recover") or
                                     previous.get("action") == "run" and previous.get("status") == "paused"):
            raise ValueError("Run requires completed preparation or explicit recovery")
        if action == "recover" and not (previous.get("action") in {"run", "recover"}
                                         and previous.get("status") in {"failed", "interrupted"}):
            raise ValueError("Recovery needs an attempted run")
        folder = path / f"operation-{expected:04d}"
        parent = path.parent if creation is not None else path
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".operation-", dir=parent) as staging:
            pending = Path(staging) / "operation"
            pending.mkdir(mode=0o700)
            fp.dump(pending / "request.json", dict(action=action, revision=expected + 1))
            active = (pending / ".active").open("a")
            try:
                fcntl.flock(active, fcntl.LOCK_EX)
                if creation is None:
                    pending.rename(folder)
                else:
                    # Publish the intent and its locked first request together.
                    draft = Path(staging) / "draft"
                    draft.mkdir(mode=0o700)
                    fp.dump(draft / "experiment.json", creation)
                    pending.rename(draft / folder.name)
                    draft.rename(path)
                EXECUTOR.submit(execute, path, folder, action, lock, active)
            except BaseException:
                active.close()
                raise
    except BlockingIOError as exc:
        lock.close()
        raise ValueError("A native job is already active") from exc
    except BaseException:
        lock.close()
        raise


def list_jobs():
    root = private_store() / "experiments"
    result = []
    for path in sorted(root.iterdir()) if root.is_dir() else ():
        if (path / "experiment.json").is_file() and path.resolve() == path:
            result.append(detail(path.name))
    return result


def detail(identifier):
    path = job_path(identifier)
    result = state(path)
    operations = result["operations"]
    if operations and operations[-1]["status"] == "interrupted":
        folder = path / f"operation-{len(operations)-1:04d}"
        with (folder / ".active").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                # Recheck the final result now that an active writer is known.
                latest = state(path)["operations"][-1]
                operations[-1] = dict(latest, status="running" if latest["status"] == "interrupted"
                                      else latest["status"])
    if operations:
        folder = path / f"operation-{len(operations)-1:04d}"
        result["stop_requested"] = (folder / "stop").is_file()
    result["archived"] = (path / "archived").is_file()
    return result


def stop(identifier, revision):
    path = job_path(identifier)
    info = detail(identifier)
    operations = info["operations"]
    if len(operations) != revision or not operations or (
        operations[-1]["action"], operations[-1]["status"]
    ) != ("run", "running"):
        raise ValueError("Only the current running revision can be stopped")
    folder = path / f"operation-{revision-1:04d}"
    try:
        with (folder / "stop").open("xb"):
            pass
    except FileExistsError:
        raise ValueError("Stop already requested")
    return detail(identifier)


def archive(identifier, revision, archived):
    path = job_path(identifier)
    with (private_store() / ".native.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Wait for the active native job")
        if len(state(path)["operations"]) != revision:
            raise ValueError("Experiment has changed. Refresh first.")
        marker = path / "archived"
        if archived:
            marker.touch(mode=0o600)
        else:
            marker.unlink(missing_ok=True)
    return detail(identifier)


def install_review(identifier, raw):
    path = job_path(identifier)
    config(path)
    with (path / ".report.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        review = path / "review.json"
        if review.exists():
            raise ValueError("A review record is already retained for this experiment")
        pending = path / "review.pending.json"
        if pending.exists():
            pending.rename(path / ("interrupted-review-" + uuid4().hex + ".json"))
        with pending.open("xb") as stream:
            stream.write(raw)
        try:
            run_worker(path, "check-review")
        except ValueError:
            pending.rename(path / ("rejected-review-" + uuid4().hex + ".json"))
            raise ValueError("Review refused. Check design, heads, measurements and assertion values.")
        pending.rename(review)
    return {"status": "matched"}


def make_report(identifier, operation):
    path = job_path(identifier)
    config(path)
    with (private_store() / ".native.lock").open("a") as native:
        try:
            fcntl.flock(native, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Wait for the active native operation before generating a report")
        with (path / ".report.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            worker = "verify-report" if operation == "verify" else "report"
            return run_worker(path, worker)

"""Versioned local HTTP interface for Stage 3 engineering evidence."""
from pathlib import Path
import os
import re

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

import profile_campaign as campaign
import profile_environment as environment
import profile_eligibility as gate
import profile_reporting as reporting
import profile_resources as resources
import profile_workloads as workloads

from . import jobs, service

router = APIRouter(prefix="/api/v1")


class ExperimentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str = Field(max_length=32)
    purpose: str = Field(min_length=1, max_length=240)
    hypothesis: str = Field(min_length=1, max_length=500)
    notes: str = Field(default="", max_length=1500)
    controlled_variables: str = Field(default="", max_length=500)


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int = Field(ge=1)


def invoke(function, *args, **kwargs):
    try:
        return service.wire(function(*args, **kwargs))
    except FileNotFoundError as exc:
        raise HTTPException(404, "Local evidence is missing") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)[:500]) from exc
    except OSError as exc:
        raise HTTPException(409, "Local evidence or storage operation failed") from exc


@router.get("/health")
def health():
    return dict(status="ok", version=1, physical="deferred", native_plans=list(campaign.BLOCKS) + ["suite"],
                imports=list(service.KINDS), summary_metrics=len(service.MVP),
                large_integers="decimal strings beyond JavaScript safe integer range")


@router.get("/metrics")
def metrics():
    return service.wire(service.MVP)


@router.get("/imports")
def imports():
    return {"imports": invoke(service.imports)}


async def upload(request, limit):
    raw = bytearray()
    async for block in request.stream():
        if len(raw) + len(block) > limit:
            raise HTTPException(413, "Upload exceeds the size limit")
        raw.extend(block)
    return bytes(raw)


@router.post("/imports/{kind}", status_code=201)
async def ingest(kind: str, request: Request, filename: str):
    from starlette.concurrency import run_in_threadpool

    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Expected application/octet-stream")
    if kind not in service.KINDS:
        raise HTTPException(404, "Unsupported capture format")
    limit = {"observation": 4194304, "uart": service.MAX_UPLOAD, "m2": 37200, "session": 65536, "report": 2 * 1024 * 1024, "package": service.MAX_UPLOAD}[kind]
    raw = await upload(request, limit)
    return await run_in_threadpool(invoke, service.ingest, kind, raw, filename)


@router.get("/imports/{identifier}")
def inspection(identifier: str):
    return invoke(service.inspection, identifier)


@router.get("/imports/{identifier}/export")
def export_import(identifier: str):
    item = invoke(service.inspection, identifier)
    raw = invoke(service.checked_raw, item)
    name = service.KINDS[item["kind"]]
    return Response(raw, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/workloads")
def registry():
    return invoke(workloads.registry)


@router.get("/experiments")
def experiments():
    return {"experiments": invoke(jobs.list_jobs)}


@router.post("/experiments", status_code=202)
def prepare(request: ExperimentRequest):
    return {"id": invoke(jobs.create, request.plan, request.purpose, request.hypothesis,
                         request.notes, request.controlled_variables)}


@router.get("/experiments/{identifier}")
def experiment(identifier: str):
    return invoke(jobs.detail, identifier)


@router.post("/experiments/{identifier}/actions/{action}", status_code=202)
def action(identifier: str, action: str, request: Revision):
    if action == "stop":
        return invoke(jobs.stop, identifier, request.revision)
    if action in {"archive", "restore"}:
        return invoke(jobs.archive, identifier, request.revision, action == "archive")
    if action not in {"run", "recover"}:
        raise HTTPException(404, "Unsupported action")
    invoke(jobs.submit, identifier, action, request.revision)
    return experiment(identifier)


def native(operation, identifier, *args):
    path = invoke(jobs.job_path, identifier)
    return invoke(jobs.run_worker, path, operation, *args)


@router.get("/experiments/{identifier}/inspection")
def inspect_experiment(identifier: str):
    return native("inspect", identifier)


@router.get("/experiments/{identifier}/attempts/{session}")
def attempt(identifier: str, session: str):
    data = inspect_experiment(identifier)
    for condition, child in data["children"].items():
        for row in child["attempts"]:
            if row["session"] == session:
                return dict(row, metrics=service.summaries(row), condition=condition,
                            experiment_dimensions=child["dimensions"], charts=service.aggregates(row),
                            task_labels=environment.TASK_NAMES if data["design"]["name"] == "environment" else {},
                            functional_outputs=data["design"]["conditions"][condition]["expected"]
                            if row["dimensions"].get("functional") == "valid" else None)
    raise HTTPException(404, "Attempt not found")


@router.get("/experiments/{identifier}/results")
def results(identifier: str):
    return dict(native("results", identifier), actions=gate.ACTIONS)


@router.get("/experiments/{identifier}/review")
def review(identifier: str):
    return native("review", identifier)


@router.get("/experiments/{identifier}/eligibility")
def eligibility(identifier: str, condition: str):
    return native("eligibility", identifier, condition, "", "", "")


@router.get("/experiments/{identifier}/statistics")
def statistics(identifier: str, condition: str, metric: str, task: str = "", point: str = ""):
    if metric not in service.MVP or point not in {"", "open", "close", "run", "post"} or len(task) > 64:
        raise HTTPException(422, "Unsupported metric, subject or point")
    return native("statistics", identifier, condition, metric, task, point)


@router.get("/resources")
def resource_report():
    configured = os.environ.get("MRUBYC_TARGET_BUNDLES")
    if not configured:
        return dict(status="unavailable", reason="No matched static bundle configured",
                    physical_qualification="deferred",
                    overhead={key: dict(unit=unit, unavailable=code, required=technique)
                              for key, (unit, code, technique) in resources.COSTS.items()})
    return invoke(resources.resources, Path(configured).resolve())


def resource_package(operation):
    configured = os.environ.get("MRUBYC_TARGET_BUNDLES")
    if not configured:
        raise ValueError("No matched static bundle configured")
    data = reporting.model(Path(configured).resolve(), "plain")
    identifier = reporting.fp.identity(data["manifest"])
    output = service.directory("reports", identifier)
    files = reporting.package(data)
    if operation == "generate":
        service.publish(output.parent, identifier, {name: value.encode() for name, value in files.items()})
    reporting.publish(output, files, verify=True)
    return dict(id=identifier, report=data)


@router.post("/resources/report/{operation}")
def resources_export(operation: str):
    if operation not in {"generate", "verify"}:
        raise HTTPException(404, "Unsupported report operation")
    return invoke(resource_package, operation)


def uart_report(identifier, verify):
    item = service.inspection(identifier)
    kind = item["kind"]
    if kind not in {"uart", "m2"}:
        raise ValueError("Select a UART or M2 capture")
    service.checked_raw(item)
    path = service.directory("imports", identifier) / service.KINDS[kind]
    data = reporting.model(path, "uart" if kind == "uart" else "capture-failure")
    report_id = identifier if kind == "uart" else reporting.fp.identity(data["manifest"])
    output = service.directory("reports", report_id)
    files = reporting.package(data)
    if verify:
        reporting.publish(output, files, verify=True)
    else:
        service.publish(output.parent, report_id, {name: value.encode() for name, value in files.items()})
        reporting.publish(output, files, verify=True)
    return dict(data, studio_report_id=report_id)


@router.post("/reports/{identifier}/{operation}")
def report_operation(identifier: str, operation: str):
    if operation not in {"generate", "verify"}:
        raise HTTPException(404, "Unsupported report operation")
    return invoke(uart_report, identifier, operation == "verify")


@router.get("/reports/{identifier}/files/{name}")
def report_download(identifier: str, name: str):
    if not re.fullmatch(r"(?:[A-Za-z0-9_-]+\.(?:html|md|json|csv|txt)|SHA256SUMS)", name):
        raise HTTPException(400, "Unsupported report file")
    path = invoke(service.directory, "reports", identifier) / name
    if path.resolve() != path or not path.is_file():
        raise HTTPException(404, "Report output not found")
    return FileResponse(path, filename=name, media_type="application/octet-stream",
                        headers={"X-Content-Type-Options": "nosniff"})


@router.get("/experiments/{identifier}/log")
def job_log(identifier: str):
    path = invoke(jobs.job_path, identifier)
    info = invoke(jobs.detail, identifier)
    operations = info["operations"]
    if not operations:
        return {"tail": "No operation log"}
    log = path / f"operation-{len(operations)-1:04d}" / "worker.log"
    if not log.is_file() or log.is_symlink():
        return {"tail": "Operation has no log"}
    with log.open("rb") as stream:
        stream.seek(max(0, log.stat().st_size - 16384))
        tail = stream.read().decode(errors="replace")
    return {"tail": tail.replace(str(path), "[experiment]")}


@router.post("/experiments/{identifier}/review")
async def import_review(identifier: str, request: Request):
    from starlette.concurrency import run_in_threadpool

    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Expected application/octet-stream")
    raw = await upload(request, 65536)
    return await run_in_threadpool(invoke, jobs.install_review, identifier, raw)


@router.post("/experiments/{identifier}/report/{operation}")
def native_report(identifier: str, operation: str):
    if operation not in {"generate", "verify"}:
        raise HTTPException(404, "Unsupported report operation")
    return invoke(jobs.make_report, identifier, operation)


@router.get("/experiments/{identifier}/report/files/{name}")
def native_download(identifier: str, name: str):
    if not re.fullmatch(r"(?:[A-Za-z0-9_-]+\.(?:html|md|json|csv|txt)|SHA256SUMS)", name):
        raise HTTPException(400, "Unsupported report file")
    path = invoke(jobs.job_path, identifier) / "engineering-report" / name
    if path.resolve() != path or not path.is_file():
        raise HTTPException(404, "Report output not found")
    return FileResponse(path, filename=name, media_type="application/octet-stream")


@router.get("/experiments/{identifier}/report/packages/{package_id}/files/{name}")
def native_package_download(identifier: str, package_id: str, name: str):
    if not re.fullmatch(r"[0-9a-f]{64}", package_id) or not re.fullmatch(
        r"(?:[A-Za-z0-9_-]+\.(?:html|md|json|csv|txt)|SHA256SUMS)", name
    ):
        raise HTTPException(400, "Unsupported report member")
    path = invoke(jobs.job_path, identifier) / "engineering-reports" / package_id / name
    if path.resolve() != path or not path.is_file():
        raise HTTPException(404, "Report output not found")
    return FileResponse(path, filename=name, media_type="application/octet-stream")


@router.get("/historical")
def historical():
    """Operator-configured, read-only replay of exact reviewed campaign evidence."""
    location = os.environ.get("MRUBYC_STUDIO_HISTORICAL")
    review_file = os.environ.get("MRUBYC_STUDIO_HISTORICAL_REVIEW")
    compiler = os.environ.get("MRUBYC_STUDIO_HISTORICAL_MRBC")
    if not all((location, review_file, compiler)):
        return {"status": "unavailable", "reason": "No reviewed historical campaign configured"}
    import subprocess
    import sys

    path = Path(location).resolve()
    if not path.is_relative_to(service.ROOT):
        raise HTTPException(422, "Historical campaign must retain its original repository location")
    env = jobs.environment(service.ROOT)
    env.pop("MRUBYC_BYTECODE", None)
    env["MRUBYC_PROFILER_MRBC"] = compiler
    command = [sys.executable, "-B", str(jobs.WORKER), "historical", "suite",
               str(path), str(Path(review_file).resolve())]
    try:
        result = subprocess.run(command, env=env, cwd=service.ROOT, stdin=subprocess.DEVNULL,
                                capture_output=True, check=True, timeout=60)
        import json
        return dict(service.wire(json.loads(result.stdout)), actions=gate.ACTIONS)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise HTTPException(422, "Historical evidence or exact review binding could not be verified") from exc


class ArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    archived: bool


@router.post("/imports/{identifier}/archive")
def archive(identifier: str, request: ArchiveRequest):
    return invoke(service.set_archived, identifier, request.archived)


@router.get("/evidence")
def registered_evidence():
    return {"labels": sorted(service.registered_evidence())}


@router.get("/evidence/{label}")
def registered_inspection(label: str):
    return invoke(service.registered_inspection, label)

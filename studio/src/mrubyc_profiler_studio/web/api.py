import re

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from profiler_core import reporting
from . import service

router = APIRouter(prefix="/api/v1")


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
    return dict(status="ok", version=1, physical="deferred",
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
    # A v1 UART package may already occupy the capture ID. Preserve its bytes.
    if kind == "uart" and (output / "manifest.json").is_file():
        import json
        previous = json.loads((output / "manifest.json").read_bytes())
        if not isinstance(previous, dict):
            raise ValueError("Invalid stored manifest")
        if previous.get("schema") == "mrubyc-profiler/report-input/1":
            report_id = reporting.fp.identity(data["manifest"])
            output = service.directory("reports", report_id)
            if verify and not output.exists():
                raise ValueError("Historical report uses input schema 1. Generate a new report before verifying.")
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

class ArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    archived: bool


@router.post("/imports/{identifier}/archive")
def archive(identifier: str, request: ArchiveRequest):
    return invoke(service.set_archived, identifier, request.archived)

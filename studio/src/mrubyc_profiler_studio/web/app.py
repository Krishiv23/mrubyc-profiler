from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from mrubyc_profiler_studio.comparison import compare_sessions


PROJECT_ROOT = Path(__file__).resolve().parents[4]
WEB_DIR = Path(__file__).resolve().parent
SESSION_DIR = PROJECT_ROOT / "studio" / "data" / "sessions"

app = FastAPI(
    title="mruby/c Profiler Studio",
    docs_url="/api/docs",
    redoc_url=None,
)

app.mount(
    "/static",
    StaticFiles(directory=WEB_DIR / "static"),
    name="static",
)


class CompareRequest(BaseModel):
    baseline_session_id: str
    candidate_session_id: str


def load_session(session_id: str) -> dict:
    if (
        not session_id
        or Path(session_id).name != session_id
        or session_id in (".", "..")
    ):
        raise HTTPException(400, "Invalid session ID")

    session_file = SESSION_DIR / session_id / "session.json"

    if not session_file.is_file():
        raise HTTPException(404, f"Session not found: {session_id}")

    try:
        return json.loads(session_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(500, "Could not read profiling session") from exc


@app.get("/", include_in_schema=False)
def index():
    from fastapi.responses import FileResponse
    return FileResponse(WEB_DIR / "templates" / "index.html")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "application": "mruby/c Profiler Studio",
    }


@app.get("/api/sessions")
def list_sessions():
    groups = {}

    if not SESSION_DIR.exists():
        return {"sessions": []}

    for directory in SESSION_DIR.iterdir():
        session_file = directory / "session.json"

        if not directory.is_dir() or not session_file.is_file():
            continue

        try:
            data = json.loads(session_file.read_text(encoding="utf-8"))

            metadata = data.get("metadata") or {}
            source = data.get("source") or {}
            execution = data.get("execution") or {}
            system = data.get("system") or {}
            diagnostics = data.get("diagnostics") or {}

            session_id = metadata.get("session_id", directory.name)

            capture_hash = source.get("capture_sha256")
            report_hash = source.get("report_sha256")

            key = (
                (capture_hash, report_hash)
                if capture_hash and report_hash
                else ("unique", session_id)
            )

            item = {
                "session_id": session_id,
                "imported_at_utc": metadata.get("imported_at_utc"),
                "workload_name": metadata.get("workload_name"),
                "firmware_revision": metadata.get("firmware_revision"),
                "target": metadata.get("target"),
                "capture_filename": source.get("capture_filename"),
                "report_index": source.get("report_index"),
                "capture_sha256": capture_hash,
                "report_sha256": report_hash,
                "task_count": len(data.get("tasks") or []),
                "opcode_count": len(data.get("opcode_cycle_cost") or []),
                "total_cycles": execution.get("total_cycles"),
                "execution_time_us": execution.get("execution_time_us"),
                "opcode_fetches": execution.get("total_opcode_fetches"),
                "system_clock_hz": execution.get("system_clock_hz"),
                "registered_tasks": system.get("registered_tasks"),
                "validation_errors": len(diagnostics.get("errors") or []),
                "validation_warnings": len(diagnostics.get("warnings") or []),
                "duplicate_import_count": 1,
            }

            if key not in groups:
                groups[key] = item
            else:
                existing = groups[key]
                count = existing["duplicate_import_count"] + 1

                if (item["imported_at_utc"] or "") > (
                    existing["imported_at_utc"] or ""
                ):
                    item["duplicate_import_count"] = count
                    groups[key] = item
                else:
                    existing["duplicate_import_count"] = count

        except (OSError, json.JSONDecodeError, TypeError):
            continue

    sessions = list(groups.values())
    sessions.sort(
        key=lambda item: item.get("imported_at_utc") or "",
        reverse=True,
    )

    return {"sessions": sessions}


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    return load_session(session_id)


@app.post("/api/compare")
def compare(request: CompareRequest):
    baseline = load_session(request.baseline_session_id)
    candidate = load_session(request.candidate_session_id)

    return compare_sessions(baseline, candidate)
from uuid import UUID
from fastapi.responses import Response
from pydantic import Field

from mrubyc_profiler_studio.comparison_export import (
    create_comparison_document,
    save_comparison,
    comparison_to_csv,
)

COMPARISON_DIR = PROJECT_ROOT / "studio" / "data" / "comparisons"


class SaveComparisonRequest(BaseModel):
    baseline_session_id: str
    candidate_session_id: str
    title: str | None = None
    notes: str | None = None
    changed_variables: list[str] = Field(default_factory=list)
    controlled_variables: list[str] = Field(default_factory=list)


def load_comparison(comparison_id: str) -> dict:
    try:
        comparison_id = str(UUID(comparison_id))
    except ValueError as exc:
        raise HTTPException(400, "Invalid comparison ID") from exc

    path = COMPARISON_DIR / f"{comparison_id}.json"

    if not path.is_file():
        raise HTTPException(404, "Comparison not found")

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(500, "Could not read comparison") from exc


@app.post("/api/comparisons")
def create_saved_comparison(request: SaveComparisonRequest):
    if request.baseline_session_id == request.candidate_session_id:
        raise HTTPException(
            400,
            "Baseline and candidate must be different session records.",
        )

    baseline = load_session(request.baseline_session_id)
    candidate = load_session(request.candidate_session_id)

    analysis = compare_sessions(baseline, candidate)

    document = create_comparison_document(
        analysis,
        baseline,
        candidate,
        title=request.title,
        notes=request.notes,
        changed_variables=request.changed_variables,
        controlled_variables=request.controlled_variables,
    )

    path = save_comparison(document, COMPARISON_DIR)

    return {
        "comparison_id": document["comparison_id"],
        "title": document["title"],
        "created_at_utc": document["created_at_utc"],
        "compatibility": analysis["compatibility"],
        "filename": path.name,
    }


@app.get("/api/comparisons/{comparison_id}")
def get_saved_comparison(comparison_id: str):
    return load_comparison(comparison_id)


@app.get("/api/comparisons/{comparison_id}/export.json")
def export_comparison_json(comparison_id: str):
    document = load_comparison(comparison_id)

    return Response(
        content=json.dumps(
            document,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ),
        media_type="application/json",
        headers={
            "Content-Disposition":
                f'attachment; filename="comparison_{comparison_id}.json"'
        },
    )


@app.get("/api/comparisons/{comparison_id}/export.csv")
def export_comparison_csv(comparison_id: str):
    document = load_comparison(comparison_id)

    return Response(
        content=comparison_to_csv(document),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition":
                f'attachment; filename="comparison_{comparison_id}.csv"'
        },
    )

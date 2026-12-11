"""Save and export reproducible mruby/c benchmark comparisons."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from typing import Any


def _session_reference(session: dict[str, Any]) -> dict[str, Any]:
    metadata = session.get("metadata") or {}
    source = session.get("source") or {}
    execution = session.get("execution") or {}

    return {
        "session_id": metadata.get("session_id"),
        "workload_name": metadata.get("workload_name"),
        "firmware_revision": metadata.get("firmware_revision"),
        "target": metadata.get("target"),
        "imported_at_utc": metadata.get("imported_at_utc"),
        "capture_filename": source.get("capture_filename"),
        "capture_sha256": source.get("capture_sha256"),
        "report_sha256": source.get("report_sha256"),
        "report_index": source.get("report_index"),
        "system_clock_hz": execution.get("system_clock_hz"),
    }


def create_comparison_document(
    analysis: dict[str, Any],
    baseline_session: dict[str, Any],
    candidate_session: dict[str, Any],
    *,
    title: str | None = None,
    notes: str | None = None,
    changed_variables: list[str] | None = None,
    controlled_variables: list[str] | None = None,
) -> dict[str, Any]:
    """Build a persistent comparison record with provenance."""

    comparison_id = str(uuid4())

    baseline_name = (
        (baseline_session.get("metadata") or {}).get("workload_name")
        or (baseline_session.get("source") or {}).get("capture_filename")
        or "baseline"
    )
    candidate_name = (
        (candidate_session.get("metadata") or {}).get("workload_name")
        or (candidate_session.get("source") or {}).get("capture_filename")
        or "candidate"
    )

    return {
        "comparison_schema_version": 1,
        "comparison_id": comparison_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "title": title or f"{baseline_name} vs {candidate_name}",
        "experiment": {
            "notes": notes or "",
            "changed_variables": changed_variables or [],
            "controlled_variables": controlled_variables or [],
        },
        "session_references": {
            "baseline": _session_reference(baseline_session),
            "candidate": _session_reference(candidate_session),
        },
        "analysis": analysis,
    }


def save_comparison(
    document: dict[str, Any],
    directory: str | Path,
) -> Path:
    """Save a comparison JSON document without overwriting an existing one."""

    comparison_id = document.get("comparison_id")

    if not comparison_id:
        raise ValueError("Comparison document has no comparison ID.")

    destination_dir = Path(directory)
    destination_dir.mkdir(parents=True, exist_ok=True)

    destination = destination_dir / f"{comparison_id}.json"

    if destination.exists():
        raise FileExistsError(
            f"Comparison already exists: {comparison_id}"
        )

    destination.write_text(
        json.dumps(
            document,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )

    return destination


def comparison_to_csv(document: dict[str, Any]) -> str:
    """Flatten a saved comparison into a long-format CSV."""

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)

    writer.writerow([
        "category",
        "entity",
        "metric",
        "presence",
        "baseline",
        "candidate",
        "delta",
        "delta_percent",
        "unit",
    ])

    analysis = document.get("analysis") or {}

    def write_metric(
        category: str,
        entity: str,
        metric: dict[str, Any],
        presence: str = "common",
    ) -> None:
        writer.writerow([
            category,
            entity,
            metric.get("label", ""),
            presence,
            metric.get("baseline"),
            metric.get("candidate"),
            metric.get("delta"),
            metric.get("delta_percent"),
            metric.get("unit", ""),
        ])

    for metric in analysis.get("execution") or []:
        write_metric(
            "execution",
            "",
            metric,
        )

    for opcode in analysis.get("opcodes") or []:
        name = opcode.get("name", "")

        for field in (
            "executions",
            "total_cycles",
            "average_cycles",
            "cycle_share",
            "fetch_share",
        ):
            metric = opcode.get(field)

            if metric:
                write_metric(
                    "opcode",
                    name,
                    metric,
                    opcode.get("presence", "common"),
                )

    for task in analysis.get("tasks") or []:
        name = task.get("name", "")

        for field in (
            "dispatches",
            "total_vm_cycles",
            "average_cycles",
            "execution_share",
            "voluntary_yields",
            "timeslice_expirations",
            "preemption_requests",
            "sleep_waits",
            "mutex_waits",
            "join_waits",
        ):
            metric = task.get(field)

            if metric:
                write_metric(
                    "task",
                    name,
                    metric,
                    task.get("presence", "common"),
                )

    for category in ("memory", "scheduler"):
        for metric in analysis.get(category) or []:
            write_metric(
                category,
                "",
                metric,
            )

    return buffer.getvalue()

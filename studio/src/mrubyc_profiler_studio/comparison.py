"""Compare two normalized mruby/c profiling sessions."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def _metric(
    label: str,
    baseline: int | float | None,
    candidate: int | float | None,
    unit: str = "",
) -> dict[str, Any]:
    if baseline is None or candidate is None:
        return {
            "label": label,
            "unit": unit,
            "baseline": baseline,
            "candidate": candidate,
            "delta": None,
            "delta_percent": None,
            "available": False,
        }

    delta = candidate - baseline

    percentage = (
        delta / baseline * 100
        if baseline != 0
        else None
    )

    return {
        "label": label,
        "unit": unit,
        "baseline": baseline,
        "candidate": candidate,
        "delta": delta,
        "delta_percent": percentage,
        "available": True,
    }


def _check(
    warnings: list[dict[str, str]],
    code: str,
    message: str,
) -> None:
    warnings.append({
        "code": code,
        "message": message,
    })


def _check_compatibility(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []

    baseline_meta = baseline.get("metadata") or {}
    candidate_meta = candidate.get("metadata") or {}

    baseline_execution = baseline.get("execution") or {}
    candidate_execution = candidate.get("execution") or {}

    checks = [
        (
            "system_clock",
            baseline_execution.get("system_clock_hz"),
            candidate_execution.get("system_clock_hz"),
            "System clock differs between sessions.",
        ),
        (
            "target",
            baseline_meta.get("target"),
            candidate_meta.get("target"),
            "Target hardware differs between sessions.",
        ),
        (
            "firmware_revision",
            baseline_meta.get("firmware_revision"),
            candidate_meta.get("firmware_revision"),
            "Firmware revisions differ between sessions.",
        ),
    ]

    for code, left, right, message in checks:
        if left is None or right is None:
            _check(
                warnings,
                f"{code}_unknown",
                f"{code.replace('_', ' ').title()} compatibility "
                "cannot be confirmed because metadata is missing.",
            )
        elif left != right:
            _check(warnings, code, message)

    baseline_scope = baseline.get("opcode_cycle_measurement_scope")
    candidate_scope = candidate.get("opcode_cycle_measurement_scope")

    if baseline_scope is None or candidate_scope is None:
        _check(
            warnings,
            "measurement_scope_unknown",
            "Opcode cycle measurement scope cannot be fully confirmed.",
        )
    elif baseline_scope != candidate_scope:
        _check(
            warnings,
            "measurement_scope",
            "Opcode cycle measurement scopes differ.",
        )

    if baseline.get("schema_version") != candidate.get("schema_version"):
        _check(
            warnings,
            "schema_version",
            "Session schema versions differ.",
        )

    baseline_source = baseline.get("source") or {}
    candidate_source = candidate.get("source") or {}

    same_capture = (
        baseline_source.get("capture_sha256") is not None
        and baseline_source.get("capture_sha256")
        == candidate_source.get("capture_sha256")
        and baseline_source.get("report_sha256") is not None
        and baseline_source.get("report_sha256")
        == candidate_source.get("report_sha256")
    )

    if same_capture:
        _check(
            warnings,
            "identical_capture",
            "Both sessions refer to the same captured profiling report.",
        )

    return warnings


def _indexed(
    records: list[dict[str, Any]],
    key: str,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    result = {}
    duplicates = []

    for record in records:
        value = record.get(key)

        if value is None:
            continue

        if value in result:
            duplicates.append(str(value))

        result[value] = record

    return result, duplicates


def _opcode_comparison(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    left, left_duplicates = _indexed(
        baseline.get("opcode_cycle_cost") or [],
        "name",
    )
    right, right_duplicates = _indexed(
        candidate.get("opcode_cycle_cost") or [],
        "name",
    )

    warnings = []

    if left_duplicates or right_duplicates:
        warnings.append(
            "Duplicate opcode names were encountered; the last record "
            "for each name was used."
        )

    baseline_distribution, _ = _indexed(
        baseline.get("opcode_distribution") or [],
        "name",
    )
    candidate_distribution, _ = _indexed(
        candidate.get("opcode_distribution") or [],
        "name",
    )

    rows = []

    for name in sorted(set(left) | set(right)):
        a = left.get(name) or {}
        b = right.get(name) or {}

        a_dist = baseline_distribution.get(name) or {}
        b_dist = candidate_distribution.get(name) or {}

        a_id = a_dist.get("opcode")
        b_id = b_dist.get("opcode")

        if a_id is not None and b_id is not None and a_id != b_id:
            warnings.append(
                f"{name}: opcode ID differs between sessions."
            )

        rows.append({
            "name": name,
            "baseline_opcode_id": a_id,
            "candidate_opcode_id": b_id,
            "presence": (
                "common" if name in left and name in right
                else "candidate_only" if name in right
                else "baseline_only"
            ),
            "executions": _metric(
                "Executions",
                a.get("executions"),
                b.get("executions"),
                "count",
            ),
            "total_cycles": _metric(
                "Total measured cycles",
                a.get("total_cycles"),
                b.get("total_cycles"),
                "cycles",
            ),
            "average_cycles": _metric(
                "Average cycles",
                a.get("average_cycles"),
                b.get("average_cycles"),
                "cycles/execution",
            ),
            "cycle_share": _metric(
                "Measured cycle share",
                a.get("cycle_share_percent"),
                b.get("cycle_share_percent"),
                "percentage points",
            ),
            "fetch_share": _metric(
                "Opcode fetch share",
                a_dist.get("execution_share_percent"),
                b_dist.get("execution_share_percent"),
                "percentage points",
            ),
        })

    rows.sort(
        key=lambda row: max(
            row["total_cycles"]["baseline"] or 0,
            row["total_cycles"]["candidate"] or 0,
        ),
        reverse=True,
    )

    return rows, warnings


def _task_comparison(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    left, left_duplicates = _indexed(
        baseline.get("tasks") or [],
        "name",
    )
    right, right_duplicates = _indexed(
        candidate.get("tasks") or [],
        "name",
    )

    warnings = []

    if left_duplicates or right_duplicates:
        warnings.append(
            "Duplicate task names were encountered; task matching "
            "uses the last record for each name."
        )

    rows = []

    for name in sorted(set(left) | set(right)):
        a = left.get(name) or {}
        b = right.get(name) or {}

        ae = a.get("execution") or {}
        be = b.get("execution") or {}

        ao = a.get("outcomes") or {}
        bo = b.get("outcomes") or {}

        al = a.get("lifecycle") or {}
        bl = b.get("lifecycle") or {}

        rows.append({
            "name": name,
            "baseline_index": a.get("index"),
            "candidate_index": b.get("index"),
            "presence": (
                "common" if name in left and name in right
                else "candidate_only" if name in right
                else "baseline_only"
            ),
            "dispatches": _metric(
                "Dispatches",
                ae.get("dispatches"),
                be.get("dispatches"),
                "count",
            ),
            "total_vm_cycles": _metric(
                "Total VM cycles",
                ae.get("total_vm_cycles"),
                be.get("total_vm_cycles"),
                "cycles",
            ),
            "average_cycles": _metric(
                "Average dispatch cycles",
                ae.get("average_cycles"),
                be.get("average_cycles"),
                "cycles/dispatch",
            ),
            "execution_share": _metric(
                "Execution share",
                ae.get("execution_share_percent"),
                be.get("execution_share_percent"),
                "percentage points",
            ),
            "voluntary_yields": _metric(
                "Voluntary yields",
                ao.get("voluntary_yields"),
                bo.get("voluntary_yields"),
                "count",
            ),
            "timeslice_expirations": _metric(
                "Timeslice expirations",
                ao.get("timeslice_expirations"),
                bo.get("timeslice_expirations"),
                "count",
            ),
            "preemption_requests": _metric(
                "Scheduler preemption requests",
                ao.get("scheduler_preemption_requests"),
                bo.get("scheduler_preemption_requests"),
                "count",
            ),
            "sleep_waits": _metric(
                "Sleep waits",
                al.get("sleep_waits"),
                bl.get("sleep_waits"),
                "count",
            ),
            "mutex_waits": _metric(
                "Mutex waits",
                al.get("mutex_waits"),
                bl.get("mutex_waits"),
                "count",
            ),
            "join_waits": _metric(
                "Join waits",
                al.get("join_waits"),
                bl.get("join_waits"),
                "count",
            ),
        })

    return rows, warnings


def _sum_task_field(
    session: dict[str, Any],
    section: str,
    field: str,
) -> int | None:
    tasks = session.get("tasks") or []
    values = [
        (task.get(section) or {}).get(field)
        for task in tasks
    ]

    if not values or any(value is None for value in values):
        return None

    return sum(values)


def compare_sessions(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
) -> dict[str, Any]:
    """Create a comparison between two independent profiling sessions."""

    compatibility_warnings = _check_compatibility(
        baseline,
        candidate,
    )

    baseline_execution = baseline.get("execution") or {}
    candidate_execution = candidate.get("execution") or {}

    baseline_system = baseline.get("system") or {}
    candidate_system = candidate.get("system") or {}

    execution_fields = [
        (
            "Whole benchmark cycles",
            baseline_execution.get("total_cycles"),
            candidate_execution.get("total_cycles"),
            "cycles",
        ),
        (
            "Execution time",
            baseline_execution.get("execution_time_us"),
            candidate_execution.get("execution_time_us"),
            "µs",
        ),
        (
            "Opcode fetches",
            baseline_execution.get("total_opcode_fetches"),
            candidate_execution.get("total_opcode_fetches"),
            "count",
        ),
        (
            "Average cycles per fetch",
            baseline_execution.get("average_cycles_per_fetch"),
            candidate_execution.get("average_cycles_per_fetch"),
            "cycles/fetch",
        ),
        (
            "Task VM cycles",
            baseline_system.get("total_task_vm_cycles"),
            candidate_system.get("total_task_vm_cycles"),
            "cycles",
        ),
        (
            "Non-task residual cycles",
            baseline_system.get("non_task_residual_cycles"),
            candidate_system.get("non_task_residual_cycles"),
            "cycles",
        ),
        (
            "Measured opcode cycles",
            baseline.get("total_measured_opcode_cycles"),
            candidate.get("total_measured_opcode_cycles"),
            "cycles",
        ),
    ]

    execution_rows = [
        _metric(label, left, right, unit)
        for label, left, right, unit in execution_fields
    ]

    opcode_rows, opcode_warnings = _opcode_comparison(
        baseline,
        candidate,
    )

    task_rows, task_warnings = _task_comparison(
        baseline,
        candidate,
    )

    baseline_memory = baseline.get("memory") or {}
    candidate_memory = candidate.get("memory") or {}

    baseline_allocation = baseline.get("allocation") or {}
    candidate_allocation = candidate.get("allocation") or {}

    memory_fields = [
        (
            "Used heap after run",
            baseline_memory.get("used_bytes_after"),
            candidate_memory.get("used_bytes_after"),
            "bytes",
        ),
        (
            "Free heap after run",
            baseline_memory.get("free_bytes_after"),
            candidate_memory.get("free_bytes_after"),
            "bytes",
        ),
        (
            "Peak live usable bytes",
            baseline_allocation.get("peak_live_usable_bytes"),
            candidate_allocation.get("peak_live_usable_bytes"),
            "bytes",
        ),
        (
            "Live usable bytes after run",
            baseline_allocation.get("live_usable_bytes_after"),
            candidate_allocation.get("live_usable_bytes_after"),
            "bytes",
        ),
        (
            "Successful allocations",
            baseline_allocation.get("successful_allocations"),
            candidate_allocation.get("successful_allocations"),
            "count",
        ),
        (
            "Free operations",
            baseline_allocation.get("free_operations"),
            candidate_allocation.get("free_operations"),
            "count",
        ),
        (
            "Reallocation calls",
            baseline_allocation.get("reallocation_calls"),
            candidate_allocation.get("reallocation_calls"),
            "count",
        ),
        (
            "Allocation failures",
            baseline_allocation.get("allocation_failures"),
            candidate_allocation.get("allocation_failures"),
            "count",
        ),
        (
            "Successful request bytes",
            baseline_allocation.get("successful_request_bytes"),
            candidate_allocation.get("successful_request_bytes"),
            "bytes",
        ),
    ]

    memory_rows = [
        _metric(label, left, right, unit)
        for label, left, right, unit in memory_fields
    ]

    baseline_fragmentation = baseline_memory.get("fragmentation_after")
    candidate_fragmentation = candidate_memory.get("fragmentation_after")

    memory_rows.append(
        _metric(
            "Reported fragmentation after run",
            baseline_fragmentation,
            candidate_fragmentation,
            "reported units",
        )
    )

    scheduler_fields = [
        (
            "Dispatches",
            baseline_system.get("total_dispatches"),
            candidate_system.get("total_dispatches"),
            "count",
        ),
        (
            "Task owner changes",
            baseline_system.get("task_owner_changes"),
            candidate_system.get("task_owner_changes"),
            "count",
        ),
        (
            "Voluntary yields",
            _sum_task_field(baseline, "outcomes", "voluntary_yields"),
            _sum_task_field(candidate, "outcomes", "voluntary_yields"),
            "count",
        ),
        (
            "Timeslice expirations",
            _sum_task_field(baseline, "outcomes", "timeslice_expirations"),
            _sum_task_field(candidate, "outcomes", "timeslice_expirations"),
            "count",
        ),
        (
            "Scheduler preemption requests",
            _sum_task_field(
                baseline, "outcomes", "scheduler_preemption_requests"
            ),
            _sum_task_field(
                candidate, "outcomes", "scheduler_preemption_requests"
            ),
            "count",
        ),
    ]

    scheduler_rows = [
        _metric(label, left, right, unit)
        for label, left, right, unit in scheduler_fields
    ]

    metadata_a = baseline.get("metadata") or {}
    metadata_b = candidate.get("metadata") or {}

    warnings = (
        compatibility_warnings
        + [
            {"code": "opcode_data", "message": message}
            for message in opcode_warnings
        ]
        + [
            {"code": "task_data", "message": message}
            for message in task_warnings
        ]
    )

    return {
        "comparison_schema_version": 1,
        "comparison_type": "different_workload_configurations",
        "baseline": {
            "session_id": metadata_a.get("session_id"),
            "workload_name": metadata_a.get("workload_name"),
            "target": metadata_a.get("target"),
            "firmware_revision": metadata_a.get("firmware_revision"),
            "system_clock_hz": baseline_execution.get("system_clock_hz"),
        },
        "candidate": {
            "session_id": metadata_b.get("session_id"),
            "workload_name": metadata_b.get("workload_name"),
            "target": metadata_b.get("target"),
            "firmware_revision": metadata_b.get("firmware_revision"),
            "system_clock_hz": candidate_execution.get("system_clock_hz"),
        },
        "compatibility": {
            "status": "warnings" if warnings else "compatible",
            "warnings": warnings,
        },
        "execution": execution_rows,
        "opcodes": opcode_rows,
        "tasks": task_rows,
        "memory": memory_rows,
        "scheduler": scheduler_rows,
    }

"""Versioned data model for mruby/c profiling sessions."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


SCHEMA_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SessionMetadata:
    session_id: str = field(default_factory=lambda: str(uuid4()))
    imported_at_utc: str = field(default_factory=utc_now)
    workload_name: str | None = None
    firmware_revision: str | None = None
    target: str | None = None
    notes: str | None = None


@dataclass
class SourceInfo:
    capture_filename: str
    capture_sha256: str
    report_sha256: str
    report_index: int
    start_line: int
    end_line: int
    duplicate_of: int | None = None
    capture_format: str = "uart_text"


@dataclass
class WrapperDiagnostics:
    wrapper_entries: int | None = None
    successful_matches: int | None = None
    unmatched_calls: int | None = None
    last_vm_argument: str | None = None
    registered_tcb: str | None = None
    registered_vm: str | None = None


@dataclass
class TaskExecution:
    dispatches: int | None = None
    total_vm_cycles: int | None = None
    average_cycles: int | None = None
    minimum_cycles: int | None = None
    maximum_cycles: int | None = None
    execution_share_percent: float | None = None
    benchmark_share_percent: float | None = None


@dataclass
class TaskOutcomes:
    normal_vm_stops: int | None = None
    unhandled_exceptions: int | None = None
    ready_preemption_returns: int | None = None
    voluntary_yields: int | None = None
    timeslice_expirations: int | None = None
    scheduler_preemption_requests: int | None = None
    external_terminations: int | None = None


@dataclass
class TaskLifecycle:
    sleep_waits: int | None = None
    mutex_waits: int | None = None
    join_waits: int | None = None
    unknown_waits: int | None = None
    suspensions: int | None = None
    other_state_returns: int | None = None


@dataclass
class TaskProfile:
    index: int
    name: str
    execution: TaskExecution = field(default_factory=TaskExecution)
    outcomes: TaskOutcomes = field(default_factory=TaskOutcomes)
    lifecycle: TaskLifecycle = field(default_factory=TaskLifecycle)


@dataclass
class SystemSummary:
    registered_tasks: int | None = None
    total_dispatches: int | None = None
    task_owner_changes: int | None = None
    total_task_vm_cycles: int | None = None
    whole_benchmark_cycles: int | None = None
    non_task_residual_cycles: int | None = None


@dataclass
class MemoryProfile:
    total_bytes_before: int | None = None
    total_bytes_after: int | None = None
    used_bytes_before: int | None = None
    used_bytes_after: int | None = None
    free_bytes_before: int | None = None
    free_bytes_after: int | None = None
    used_delta_bytes: int | None = None
    free_delta_bytes: int | None = None
    fragmentation_before: int | None = None
    fragmentation_after: int | None = None


@dataclass
class AllocationProfile:
    accounting_errors: int | None = None
    successful_allocations: int | None = None
    free_operations: int | None = None
    reallocation_calls: int | None = None
    allocation_failures: int | None = None
    successful_request_bytes: int | None = None
    live_usable_bytes_before: int | None = None
    live_usable_bytes_after: int | None = None
    peak_live_usable_bytes: int | None = None
    block_walk_usable_bytes_before: int | None = None
    block_walk_usable_bytes_after: int | None = None


@dataclass
class ExecutionProfile:
    system_clock_hz: int | None = None
    total_cycles: int | None = None
    execution_time_us: int | None = None
    total_opcode_fetches: int | None = None
    average_cycles_per_fetch: float | None = None
    opcode_samples: int | None = None
    average_measured_cycles: float | None = None


@dataclass
class OpcodeDistribution:
    name: str
    opcode: int
    executions: int
    execution_share_percent: float


@dataclass
class OpcodeCycleCost:
    name: str
    executions: int
    total_cycles: int
    average_cycles: float
    cycle_share_percent: float


@dataclass
class ValidationCheck:
    code: str
    status: str
    message: str


@dataclass
class SessionDiagnostics:
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    checks: list[ValidationCheck] = field(default_factory=list)


@dataclass
class ProfilingSession:
    schema_version: int = SCHEMA_VERSION
    metadata: SessionMetadata = field(default_factory=SessionMetadata)
    source: SourceInfo | None = None
    wrapper_diagnostics: WrapperDiagnostics = field(
        default_factory=WrapperDiagnostics
    )
    system: SystemSummary = field(default_factory=SystemSummary)
    tasks: list[TaskProfile] = field(default_factory=list)
    memory: MemoryProfile = field(default_factory=MemoryProfile)
    allocation: AllocationProfile = field(default_factory=AllocationProfile)
    execution: ExecutionProfile = field(default_factory=ExecutionProfile)
    opcode_distribution: list[OpcodeDistribution] = field(
        default_factory=list
    )
    opcode_cycle_cost: list[OpcodeCycleCost] = field(
        default_factory=list
    )
    total_measured_opcode_cycles: int | None = None
    opcode_cycle_measurement_scope: str | None = None
    diagnostics: SessionDiagnostics = field(
        default_factory=SessionDiagnostics
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(
            self.to_dict(),
            indent=indent,
            ensure_ascii=False,
            allow_nan=False,
        )

    def save(self, path: str | Path) -> None:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            self.to_json() + "\n",
            encoding="utf-8",
        )


"""Parse one mruby/c profiler report into a normalized session."""

from __future__ import annotations

import hashlib
import re

from mrubyc_profiler_studio.importer.report_splitter import (
    ReportOccurrence,
)
from mrubyc_profiler_studio.models.session import (
    AllocationProfile,
    ExecutionProfile,
    MemoryProfile,
    OpcodeCycleCost,
    OpcodeDistribution,
    ProfilingSession,
    SessionDiagnostics,
    SourceInfo,
    SystemSummary,
    TaskExecution,
    TaskLifecycle,
    TaskOutcomes,
    TaskProfile,
    WrapperDiagnostics,
)


TASK_RE = re.compile(r"(?m)^TASK\s+(\d+):\s*(.*?)\s*$")

DISTRIBUTION_RE = re.compile(
    r"^\s*(OP_[A-Z0-9_]+)\s*\|\s*"
    r"(0x[0-9A-Fa-f]+)\s*\|\s*"
    r"(\d+)\s*\|\s*([\d.]+)%\s*$"
)

CYCLE_COST_RE = re.compile(
    r"^\s*(OP_[A-Z0-9_]+)\s*\|\s*"
    r"(\d+)\s*\|\s*(\d+)\s*\|\s*"
    r"([\d.]+)\s*\|\s*([\d.]+)%\s*$"
)


def _field(text: str, label: str) -> str | None:
    pattern = (
        r"(?m)^\s*"
        + re.escape(label)
        + r"\s*:\s*(.*?)\s*$"
    )
    match = re.search(pattern, text)
    return match.group(1).strip() if match else None


def _number(
    text: str,
    label: str,
    warnings: list[str],
    scope: str,
    *,
    floating: bool = False,
    optional: bool = False,
) -> int | float | None:
    raw = _field(text, label)

    if raw is None:
        if not optional:
            warnings.append(f"{scope}: missing field '{label}'.")
        return None

    if raw == "N/A":
        warnings.append(f"{scope}: unavailable field '{label}'.")
        return None
    raw = raw.replace(",", "").strip()

    match = re.fullmatch(
        r"([+-]?\d+(?:\.\d+)?)\s*[A-Za-zµ/%]*",
        raw,
    )

    if not match:
        warnings.append(
            f"{scope}: invalid numeric value for '{label}': {raw!r}."
        )
        return None

    try:
        if not floating and "." not in match[1]:
            return int(match[1])
        value = float(match.group(1))

        if floating:
            return value

        if not value.is_integer():
            raise ValueError("Expected an integer")

        return int(value)

    except ValueError:
        warnings.append(
            f"{scope}: invalid numeric value for '{label}': {raw!r}."
        )
        return None


def _pair(
    text: str,
    label: str,
    warnings: list[str],
    scope: str,
) -> tuple[int | None, int | None]:
    raw = _field(text, label)

    if raw is None:
        warnings.append(f"{scope}: missing field '{label}'.")
        return None, None

    match = re.match(r"^\s*(-?\d+)\s*->\s*(-?\d+)", raw)

    if not match:
        warnings.append(
            f"{scope}: invalid before/after values for '{label}': {raw!r}."
        )
        return None, None

    return int(match.group(1)), int(match.group(2))


def _between(
    text: str,
    start_marker: str,
    end_marker: str,
) -> str | None:
    start = text.find(start_marker)

    if start < 0:
        return None

    start += len(start_marker)
    end = text.find(end_marker, start)

    return text[start:] if end < 0 else text[start:end]


def _integer(
    text: str,
    label: str,
    warnings: list[str],
    scope: str,
    optional: bool = False,
) -> int | None:
    return _number(
        text, label, warnings, scope, optional=optional
    )


def _floating(
    text: str,
    label: str,
    warnings: list[str],
    scope: str,
    optional: bool = False,
) -> float | None:
    value = _number(
        text,
        label,
        warnings,
        scope,
        floating=True,
        optional=optional,
    )
    return float(value) if value is not None else None


def _parse_task(
    index: int,
    name: str,
    text: str,
    warnings: list[str],
) -> TaskProfile:
    scope = f"Task {index} ({name})"

    execution = TaskExecution(
        dispatches=_integer(text, "Dispatches", warnings, scope),
        total_vm_cycles=_integer(
            text, "Total VM cycles", warnings, scope
        ),
        average_cycles=_integer(
            text, "Average cycles", warnings, scope
        ),
        minimum_cycles=_integer(
            text, "Minimum cycles", warnings, scope
        ),
        maximum_cycles=_integer(
            text, "Maximum cycles", warnings, scope
        ),
        benchmark_share_percent=_floating(text, "Benchmark share", warnings, scope, optional=True),
        execution_share_percent=_floating(
            text, "Execution share", warnings, scope
        ),
    )

    outcomes = TaskOutcomes(
        normal_vm_stops=_integer(
            text, "Normal VM stops", warnings, scope
        ),
        unhandled_exceptions=_integer(
            text, "Unhandled exceptions", warnings, scope
        ),
        ready_preemption_returns=_integer(
            text, "Ready/preemption returns", warnings, scope
        ),
        voluntary_yields=_integer(
            text, "Voluntary yields", warnings, scope
        ),
        timeslice_expirations=_integer(
            text, "Time-slice expirations", warnings, scope
        ),
        scheduler_preemption_requests=_integer(
            text, "Scheduler preemptions", warnings, scope
        ),
        external_terminations=_integer(
            text, "External terminations", warnings, scope
        ),
    )

    lifecycle = TaskLifecycle(
        sleep_waits=_integer(text, "Sleep waits", warnings, scope),
        mutex_waits=_integer(text, "Mutex waits", warnings, scope),
        join_waits=_integer(text, "Join waits", warnings, scope),
        unknown_waits=_integer(text, "Unknown waits", warnings, scope),
        suspensions=_integer(text, "Suspensions", warnings, scope),
        other_state_returns=_integer(
            text, "Other state returns", warnings, scope
        ),
    )

    return TaskProfile(
        index=index,
        name=name,
        execution=execution,
        outcomes=outcomes,
        lifecycle=lifecycle,
    )


def parse_report(
    report: ReportOccurrence,
    capture_text: str,
    capture_filename: str,
) -> ProfilingSession:
    """Parse one report occurrence from a complete UART capture."""

    warnings: list[str] = []
    text = report.raw_text
    # Only the sampled legacy format defines this set of labels. An isolated
    # label change in an old capture must stay unrecognized in the bridge.
    if _field(text, "Total opcode cycle samples") is not None:
        for current, historical in (
            ("Tracked VM share", "Execution share"),
            ("Voluntary yield calls", "Voluntary yields"),
            ("Scheduler preemption requests", "Scheduler preemptions"),
            ("Used/Free block transitions", "Fragmentation"),
        ):
            text = re.sub(r"(?m)^" + re.escape(current) + ":", historical + ":", text)

    if not report.complete:
        raise ValueError(
            f"Report {report.index} is incomplete and cannot be imported."
        )

    capture_hash = hashlib.sha256(
        capture_text.encode("utf-8")
    ).hexdigest()

    session = ProfilingSession(
        source=SourceInfo(
            capture_filename=capture_filename,
            capture_sha256=capture_hash,
            report_sha256=report.sha256,
            report_index=report.index,
            start_line=report.start_line,
            end_line=report.end_line,
            duplicate_of=report.duplicate_of,
        )
    )

    # Wrapper diagnostics
    task_matches = list(TASK_RE.finditer(text))
    first_task_position = (
        task_matches[0].start() if task_matches else len(text)
    )
    wrapper_text = text[:first_task_position]

    session.wrapper_diagnostics = WrapperDiagnostics(
        wrapper_entries=_integer(
            wrapper_text, "Wrapper entries", warnings, "Wrapper"
        ),
        successful_matches=_integer(
            wrapper_text, "Successful matches", warnings, "Wrapper"
        ),
        unmatched_calls=_integer(
            wrapper_text, "Unmatched calls", warnings, "Wrapper"
        ),
        last_vm_argument=_field(wrapper_text, "Last VM argument"),
        registered_tcb=_field(wrapper_text, "Registered TCB"),
        registered_vm=_field(wrapper_text, "Registered VM"),
    )

    # Individual tasks
    for position, match in enumerate(task_matches):
        index = int(match.group(1))
        name = match.group(2).strip()

        end = (
            task_matches[position + 1].start()
            if position + 1 < len(task_matches)
            else text.find("========== SYSTEM TASK SUMMARY ==========")
        )

        if end < 0:
            end = len(text)

        task_text = text[match.end():end]

        session.tasks.append(
            _parse_task(index, name, task_text, warnings)
        )

    # System task summary
    system_text = _between(
        text,
        "========== SYSTEM TASK SUMMARY ==========",
        "--- MEMORY PROFILE ---",
    )

    if system_text is None:
        warnings.append("System task summary section is missing.")
        system_text = ""

    session.system = SystemSummary(
        registered_tasks=_integer(
            system_text, "Registered tasks", warnings, "System"
        ),
        total_dispatches=_integer(
            system_text, "Total dispatches", warnings, "System"
        ),
        task_owner_changes=_integer(
            system_text, "Task owner changes", warnings, "System"
        ),
        total_task_vm_cycles=_integer(
            system_text, "Total task VM cycles", warnings, "System"
        ),
        whole_benchmark_cycles=_integer(
            system_text, "Whole benchmark cycles", warnings, "System"
        ),
        non_task_residual_cycles=_integer(
            system_text, "Non-task residual", warnings, "System"
        ),
    )

    # Memory profile
    memory_text = _between(
        text, "--- MEMORY PROFILE ---", "--- ALLOCATION EVENT PROFILE ---"
    )

    if memory_text is None:
        warnings.append("Memory profile section is missing.")
        memory_text = ""

    total_before, total_after = _pair(
        memory_text, "Total memory", warnings, "Memory"
    )
    used_before, used_after = _pair(
        memory_text, "Used memory", warnings, "Memory"
    )
    free_before, free_after = _pair(
        memory_text, "Free memory", warnings, "Memory"
    )
    fragmentation_before, fragmentation_after = _pair(
        memory_text, "Fragmentation", warnings, "Memory"
    )

    session.memory = MemoryProfile(
        total_bytes_before=total_before,
        total_bytes_after=total_after,
        used_bytes_before=used_before,
        used_bytes_after=used_after,
        free_bytes_before=free_before,
        free_bytes_after=free_after,
        used_delta_bytes=_integer(
            memory_text, "Used delta", warnings, "Memory"
        ),
        free_delta_bytes=_integer(
            memory_text, "Free delta", warnings, "Memory"
        ),
        fragmentation_before=fragmentation_before,
        fragmentation_after=fragmentation_after,
    )

    # Allocation profile
    allocation_text = _between(
        text, "--- ALLOCATION EVENT PROFILE ---", "========== MRUBY/C PROFILER =========="
    )

    if allocation_text is None:
        warnings.append("Allocation event profile section is missing.")
        allocation_text = ""

    live_before, live_after = _pair(
        allocation_text, "Live usable bytes", warnings, "Allocation"
    )
    block_before, block_after = _pair(
        allocation_text, "Block-walk usable", warnings, "Allocation"
    )

    session.allocation = AllocationProfile(
        accounting_errors=_integer(allocation_text, "Accounting errors", warnings, "Allocation", optional=True),
        successful_allocations=_integer(
            allocation_text, "Successful allocations",
            warnings, "Allocation"
        ),
        free_operations=_integer(
            allocation_text, "Free operations",
            warnings, "Allocation"
        ),
        reallocation_calls=_integer(
            allocation_text, "Reallocation calls",
            warnings, "Allocation"
        ),
        allocation_failures=_integer(
            allocation_text, "Allocation failures",
            warnings, "Allocation"
        ),
        successful_request_bytes=_integer(
            allocation_text, "Successful request bytes",
            warnings, "Allocation"
        ),
        live_usable_bytes_before=live_before,
        live_usable_bytes_after=live_after,
        peak_live_usable_bytes=_integer(
            allocation_text, "Peak live usable bytes",
            warnings, "Allocation"
        ),
        block_walk_usable_bytes_before=block_before,
        block_walk_usable_bytes_after=block_after,
    )

    # General execution measurements
    profiler_text = _between(
        text,
        "========== MRUBY/C PROFILER ==========",
        "---------- OPCODE DISTRIBUTION ----------",
    )

    if profiler_text is None:
        warnings.append("Main profiler section is missing.")
        profiler_text = ""

    samples = _integer(text, "Total opcode cycle samples", warnings, "Profiler", optional=True)
    session.execution = ExecutionProfile(
        opcode_samples=samples,
        average_measured_cycles=_floating(text, "Average measured opcode cycles", warnings,
                                          "Profiler", optional=samples is None),
        system_clock_hz=_integer(
            profiler_text, "System clock", warnings, "Profiler"
        ),
        total_cycles=_integer(
            profiler_text, "Total cycles", warnings, "Profiler"
        ),
        execution_time_us=_integer(
            profiler_text, "Execution time", warnings, "Profiler"
        ),
        total_opcode_fetches=_integer(
            profiler_text, "Total opcode fetches",
            warnings, "Profiler"
        ),
        average_cycles_per_fetch=_floating(
            profiler_text, "Average cycles/fetch",
            warnings, "Profiler", optional=samples is not None
        ),
    )

    # Opcode distribution
    distribution_text = _between(
        text,
        "---------- OPCODE DISTRIBUTION ----------",
        "---------- OPCODE CYCLE COST ----------",
    )

    if distribution_text is None:
        warnings.append("Opcode distribution section is missing.")
    else:
        for line in distribution_text.splitlines():
            match = DISTRIBUTION_RE.match(line)

            if not match:
                continue

            name, opcode, executions, share = match.groups()

            session.opcode_distribution.append(
                OpcodeDistribution(
                    name=name,
                    opcode=int(opcode, 16),
                    executions=int(executions),
                    execution_share_percent=float(share),
                )
            )

    # Opcode cycle cost
    cycle_text = _between(
        text,
        "---------- OPCODE CYCLE COST ----------",
        "Total measured opcode cycles:",
    )

    if cycle_text is None:
        warnings.append("Opcode cycle cost section is missing.")
    else:
        session.opcode_cycle_measurement_scope = (
            _field(cycle_text, "Measurement")
        )

        for line in cycle_text.splitlines():
            match = CYCLE_COST_RE.match(line)

            if not match:
                continue

            name, executions, total, average, share = match.groups()

            session.opcode_cycle_cost.append(
                OpcodeCycleCost(
                    name=name,
                    executions=int(executions),
                    total_cycles=int(total),
                    average_cycles=float(average),
                    cycle_share_percent=float(share),
                )
            )

    session.total_measured_opcode_cycles = _integer(
        text,
        "Total measured opcode cycles",
        warnings,
        "Opcode cycle cost",
    )

    session.diagnostics = SessionDiagnostics(
        warnings=warnings,
        errors=[],
        checks=[],
    )

    return session

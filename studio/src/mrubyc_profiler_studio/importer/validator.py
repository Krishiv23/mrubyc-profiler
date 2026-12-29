"""Cross-check profiler measurements for internal consistency."""

from __future__ import annotations

from mrubyc_profiler_studio.models.session import (
    ProfilingSession,
    ValidationCheck,
)


def validate_session(session: ProfilingSession) -> list[ValidationCheck]:
    checks: list[ValidationCheck] = []

    def record(code: str, result: bool | None, message: str) -> None:
        if result is True:
            status = "passed"
        elif result is False:
            status = "failed"
        else:
            status = "warning"

        checks.append(
            ValidationCheck(
                code=code,
                status=status,
                message=message,
            )
        )

    def compare_sum(code, values, expected, description):
        if expected is None or any(v is None for v in values):
            record(code, None, f"{description}: insufficient data.")
            return

        actual = sum(values)

        record(
            code,
            actual == expected,
            f"{description}: calculated {actual:,}, "
            f"reported {expected:,}.",
        )

    # Task count
    expected = session.system.registered_tasks
    actual = len(session.tasks)

    record(
        "task_count",
        None if expected is None else actual == expected,
        f"Registered tasks: parsed {actual}, reported {expected}.",
    )

    # Task indices
    indices = [task.index for task in session.tasks]
    record(
        "task_indices",
        len(indices) == len(set(indices)),
        f"Task indices: {indices}.",
    )

    # Dispatch totals
    compare_sum(
        "task_dispatch_sum",
        [t.execution.dispatches for t in session.tasks],
        session.system.total_dispatches,
        "Task dispatch total",
    )

    # Task VM cycle totals
    compare_sum(
        "task_vm_cycle_sum",
        [t.execution.total_vm_cycles for t in session.tasks],
        session.system.total_task_vm_cycles,
        "Task VM cycle total",
    )

    # Whole benchmark cycle accounting
    task_cycles = session.system.total_task_vm_cycles
    residual = session.system.non_task_residual_cycles
    whole = session.system.whole_benchmark_cycles

    if None in (task_cycles, residual, whole):
        record(
            "whole_cycle_accounting",
            None,
            "Whole benchmark cycle accounting: insufficient data.",
        )
    else:
        calculated = task_cycles + residual

        record(
            "whole_cycle_accounting",
            calculated == whole,
            f"Task cycles + residual = {calculated:,}; "
            f"reported total = {whole:,}.",
        )

    # Wrapper accounting
    wrapper = session.wrapper_diagnostics

    if None in (
        wrapper.wrapper_entries,
        wrapper.successful_matches,
        wrapper.unmatched_calls,
    ):
        record(
            "wrapper_accounting",
            None,
            "Wrapper accounting: insufficient data.",
        )
    else:
        calculated = (
            wrapper.successful_matches + wrapper.unmatched_calls
        )

        record(
            "wrapper_accounting",
            calculated == wrapper.wrapper_entries,
            f"Matched + unmatched = {calculated}; "
            f"entries = {wrapper.wrapper_entries}.",
        )

    # Opcode execution totals
    compare_sum(
        "opcode_fetch_sum",
        [op.executions for op in session.opcode_distribution],
        session.execution.total_opcode_fetches,
        "Opcode execution count",
    )

    # Opcode table consistency
    distribution = {
        op.name: op.executions
        for op in session.opcode_distribution
    }

    costs = {
        op.name: op.executions
        for op in session.opcode_cycle_cost
    }

    if not distribution or not costs:
        record(
            "opcode_table_consistency",
            None,
            "Opcode table comparison: insufficient data.",
        )
    else:
        same_names = set(distribution) == set(costs)
        same_counts = (
            same_names
            and all(distribution[name] == costs[name] for name in distribution)
        )

        record(
            "opcode_table_consistency",
            same_counts,
            f"Distribution entries: {len(distribution)}; "
            f"cycle-cost entries: {len(costs)}.",
        )

    # Total measured opcode cycles
    compare_sum(
        "opcode_cycle_sum",
        [op.total_cycles for op in session.opcode_cycle_cost],
        session.total_measured_opcode_cycles,
        "Measured opcode cycle total",
    )

    # Memory deltas
    memory = session.memory

    for code, before, after, reported in (
        (
            "used_memory_delta",
            memory.used_bytes_before,
            memory.used_bytes_after,
            memory.used_delta_bytes,
        ),
        (
            "free_memory_delta",
            memory.free_bytes_before,
            memory.free_bytes_after,
            memory.free_delta_bytes,
        ),
    ):
        if None in (before, after, reported):
            record(code, None, f"{code}: insufficient data.")
        else:
            calculated = after - before
            record(
                code,
                calculated == reported,
                f"{code}: calculated {calculated:,}; "
                f"reported {reported:,}.",
            )

    # Independent live-memory cross-check
    allocation = session.allocation

    for code, live, walked, label in (
        (
            "live_memory_before",
            allocation.live_usable_bytes_before,
            allocation.block_walk_usable_bytes_before,
            "before benchmark",
        ),
        (
            "live_memory_after",
            allocation.live_usable_bytes_after,
            allocation.block_walk_usable_bytes_after,
            "after benchmark",
        ),
    ):
        if live is None or walked is None:
            record(code, None, f"Live memory {label}: insufficient data.")
        else:
            record(
                code,
                live == walked,
                f"Live memory {label}: event tracking = {live:,}; "
                f"block walk = {walked:,}.",
            )

    if session.allocation.accounting_errors is not None:
        record("accounting_errors", session.allocation.accounting_errors == 0,
               f"Allocator accounting errors: {session.allocation.accounting_errors}")

    # Current firmware reports sampled cycles, historical files use whole-window cycles.

    execution = session.execution

    if execution.opcode_samples is not None:
        compare_sum("sample_sum", [op.executions for op in session.opcode_cycle_cost],
                    execution.opcode_samples, "Opcode cycle samples")
        total = session.total_measured_opcode_cycles
        average = execution.average_measured_cycles
        expected = (total * 100 // execution.opcode_samples / 100
                    if execution.opcode_samples > 0 and total is not None else None)
        record("average_measured_cycles", None if expected is None else expected == average,
               f"Measured cycles per sample: expected {expected}, reported {average}")
    elif (
        execution.total_cycles is None
        or execution.total_opcode_fetches is None
        or execution.average_cycles_per_fetch is None
        or execution.total_opcode_fetches == 0
    ):
        record(
            "average_cycles_per_fetch",
            None,
            "Average cycles per fetch: insufficient data.",
        )
    else:
        calculated = (
            execution.total_cycles / execution.total_opcode_fetches
        )

        record(
            "average_cycles_per_fetch",
            abs(calculated - execution.average_cycles_per_fetch) <= 0.01,
            f"Calculated average: {calculated:.4f}; "
            f"reported: {execution.average_cycles_per_fetch:.2f}.",
        )

    # Execution time vs system clock
    if (
        execution.total_cycles is None
        or execution.system_clock_hz is None
        or execution.execution_time_us is None
        or execution.system_clock_hz == 0
    ):
        record(
            "execution_time",
            None,
            "Execution time conversion: insufficient data.",
        )
    else:
        calculated = (
            execution.total_cycles
            * 1_000_000
            / execution.system_clock_hz
        )

        record(
            "execution_time",
            abs(calculated - execution.execution_time_us) <= 2,
            f"Calculated execution time: {calculated:.2f} us; "
            f"reported: {execution.execution_time_us} us.",
        )

    # Finalize diagnostics
    session.diagnostics.checks = checks

    session.diagnostics.errors = [
        check.message
        for check in checks
        if check.status == "failed"
    ]

    validation_warnings = [
        check.message
        for check in checks
        if check.status == "warning"
    ]

    session.diagnostics.warnings = list(
        dict.fromkeys(
            session.diagnostics.warnings + validation_warnings
        )
    )

    return checks

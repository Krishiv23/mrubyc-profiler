"""Read-only compatibility with full legacy UART text. Never create experiment receipts."""
from dataclasses import asdict
from mrubyc_profiler_studio.importer.parser import parse_report
from mrubyc_profiler_studio.importer.report_splitter import split_reports
from mrubyc_profiler_studio.importer.validator import validate_session
from profiler_core import firmware as fp


def inspect(raw, filename):
    text = raw.decode("utf-8")
    split = split_reports(text)
    reports = []
    for occurrence in split.reports:
        if not occurrence.complete:
            reports.append(dict(index=occurrence.index,status="incomplete"))
            continue
        session = parse_report(occurrence,text,filename)
        validate_session(session)
        record = asdict(session)
        record.pop("metadata")  # Studio assigns a local UUID and wall clock at parse time
        errors = record["diagnostics"]["errors"]
        e = session.execution
        if None not in (e.total_cycles,e.execution_time_us,e.system_clock_hz):
            if not e.system_clock_hz or e.execution_time_us!=e.total_cycles*1000000//e.system_clock_hz:
                errors.append("clock truncation mismatch")
        if e.total_cycles is not None and session.system.whole_benchmark_cycles is not None:
            if e.total_cycles!=session.system.whole_benchmark_cycles:
                errors.append("benchmark totals disagree")
        a = session.allocation
        if None not in (a.live_usable_bytes_before,a.live_usable_bytes_after,a.peak_live_usable_bytes):
            if a.peak_live_usable_bytes<max(a.live_usable_bytes_before,a.live_usable_bytes_after):
                errors.append("peak below endpoint")
        for task in record["tasks"]:
            t = task["execution"]
            if t["dispatches"] and None not in (t["average_cycles"],t["total_vm_cycles"]):
                if t["average_cycles"]!=t["total_vm_cycles"]//t["dispatches"]:
                    errors.append("invalid average for "+task["name"])
        for table in ("opcode_distribution","opcode_cycle_cost"):
            names = [r["name"] for r in record[table]]
            if len(set(names))!=len(names):
                errors.append("duplicate opcode in "+table)
        record["status"] = "invalid" if errors else "partial" if record["diagnostics"]["warnings"] else "descriptive"
        reports.append(record)
    return dict(schema="mrubyc-profiler/legacy-inspection/1",origin="legacy UART file",
                comparison="PROHIBITED",timing="unassured",sha256=fp.digest(raw),bytes=len(raw),
                unavailable=["firmware","target","session_token","M2_CRC","coverage","overhead"],
                warnings=split.warnings,reports=reports)

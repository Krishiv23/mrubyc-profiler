"""Read-only compatibility with full legacy UART text. Never create experiment receipts."""
from dataclasses import asdict
from pathlib import Path
import json
from mrubyc_profiler_studio.importer.parser import parse_report
from mrubyc_profiler_studio.importer.report_splitter import split_reports
from mrubyc_profiler_studio.importer.validator import validate_session
import firmware_provenance as fp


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


def cli(args):
    fp.require(args.id=="uart" and args.path and not any((args.intent,args.review,args.other,args.session)),
               "use NEW_DIRECTORY uart legacy FILE")
    path = args.path
    fp.require(path.is_file() and not path.is_symlink() and path.stat().st_size<=16*1024*1024,
               "expected regular capture file up to 16 MiB")
    raw = path.read_bytes()
    out = args.store.resolve()
    fp.require(not out.is_relative_to(Path("firmware").resolve()),"output outside firmware required")
    out.mkdir(mode=0o700)
    with (out/"capture.txt").open("xb") as f:
        f.write(raw)
    data = inspect(raw,path.name)
    fp.dump(out/"inspection.json",data)
    if args.json:
        print(json.dumps(data,sort_keys=True,allow_nan=False,indent=2))
    else:
        print("Legacy UART, descriptive only, unassured timing. SHA256",data["sha256"])
        for r in data["reports"]:
            if r.get("source",{}).get("duplicate_of"):
                print("duplicate of report",r["source"]["duplicate_of"],r["status"])
                continue
            print(r["status"])
            if "system" not in r:
                continue
            print("benchmark cycles",r["execution"]["total_cycles"],"VM cycles",
                  r["system"]["total_task_vm_cycles"],"residual",r["system"]["non_task_residual_cycles"])
            for t in r["tasks"]:
                print(t["name"],"dispatches",t["execution"]["dispatches"],"VM cycles",t["execution"]["total_vm_cycles"])
            print("peak usable bytes",r["allocation"]["peak_live_usable_bytes"],"fetches",
                  r["execution"]["total_opcode_fetches"],"measured opcode cycles",r["total_measured_opcode_cycles"])
            for msg in r["diagnostics"]["errors"]+r["diagnostics"]["warnings"]:
                print(msg)
        print("Full fields and tables",out/"inspection.json")
    return int(not data["reports"] or any(r["status"]!="descriptive" for r in data["reports"]))

"""Offline migration boundary. Never writes a Studio session or turns v1 into v2."""
import hashlib
import re
from dataclasses import dataclass

from profiler_core.contracts.compat import compare, reference_capture, HEADER
from profiler_core.contracts.report import require
from profiler_core.contracts.transport import decode


@dataclass(frozen=True)
class Import:
    dialect: str
    origin: str
    raw_sha256: str
    reports: tuple


def legacy(raw):
    """Keep raw bytes outside this view and preserve dialect-specific labels."""
    digest = hashlib.sha256(raw).hexdigest()
    if raw.lstrip().startswith(HEADER.encode()):
        return Import("summary", "legacy", digest, tuple(reference_capture(raw)["occurrences"]))
    from mrubyc_profiler_studio.importer.report_splitter import split_reports
    from mrubyc_profiler_studio.importer.parser import parse_report
    from mrubyc_profiler_studio.importer.validator import validate_session
    text = raw.decode("utf8")
    split = split_reports(text)
    require(split.reports and not split.preamble.strip() and not split.trailing.strip(),
            "ambiguous capture or unsupported dialect")
    reports = []
    for occurrence in split.reports:
        require(occurrence.complete, "incomplete v1")
        obj = parse_report(occurrence, text, "archived.txt")
        checks = validate_session(obj)
        # Preserve labels whose scopes cannot be inferred from the v1 numeric field.
        labels = re.findall(
            r"(?m)^(Execution share|Tracked VM share|Benchmark share|Fragmentation|"
            r"Used/Free block transitions|Average cycles/fetch|Total opcode cycle samples|"
            r"Average measured opcode cycles):[ \t]*(.*?)[\r]?$", occurrence.raw_text)
        reports.append(dict(model=obj, labels=labels, checks=checks, duplicate_of=occurrence.duplicate_of))
    return Import("studio-v1", "legacy", digest, tuple(reports))


def aggregate(raw, expected, seen, frozen):
    """A capture plan comes from the host ledger, never from an untrusted frame."""
    require(expected["build"]["elf"] not in frozen, "sealed legacy firmware cannot emit M2")
    synthetic = expected.get("extensions", {}).get("origin") == "synthetic"
    obj = decode(raw, expected, seen)
    return Import("M2", "synthetic" if synthetic else "unverified",
                  hashlib.sha256(raw).hexdigest(), (obj,))


def gate(left, right, key):
    if left.dialect != "M2" or right.dialect != "M2" or left.origin != right.origin:
        return "incompatible", ["dialect or origin"]
    # This offline adapter has no programming or execution attestation.
    level, reasons = compare(left.reports[0], right.reports[0], key)
    if left.origin == "synthetic":
        reasons.append("synthetic only")
    return level, reasons

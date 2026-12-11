"""Detect and extract mruby/c profiler reports from UART captures."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


REPORT_HEADER = "========== TASK PERFORMANCE REPORT =========="
SEPARATOR_RE = re.compile(r"^={10,}$")
TOTAL_MARKER_RE = re.compile(
    r"^Total measured opcode cycles:\s*\d+\s*$"
)


@dataclass(frozen=True)
class ReportOccurrence:
    index: int
    start_line: int
    end_line: int
    raw_text: str
    sha256: str
    complete: bool
    duplicate_of: int | None


@dataclass(frozen=True)
class SplitResult:
    reports: tuple[ReportOccurrence, ...]
    preamble: str
    trailing: str
    warnings: tuple[str, ...]


def _clean_line(line: str) -> str:
    return line.rstrip("\r\n").strip()


def _fingerprint(raw_text: str) -> str:
    normalized = (
        raw_text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .rstrip("\n")
    )
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def split_reports(text: str) -> SplitResult:
    lines = text.splitlines(keepends=True)

    header_indices = [
        i for i, line in enumerate(lines)
        if _clean_line(line) == REPORT_HEADER
    ]

    if not header_indices:
        return SplitResult(
            reports=(),
            preamble=text,
            trailing="",
            warnings=("No profiler report header was found.",),
        )

    reports = []
    warnings = []
    first_seen = {}

    for position, start in enumerate(header_indices):
        next_start = (
            header_indices[position + 1]
            if position + 1 < len(header_indices)
            else len(lines)
        )

        total_index = None

        for i in range(start, next_start):
            if TOTAL_MARKER_RE.fullmatch(_clean_line(lines[i])):
                total_index = i
                break

        end_index = None

        if total_index is not None:
            for i in range(total_index + 1, next_start):
                if SEPARATOR_RE.fullmatch(_clean_line(lines[i])):
                    end_index = i
                    break

        complete = end_index is not None
        last_index = end_index if complete else next_start - 1

        raw_text = "".join(lines[start:last_index + 1])
        fingerprint = _fingerprint(raw_text)

        duplicate_of = None

        if complete:
            duplicate_of = first_seen.get(fingerprint)

            if duplicate_of is None:
                first_seen[fingerprint] = position + 1
            else:
                warnings.append(
                    f"Report {position + 1} duplicates report "
                    f"{duplicate_of}."
                )
        else:
            warnings.append(
                f"Report {position + 1} is incomplete "
                f"(starts at line {start + 1})."
            )

        reports.append(
            ReportOccurrence(
                index=position + 1,
                start_line=start + 1,
                end_line=last_index + 1,
                raw_text=raw_text,
                sha256=fingerprint,
                complete=complete,
                duplicate_of=duplicate_of,
            )
        )

    preamble = "".join(lines[:header_indices[0]])
    trailing = "".join(lines[reports[-1].end_line:])

    return SplitResult(
        reports=tuple(reports),
        preamble=preamble,
        trailing=trailing,
        warnings=tuple(warnings),
    )

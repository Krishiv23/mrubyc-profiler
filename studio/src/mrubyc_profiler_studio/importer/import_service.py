"""Orchestrate UART capture import, parsing, validation and export."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mrubyc_profiler_studio.importer.report_splitter import split_reports
from mrubyc_profiler_studio.importer.parser import parse_report
from mrubyc_profiler_studio.importer.validator import validate_session
from mrubyc_profiler_studio.models.session import ProfilingSession


@dataclass(frozen=True)
class ImportResult:
    session: ProfilingSession
    report_count: int
    session_directory: Path
    json_path: Path
    capture_path: Path


def import_capture(
    capture_file: str | Path,
    sessions_directory: str | Path,
    report_index: int = 1,
) -> ImportResult:
    """Import one selected report from a UART capture.

    Report indices are one-based. The original capture is preserved
    byte-for-byte alongside the normalized JSON session.
    """

    source_path = Path(capture_file)

    if not source_path.is_file():
        raise FileNotFoundError(
            f"UART capture does not exist: {source_path}"
        )

    if report_index < 1:
        raise ValueError("Report index must be at least 1.")

    raw_bytes = source_path.read_bytes()

    try:
        capture_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "UART capture is not valid UTF-8 text."
        ) from exc

    split_result = split_reports(capture_text)

    if not split_result.reports:
        raise ValueError(
            "No profiler reports found in the UART capture."
        )

    if report_index > len(split_result.reports):
        raise ValueError(
            f"Report {report_index} does not exist. "
            f"Capture contains {len(split_result.reports)} report(s)."
        )

    report = split_result.reports[report_index - 1]

    if not report.complete:
        raise ValueError(
            f"Report {report_index} is incomplete and cannot be imported."
        )

    session = parse_report(
        report=report,
        capture_text=capture_text,
        capture_filename=source_path.name,
    )

    # Validate extracted measurements.
    validate_session(session)

    # Preserve capture-level warnings, including duplicate reports.
    session.diagnostics.warnings.extend(
        warning
        for warning in split_result.warnings
        if warning not in session.diagnostics.warnings
    )

    # Create a unique output directory.
    sessions_directory = Path(sessions_directory)
    session_directory = (
        sessions_directory / session.metadata.session_id
    )

    session_directory.mkdir(parents=True, exist_ok=False)

    raw_output = session_directory / "capture.txt"
    json_output = session_directory / "session.json"

    # Preserve original bytes, including original line endings.
    raw_output.write_bytes(raw_bytes)

    session.save(json_output)

    return ImportResult(
        session=session,
        report_count=len(split_result.reports),
        session_directory=session_directory,
        json_path=json_output,
        capture_path=raw_output,
    )

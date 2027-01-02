"""Studio adapters for local evidence. Imported claims never establish provenance."""
from __future__ import annotations

import io
from functools import lru_cache
import json
from zipfile import BadZipFile, ZipFile, ZIP_STORED, ZIP_DEFLATED
import os
from pathlib import Path
import re
import tempfile

import firmware_provenance as fp
import profile_legacy
import report
import profile_validation
from catalogue import CAT

ROOT = Path(__file__).resolve().parents[4]
MAX_UPLOAD = 16 * 1024 * 1024
KINDS = {"observation": "observation.txt", "uart": "capture.txt", "m2": "capture.m2", "session": "session.json", "report": "report.json", "package": "report.zip"}
MVP = {key: data for key, data in CAT.items() if data["phase"] == "mvp"}


def private_store():
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    root = Path(os.environ.get("MRUBYC_STUDIO_STORE") or state / "mrubyc-profiler-studio").resolve()
    if root.is_relative_to(ROOT):
        raise ValueError("Studio storage must be outside the source tree")
    return root


def wire(obj):
    """JSON numbers with guaranteed round-trip precision in browser clients."""
    if type(obj) is int and abs(obj) > (1 << 53) - 1:
        return str(obj)
    if isinstance(obj, dict):
        return {key: wire(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [wire(value) for value in obj]
    return obj


def filename(value):
    if (not value or len(value) > 128 or value in {".", ".."} or
            any(c in value for c in "/\\") or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("Expected a plain filename up to 128 characters")
    return value


def directory(group, identifier):
    if not re.fullmatch(r"[0-9a-f]{64}", identifier):
        raise ValueError("Invalid evidence ID")
    root = private_store() / group
    path = root / identifier
    if path.resolve() != path:
        raise ValueError("Unsafe evidence location")
    return path


def lock_store(lock):
    """Closing the handle releases either OS lock."""
    if os.name == "nt":
        import msvcrt
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
    else:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX)


def publish(parent, identifier, files):
    """Serialize writers and publish a complete immutable directory."""
    parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (parent / ".studio.lock").open("a") as lock:
        lock_store(lock)
        dest = parent / identifier
        if dest.is_dir():
            return False
        with tempfile.TemporaryDirectory(prefix=".studio-", dir=parent) as temp:
            staging = Path(temp) / "payload"
            staging.mkdir(mode=0o700)
            for name, data in files.items():
                with (staging / name).open("xb") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
            staging.rename(dest)
            if os.name == "nt":
                return True  # Windows has no directory fsync.
            descriptor = os.open(parent, os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    return True


def inspect_package(raw):
    """Inspect only flat Stage 3 report packages. Never extract files."""
    with ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        report.require(len(names) == len(entries) <= 64 and
                       {"report.json", "manifest.json", "SHA256SUMS"} <= names,
                       "Invalid report package inventory")
        for entry in entries:
            report.require(re.fullmatch(r"(?:[A-Za-z0-9_-]+\.(?:html|md|json|csv|txt)|SHA256SUMS)",
                                        entry.filename) and
                           entry.compress_type in {ZIP_STORED, ZIP_DEFLATED} and
                           not entry.flag_bits & 1 and (entry.external_attr >> 28) in (0, 8),
                           "Unsupported package member")
        report.require(sum(entry.file_size for entry in entries) <= 16 * 1024 * 1024,
                       "Expanded package exceeds the size limit")
        manifest = archive.read("SHA256SUMS").decode("ascii")
        hashes = {}
        for line in manifest.splitlines():
            match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
            report.require(match and match[2] not in hashes, "Malformed package checksums")
            hashes[match[2]] = match[1]
        report.require(set(hashes) == names - {"SHA256SUMS"}, "Package checksums do not cover inventory")
        for name, expected in hashes.items():
            report.require(fp.digest(archive.read(name)) == expected, "Package checksum mismatch")
        data = inspect("report", archive.read("report.json"), "report.json")
        pinned = json.loads(archive.read("manifest.json"), object_pairs_hook=report.unique)
        report.require(isinstance(pinned, dict) and pinned.get("schema") == "mrubyc-profiler/report-input/1"
                       and pinned == data["report"].get("manifest"), "Package manifest mismatch")
        return dict(data, integrity="Checksums match; original inputs unverified")


def inspect(kind, raw, name):
    if kind == "observation":
        import profile_observe
        import profile_overhead
        if raw.startswith(profile_overhead.PREFIX):
            return profile_overhead.inspect(raw)
        return profile_observe.inspect(raw)
    if kind == "uart":
        data = profile_legacy.inspect(raw, name)
        data["status"] = "inspected" if data["reports"] else "incomplete"
        return data
    if kind == "m2":
        return profile_validation.inspect_unbound(raw)
    if kind == "package":
        return inspect_package(raw)
    if kind == "report":
        obj = json.loads(raw, object_pairs_hook=report.unique)
        report.require(isinstance(obj, dict) and obj.get("schema") == "mrubyc-profiler/report/1",
                       "Unsupported engineering report schema")
        sections = obj.get("sections")
        report.require(isinstance(sections, list) and len(sections) <= 150, "Invalid report sections")
        for section in sections:
            report.require(isinstance(section, dict) and isinstance(section.get("title"), str)
                           and isinstance(section.get("columns"), list) and isinstance(section.get("rows"), list)
                           and all(isinstance(row, list) for row in section["rows"]),
                           "Invalid report table")
        return dict(status="limited", origin="imported report", timing="unknown", comparison="PROHIBITED",
                    report=obj, findings=[dict(code="INPUTS_UNVERIFIED",
                                              action="Verify the original package against its pinned inputs.")])
    session = report.loads(raw)
    return dict(status="limited", origin="structured import", timing="unknown",
                comparison="PROHIBITED", session=session,
                findings=[dict(code="NO_EXECUTION_PROOF",
                               action="Inspect the original experiment journal for validated observations.")])


def ingest(kind, raw, name):
    if kind == "uart" and raw.startswith((b"OBS", b"COST1\n")):
        kind = "observation"
    name = filename(name)
    if kind not in KINDS or not 0 < len(raw) <= MAX_UPLOAD:
        raise ValueError("Expected a supported, nonempty capture within 16 MiB")
    identifier = fp.digest(kind.encode() + b"\0" + raw)
    path = directory("imports", identifier)
    try:
        data = inspect(kind, raw, name)
        json.dumps(data, allow_nan=False)
    except (ValueError, UnicodeError, OverflowError, RecursionError, BadZipFile, RuntimeError) as exc:
        incomplete = kind == "m2" and b"\nEND " not in raw
        data = dict(status="incomplete" if incomplete else "invalid",
                    comparison="PROHIBITED", origin=kind, timing="unknown",
                    findings=[dict(code="MISSING_END" if incomplete else "IMPORT_INVALID",
                                   observed=str(exc)[:500],
                                   action="Check the selected format and obtain the complete original capture.")])
    data.update(id=identifier, kind=kind, filename=name, raw_sha256=fp.digest(raw), bytes=len(raw))
    fresh = publish(path.parent, identifier, {KINDS[kind]: raw,
                  "inspection.json": json.dumps(data, allow_nan=False).encode()})
    return dict(id=identifier, duplicate=not fresh, status=data["status"])


def inspection(identifier):
    from profile_experiment import read

    path = directory("imports", identifier) / "inspection.json"
    if not path.is_file():
        raise FileNotFoundError("Import not found")
    if path.resolve() != path:
        raise ValueError("Unsafe inspection path")
    data = read(path)
    if data.get("id") != identifier or data.get("kind") not in KINDS:
        raise ValueError("Import identity mismatch")
    data["archived"] = directory("archive", identifier).is_file()
    return data


@lru_cache(maxsize=512)
def import_summary(path, modified, size):
    """Cache only compact immutable fields. Archive state is read on every list."""
    item = inspection(path.parent.name)
    summary = {key: item.get(key) for key in ("id", "filename", "kind", "status", "origin", "timing")}
    summary["occurrences"] = list(uart_occurrences(dict(item, archived=False)))
    return summary


def imports():
    root = private_store() / "imports"
    items = []
    for path in sorted(root.glob("*/inspection.json"), reverse=True):
        identifier = path.parent.name
        if not re.fullmatch(r"[0-9a-f]{64}", identifier) or path.resolve() != path:
            continue
        try:
            stat = path.stat()
            summary = dict(import_summary(path, stat.st_mtime_ns, stat.st_size))
            summary["archived"] = directory("archive", identifier).is_file()
            if summary["archived"]:
                summary["occurrences"] = []
        except (OSError, ValueError):
            summary = dict(id=identifier, filename="Unreadable record " + identifier[:12],
                           origin="Local", status="unavailable", occurrences=[])
        items.append(summary)
    return items


def summaries(attempt):
    """Project verified rows and a definition for every inactive SUMMARY metric."""
    rows = attempt.get("metrics", [])
    present = {metric["row"]["id"] for metric in rows}
    return rows + [dict(row=dict(id=key, unit=meta["unit"], status="unavailable"),
                        validity="not_applicable" if key in attempt.get("inactive", []) else "unavailable",
                        code="INACTIVE" if key in attempt.get("inactive", []) else "NO_OBSERVATION")
                   for key, meta in MVP.items() if key not in present]


def aggregates(attempt):
    """Build compact charts from valid counters with contract-matched limits."""
    rows = {(m["row"]["id"], m["row"]["subject"], m["row"]["point"]): m["row"]["value"]
            for m in attempt.get("metrics", [])
            if m["validity"] == "valid" and "value" in m["row"]}
    meta = attempt.get("metadata", {})
    capacity = meta.get("target", {}).get("arena")
    heap = []
    if capacity:
        for label, key, point in (("Opening occupied", "heap.occupied", "open"),
                ("Closing occupied", "heap.occupied", "close"),
                ("Largest free block at close", "heap.largest", "close")):
            value = rows.get((key, 0, point))
            if value is not None and 0 <= value <= capacity:
                heap.append(dict(label=label, value=value, denominator=capacity, unit="bytes"))
    dispatches = []
    total = rows.get(("vm.dispatches", 0, "run"), 0)
    for task in meta.get("tasks", []):
        value = rows.get(("task.calls", task["id"], "run"))
        if total and value is not None and 0 <= value <= total:
            dispatches.append(dict(label=task["key"], value=value,
                                   denominator=total, unit="dispatches"))
    return dict(heap=heap, dispatches=dispatches)


def set_archived(identifier, archived):
    """Move a record in the explorer without moving or modifying evidence bytes."""
    inspection(identifier)
    flags = private_store() / "archive"
    flags.mkdir(mode=0o700, exist_ok=True)
    marker = directory("archive", identifier)
    with (flags / ".studio.lock").open("a") as lock:
        lock_store(lock)
        if archived:
            marker.touch(mode=0o600, exist_ok=True)
        else:
            marker.unlink(missing_ok=True)
    return {"id": identifier, "archived": archived}


def registered_evidence():
    """The launcher owns this mapping. Requests supply labels only."""
    return json.loads(os.environ.get("MRUBYC_STUDIO_EVIDENCE", "{}"))


def registered_inspection(label):
    import profile_campaign as campaign
    import profile_validation as validation
    from profile_experiment import read

    entry = registered_evidence().get(label)
    if entry is None:
        raise FileNotFoundError("Unknown registered evidence")
    root = Path(entry)
    if (root / "report.json").is_file() and (root / "SHA256SUMS").is_file():
        files = list(root.iterdir())
        report.require(len(files) <= 64 and all(p.is_file() and not p.is_symlink() for p in files)
                       and sum(p.stat().st_size for p in files) <= MAX_UPLOAD,
                       "Unsupported local report inventory")
        stream = io.BytesIO()
        with ZipFile(stream, "w") as archive:
            for item in files:
                archive.write(item, item.name)
        return inspect_package(stream.getvalue())
    report.require(root.is_relative_to(ROOT),
                   "Live inspection requires the original checkout location; register the retained report instead")
    if (root / "campaign.json").is_file():
        name = read(root / "campaign.json")["name"]
        return dict(status="inspected", campaign=campaign.report(root, name))
    journals = sorted(p.name[:-14] for p in root.glob("*.00000000.json"))
    report.require(bool(journals) and len(journals) <= 32, "No supported Stage 3 journals")
    return dict(status="inspected", journals={name: validation.validate(root, name) for name in journals})


def uart_occurrences(item):
    """Complete descriptive records only. This does not confer timing assurance."""
    if item["kind"] == "uart" and not item["archived"]:
        for row in item.get("reports", []):
            if row.get("status") == "descriptive":
                index = row["source"]["report_index"]
                yield dict(session_id=f"uart-{item['id']}-{index}", report_index=index,
                           capture_filename="Imported · " + item["filename"])


def comparison_import(key):
    _, identifier, _ = key.split("-", 2)
    item = inspection(identifier)
    for choice in uart_occurrences(item):
        if choice["session_id"] != key:
            continue
        raw = checked_raw(item)
        for row in profile_legacy.inspect(raw, item["filename"])["reports"]:
            if (row.get("status") == "descriptive" and
                    row["source"]["report_index"] == choice["report_index"]):
                return dict(row, metadata=dict(session_id=key, workload_name=item["filename"]))
    raise ValueError("Select a complete, valid, active UART report")


def checked_raw(item):
    path = directory("imports", item["id"]) / KINDS[item["kind"]]
    if path.resolve() != path or path.stat().st_size > MAX_UPLOAD:
        raise ValueError("Invalid capture file")
    raw = path.read_bytes()
    if fp.digest(item["kind"].encode() + b"\0" + raw) != item["id"]:
        raise ValueError("Capture no longer matches its import identity")
    return raw

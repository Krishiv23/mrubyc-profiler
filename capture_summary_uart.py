#!/usr/bin/env python3
"""One-attempt UART capture for an already-reserved mruby/c SUMMARY session.

This script does not flash, reset, program, or authorize a board operation.
Hold the target in RESET, open its ST-LINK VCP port with this script, then
release RESET when prompted. It sends the exact 38-byte request from the
existing profile_capture.py reservation and ingests the attempt once.

Place this file in the repository root, beside profile_capture.py.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import time
from typing import Any

BAUD = 115200
MAX_LINE = 160
MAX_RAW = 37200
END_RE = re.compile(rb"END ([0-9a-f]{32}) ([0-9]+) ([0-9]+) ([0-9a-f]{8})\n\Z")


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path, unique: Any) -> dict[str, Any]:
    value = json.loads(path.read_bytes(), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def write_exclusive(path: Path, data: bytes, mode: int = 0o600) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def write_json_exclusive(path: Path, value: dict[str, Any]) -> None:
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")
    write_exclusive(path, payload)


class PartialLineTimeout(TimeoutError):
    def __init__(self, message: str, partial: bytes):
        super().__init__(message)
        self.partial = partial


def read_line(ser: Any, deadline: float) -> bytes:
    """Read exactly one bounded LF-terminated UART line."""
    line = bytearray()
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        ser.timeout = min(0.5, max(0.02, remaining))
        chunk = ser.read_until(expected=b"\n", size=MAX_LINE + 1)
        if chunk:
            line.extend(chunk)
            if len(line) > MAX_LINE:
                raise ValueError(f"UART line exceeds {MAX_LINE} bytes")
            if line.endswith(b"\n"):
                return bytes(line)
    if line:
        raise PartialLineTimeout(
            f"partial UART line at timeout ({len(line)} bytes)", bytes(line)
        )
    raise TimeoutError("UART read timed out")


def preflight(repo: Path, bundle: Path, reservation: Path, program_log: Path):
    sys.path.insert(0, str(repo))
    try:
        import profile_capture  # type: ignore
    except Exception as exc:  # pragma: no cover - environment-dependent import
        raise RuntimeError(f"could not import repository profile_capture.py: {exc}") from exc

    bundle = bundle.resolve()
    reservation = reservation.resolve()
    program_log = program_log.resolve()
    if not (repo / "profile_capture.py").is_file():
        raise ValueError(f"repository root does not contain profile_capture.py: {repo}")
    if not bundle.is_dir() or not (bundle / "manifest.json").is_file():
        raise ValueError(f"not a verified build/1 bundle directory: {bundle}")
    if not reservation.is_dir():
        raise ValueError(f"reservation directory does not exist: {reservation}")

    permissions = stat.S_IMODE(reservation.stat().st_mode)
    if permissions & 0o077:
        raise PermissionError(
            f"reservation directory must be private (0700 or stricter); currently {permissions:04o}"
        )
    for name in ("plan.json", "record.json", "request"):
        if not (reservation / name).is_file():
            raise FileNotFoundError(f"reservation is missing {name}")
    for name in ("attempt.raw", "receipt.json", "failure.json", "capture.json"):
        if (reservation / name).exists():
            raise FileExistsError(
                f"{name} already exists; this reservation is one-attempt and cannot be reused"
            )
    if not program_log.is_file():
        raise FileNotFoundError(f"programming verification log not found: {program_log}")

    info = load_json(reservation / "plan.json", profile_capture.unique)
    record = load_json(reservation / "record.json", profile_capture.unique)
    log_bytes = program_log.read_bytes()
    expected = info.get("expected", {})
    token = expected.get("session")
    mask = info.get("mask")
    service = info.get("service")
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{32}", token) or int(token, 16) == 0:
        raise ValueError("reservation has an invalid session token")
    if reservation.name != token:
        raise ValueError("reservation directory name does not match session token")
    if type(mask) is not int or not 0 <= mask <= 0xFFFF or service not in ("U", "B", "E"):
        raise ValueError("reservation has an invalid mask or service policy")
    if info.get("experiment") != "none" or expected.get("mode") != "SUMMARY":
        raise ValueError("this helper only accepts ordinary production SUMMARY reservations")
    if mask != 0x7F or service != "U":
        raise ValueError("this procedure requires full SUMMARY mask 0x007f and unassured service U")

    request = (reservation / "request").read_bytes()
    wanted_request = f"{token}{mask:04x}{service}\n".encode("ascii")
    if request != wanted_request or len(request) != 38:
        raise ValueError("reserved request is not the exact expected 38-byte command")

    if record.get("log_sha256") != sha256(log_bytes):
        raise ValueError("programming log SHA-256 does not match the reserved record")
    if record.get("program_verify") != "PASS":
        raise ValueError("programming record does not attest program verification PASS")
    if record.get("board") != expected.get("target", {}).get("board"):
        raise ValueError("programming record board does not match reserved target")
    if record.get("elf") != expected.get("build", {}).get("elf"):
        raise ValueError("programming record ELF identity does not match reserved build")

    # Re-derive the capture plan from the bundle, then compare it with the saved reservation.
    trusted = profile_capture.describe(bundle, mask=mask, service=service)
    trusted["expected"]["session"] = token
    if profile_capture.fp.identity(info) != profile_capture.fp.identity(trusted):
        raise ValueError("saved reservation does not match the verified build bundle")

    recipe = info.get("recipe")
    if not isinstance(recipe, str) or not re.fullmatch(r"p[0-9a-f]{64}", recipe):
        raise ValueError("reserved build recipe tag is missing or malformed")
    banner = f"BUILD {recipe}\n".encode("ascii")
    return profile_capture, info, record, log_bytes, token, request, banner


def capture(args: argparse.Namespace) -> int:
    repo = args.repo.resolve()
    bundle = args.bundle.resolve()
    reservation = args.reservation.resolve()
    program_log = args.program_log.resolve()

    (profile_capture, info, record, log_bytes, token,
     request, expected_banner) = preflight(repo, bundle, reservation, program_log)

    try:
        import serial  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "PySerial is required. Install it in your project virtual environment: "
            "python -m pip install pyserial"
        ) from exc

    raw = bytearray()
    request_sent = False
    banner_seen = False
    trailer_seen = False
    start_time = utc_now()
    started_monotonic = time.monotonic()
    serial_info: dict[str, Any] = {}
    failure: str | None = None

    # Construct closed, set control lines low before opening, then open. Keep the
    # physical RESET button held while connecting/opening the VCP port.
    ser = serial.Serial(port=None, baudrate=BAUD, bytesize=8, parity="N",
                        stopbits=1, timeout=0.25, write_timeout=2,
                        xonxoff=False, rtscts=False, dsrdtr=False)
    ser.port = args.port
    ser.dtr = False
    ser.rts = False
    try:
        ser.open()
        ser.dtr = False
        ser.rts = False
        serial_info = {
            "port": args.port,
            "baud": BAUD,
            "bytesize": 8,
            "parity": "N",
            "stopbits": 1,
            "rtscts": False,
            "xonxoff": False,
        }
        print(f"Serial port open: {args.port} at {BAUD} 8N1.")
        print("Keep the board's RESET button held. When ready, press Enter here;")
        input("then release RESET immediately to let the firmware send its BUILD banner. ")

        banner_deadline = time.monotonic() + args.banner_timeout
        try:
            banner_line = read_line(ser, banner_deadline)
        except PartialLineTimeout as exc:
            raw.extend(exc.partial)
            failure = f"BUILD banner not received: {exc}"
            raise
        except Exception as exc:
            failure = f"BUILD banner not received: {exc}"
            raise
        raw.extend(banner_line)
        if banner_line != expected_banner:
            failure = (
                "BUILD banner mismatch; request was NOT sent. "
                f"Expected {expected_banner!r}, received {banner_line!r}"
            )
            raise ValueError(failure)
        banner_seen = True
        print("BUILD banner matched the reserved recipe.")

        # From this point onward assume the one-shot request may have reached
        # the target, even if the host write/flush reports an error.
        request_sent = True
        written = ser.write(request)
        ser.flush()
        if written != len(request):
            failure = f"short UART request write: {written}/{len(request)} bytes"
            raise IOError(failure)
        print(f"Sent reserved request exactly once ({len(request)} bytes). Reading M2 report...")

        report_deadline = time.monotonic() + args.report_timeout
        while time.monotonic() < report_deadline:
            try:
                line = read_line(ser, report_deadline)
            except PartialLineTimeout as exc:
                raw.extend(exc.partial)
                failure = str(exc)
                break
            except TimeoutError as exc:
                failure = str(exc)
                break
            raw.extend(line)
            if len(raw) > MAX_RAW:
                failure = f"capture exceeds profile_capture.py limit ({MAX_RAW} bytes)"
                break
            if line.startswith(b"END "):
                match = END_RE.fullmatch(line)
                trailer_seen = bool(match and match.group(1).decode("ascii") == token)
                if not trailer_seen:
                    failure = f"malformed END trailer or wrong token: {line!r}"
                break

        if not trailer_seen and failure is None:
            failure = "report timeout before a valid END trailer"

    except KeyboardInterrupt:
        failure = "operator interrupted capture"
        if request_sent:
            print("Request was already sent; this reservation is consumed. Do not retry its token.", file=sys.stderr)
    except Exception as exc:
        if failure is None:
            failure = str(exc)
    finally:
        try:
            ser.close()
        except Exception:
            pass

    elapsed = time.monotonic() - started_monotonic
    metadata = {
        "captured_utc_start": start_time,
        "captured_utc_end": utc_now(),
        "elapsed_host_seconds": round(elapsed, 6),
        "serial": serial_info,
        "bundle": str(bundle),
        "reservation": str(reservation),
        "session": token,
        "expected_banner": expected_banner.decode("ascii").rstrip("\n"),
        "banner_seen_and_matched": banner_seen,
        "request_hex": request.hex(),
        "request_sent": request_sent,
        "valid_end_trailer_seen": trailer_seen,
        "raw_bytes": len(raw),
        "raw_sha256": sha256(bytes(raw)),
        "status": "captured" if trailer_seen else "incomplete_or_rejected",
        "failure": failure,
    }

    if request_sent:
        # Once the request is sent this is the sole attempt. ingest() always saves
        # attempt.raw first and writes failure.json if decoding/validation fails.
        try:
            result = profile_capture.ingest(bundle, reservation, bytes(raw), log_bytes)
            metadata["ingest"] = "PASS"
            metadata["receipt"] = result
            print("Capture ingested and validated.")
        except Exception as exc:
            metadata["ingest"] = "FAIL"
            metadata["ingest_error"] = str(exc)
            print(f"Capture was preserved, but ingest failed: {exc}", file=sys.stderr)
        write_json_exclusive(reservation / "capture.json", metadata)
        print(f"Attempt evidence: {reservation / 'attempt.raw'}")
        print(f"Capture metadata: {reservation / 'capture.json'}")
        if metadata.get("ingest") != "PASS":
            print("This reservation is consumed. Preserve it; create a NEW reservation for any later attempt.", file=sys.stderr)
            return 2
        return 0

    # No request was sent: do not consume the one-attempt reservation. Preserve
    # the unexpected/partial preflight bytes separately for diagnosis.
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    preflight_path = reservation / f"preflight-{stamp}.raw"
    if raw:
        write_exclusive(preflight_path, bytes(raw))
        metadata["preflight_raw"] = preflight_path.name
    metadata["ingest"] = "NOT_ATTEMPTED"
    write_json_exclusive(reservation / f"preflight-{stamp}.json", metadata)
    print(f"No request sent. Reservation remains unconsumed. Evidence: {reservation}", file=sys.stderr)
    if failure:
        print(f"Reason: {failure}", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="explicit VCP device, e.g. /dev/ttyACM0")
    parser.add_argument("--bundle", required=True, type=Path, help="verified SUMMARY build/1 bundle")
    parser.add_argument("--reservation", required=True, type=Path, help="existing profile_capture.py token directory")
    parser.add_argument("--program-log", required=True, type=Path, help="same programming verification log used to reserve")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent,
                        help="repository root containing profile_capture.py")
    parser.add_argument("--banner-timeout", type=float, default=60.0)
    parser.add_argument("--report-timeout", type=float, default=90.0)
    args = parser.parse_args()
    if args.banner_timeout <= 0 or args.report_timeout <= 0:
        parser.error("timeouts must be positive")
    return capture(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, RuntimeError, PermissionError, FileNotFoundError,
            FileExistsError, json.JSONDecodeError) as exc:
        print(f"capture refused: {exc}", file=sys.stderr)
        raise SystemExit(2)

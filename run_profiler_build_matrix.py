#!/usr/bin/env python3
"""Automate STM32CubeIDE headless builds for mrubyc-profiler configurations.

Build in a temporary copy with local verification of checked-in workload inputs.
"""

from __future__ import annotations

import argparse
import itertools
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

BIT_FIELDS = [
    ("MRBC_ENABLE_OPCODE_COUNTING", "Opcode counting"),
    ("MRBC_ENABLE_OPCODE_CYCLE_PROFILING", "Opcode cycle profiling"),
    ("MRBC_ENABLE_TASK_PROFILING", "Task profiling"),
    ("MRBC_ENABLE_SCHEDULER_PROFILING", "Scheduler profiling"),
    ("MRBC_ENABLE_ALLOC_EVENT_PROFILING", "Allocation event profiling"),
    ("MRBC_ENABLE_MEMORY_REPORT", "Memory reporting"),
    ("MRBC_ENABLE_MEMORY_VALIDATION", "Memory validation"),
]

WRAP_LINE_RE = re.compile(
    r'(?m)^[ \t]*<listOptionValue\b'
    r'(?=[^>]*\bvalue="-Wl,--wrap=mrbc_vm_run")'
    r'[^>]*/>[ \t]*(?:\r?\n)?'
)


def valid_config(bits: str) -> bool:
    # Scheduler profiling currently depends on task profiling.
    # Memory validation currently depends on allocation-event profiling.
    return not (bits[3] == "1" and bits[2] == "0") and not (
        bits[6] == "1" and bits[4] == "0"
    )


def all_valid_configs() -> list[str]:
    return [
        "".join(values)
        for values in itertools.product("01", repeat=7)
        if valid_config("".join(values))
    ]


def set_header_config(original: str, bits: str) -> str:
    updated = original
    for position, (macro, _label) in enumerate(BIT_FIELDS):
        pattern = re.compile(
            rf"(?m)^(\s*#define\s+{re.escape(macro)}\s+)[01](\s*(?://.*)?)$"
        )
        updated, count = pattern.subn(
            lambda match, value=bits[position]: match.group(1) + value + match.group(2),
            updated,
        )
        if count != 1:
            raise RuntimeError(
                f"Expected exactly one '#define {macro} 0|1' in profiler_config.h; found {count}."
            )
    return updated


def discover_headless(explicit: str | None) -> Path:
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_value = os.environ.get("STM32CUBEIDE_HEADLESS")
    if env_value:
        candidates.append(env_value)

    found = shutil.which("headless-build.sh")
    if found:
        candidates.append(found)

    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            return path.resolve()

    # Common Linux ST installation locations.
    for pattern in (
        "/opt/st/stm32cubeide_*/headless-build.sh",
        "/opt/st/STM32CubeIDE_*/headless-build.sh",
        "/opt/ST/STM32CubeIDE_*/headless-build.sh",
    ):
        matches = sorted(Path("/").glob(pattern.lstrip("/")))
        for path in reversed(matches):
            if path.is_file() and os.access(path, os.X_OK):
                return path.resolve()

    raise FileNotFoundError(
        "Could not find STM32CubeIDE headless-build.sh. Pass --headless /full/path/to/headless-build.sh "
        "or set STM32CUBEIDE_HEADLESS."
    )


def project_name_from_dot_project(project_dir: Path) -> str:
    project_file = project_dir / ".project"
    if not project_file.is_file():
        raise FileNotFoundError(f"Missing STM32CubeIDE project file: {project_file}")
    text = project_file.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"<name>\s*(.*?)\s*</name>", text, re.DOTALL)
    if not match:
        raise RuntimeError(f"Could not read project name from {project_file}")
    return match.group(1).strip()


def parse_size(size_output: str) -> tuple[int, int, int] | None:
    for line in size_output.splitlines():
        match = re.match(r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+\d+\s+[0-9a-fA-F]+\s+", line)
        if match:
            return tuple(int(match.group(i)) for i in (1, 2, 3))
    return None


def check_build_copy(project: Path) -> None:
    """Accept only the reviewed, project-relative prebuild for both configurations."""
    if any(p.is_symlink() for p in project.rglob("*")):
        raise ValueError("symlink in build copy")
    configs = ET.parse(project / ".cproject").findall(".//configuration[@artifactExtension]")
    if (sorted(c.get("name", "") for c in configs) != ["Debug", "Release"] or
            any(c.get("prebuildStep") != "make -C ../Core/mrubyc verify" for c in configs)):
        raise ValueError("unexpected prebuild configuration")
    subprocess.run(["make", "-C", "Core/mrubyc", "verify"], cwd=project, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run an STM32CubeIDE headless clean-build matrix for mrubyc-profiler."
    )
    parser.add_argument("--repo", default=".", help="Repository root (default: current directory).")
    parser.add_argument("--project-dir", default="firmware", help="CubeIDE project directory (default: firmware).")
    parser.add_argument("--configuration", default="Release", help="CubeIDE build configuration (default: Release).")
    parser.add_argument("--headless", help="Full path to STM32CubeIDE headless-build.sh (not stm32cubeide GUI executable).")
    parser.add_argument("--configs", help="Comma-separated 7-bit configurations. Default: all 72 valid configurations.")
    parser.add_argument("--limit", type=int, help="Run only the first N configurations (useful for a smoke test).")
    parser.add_argument("--timeout", type=int, default=300, help="Timeout per build in seconds (default: 300).")
    parser.add_argument("--report", help="Text report path (default: profiler_build_matrix_TIMESTAMP.txt).")
    parser.add_argument("--dry-run", action="store_true", help="List configurations and commands without building.")
    parser.add_argument("--save-elf", action="store_true", help="Preserve each successful build ELF in the report log directory.")
    args = parser.parse_args()

    repo = Path(args.repo).expanduser().resolve()
    source = (repo / args.project_dir).resolve()
    with tempfile.TemporaryDirectory(prefix="mrubyc-matrix-") as tmp:
        project = Path(tmp) / "firmware"
        shutil.copytree(source, project, symlinks=True,
                        ignore=shutil.ignore_patterns("Debug", "Release"))
        check_build_copy(project)
        return run_matrix(args, repo, project)


def run_matrix(args, repo: Path, project_dir: Path) -> int:
    config_header = project_dir / "Core" / "mrubyc_src" / "profiler_config.h"
    cproject_file = project_dir / ".cproject"
    elf_file = project_dir / args.configuration / "firmware.elf"

    for required in (config_header, cproject_file):
        if not required.is_file():
            raise FileNotFoundError(f"Required project file not found: {required}")

    project_name = project_name_from_dot_project(project_dir)
    size_tool = shutil.which("arm-none-eabi-size")
    if not size_tool:
        raise FileNotFoundError("arm-none-eabi-size was not found on PATH.")

    headless = discover_headless(args.headless)
    if args.configs:
        configs = [item.strip() for item in args.configs.split(",") if item.strip()]
        for item in configs:
            if not re.fullmatch(r"[01]{7}", item):
                raise ValueError(f"Invalid configuration '{item}'. Expected exactly seven 0/1 digits.")
            if not valid_config(item):
                raise ValueError(f"Configuration {item} violates a dependency: scheduler requires task; validation requires allocation events.")
    else:
        configs = all_valid_configs()

    if args.limit is not None:
        if args.limit < 1:
            raise ValueError("--limit must be at least 1")
        configs = configs[: args.limit]

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = Path(args.report).expanduser().resolve() if args.report else Path(tempfile.mkdtemp(prefix="mrubyc-reports-")) / f"profiler_build_matrix_{timestamp}.txt"
    log_dir = report_path.parent / f"{report_path.stem}_logs"
    if report_path.exists():
        raise FileExistsError(report_path)
    log_dir.mkdir(parents=True, exist_ok=False)
    artifact_dir = log_dir / "artifacts"
    if args.save_elf:
        artifact_dir.mkdir(parents=True, exist_ok=True)

    original_header = config_header.read_text(encoding="utf-8")
    original_cproject = cproject_file.read_text(encoding="utf-8", errors="replace")
    # Keep disk backups as a recovery path if the process is forcibly killed.
    (log_dir / "profiler_config.h.original").write_text(original_header, encoding="utf-8")
    (log_dir / ".cproject.original").write_text(original_cproject, encoding="utf-8")
    wrap_count = len(WRAP_LINE_RE.findall(original_cproject))
    if wrap_count < 1:
        raise RuntimeError(
            "Could not find the -Wl,--wrap=mrbc_vm_run listOptionValue in .cproject. "
            "The script refuses to guess how to edit linker settings."
        )

    report_lines = [
        "MRUBYC-PROFILER STM32CUBEIDE BUILD MATRIX",
        f"Started: {datetime.now().isoformat(timespec='seconds')}",
        f"Repository: {repo}",
        f"CubeIDE project: {project_name}",
        f"Build configuration: {args.configuration}",
        f"Headless builder: {headless}",
        f"Configurations queued: {len(configs)}",
        "Bit order: opcode_count opcode_cycles task scheduler allocation_events memory_report memory_validation",
        "Flash = text + data; Static RAM = data + bss.",
        "Task profiling OFF removes the GNU ld --wrap=mrbc_vm_run option for that build.",
        "",
    ]

    print(f"Project: {project_name}/{args.configuration}")
    print(f"Headless builder: {headless}")
    print(f"Configurations: {len(configs)}")
    print(f"Report: {report_path}")
    print(f"Logs: {log_dir}")

    if args.dry_run:
        for bits in configs:
            print(f"{bits}  task={'ON' if bits[2] == '1' else 'OFF'}  linker_wrap={'ON' if bits[2] == '1' else 'OFF'}")
        report_path.write_text("\n".join(report_lines + ["DRY RUN ONLY", *configs]) + "\n", encoding="utf-8")
        return 0

    # Each configuration gets a fresh headless workspace. This is important:
    # it makes Eclipse re-read .cproject after the linker wrapper option changes.
    results: list[dict[str, object]] = []
    started_all = time.monotonic()

    try:
        for number, bits in enumerate(configs, start=1):
            print(f"[{number:02d}/{len(configs):02d}] Building {bits} ...", flush=True)
            config_header.write_text(set_header_config(original_header, bits), encoding="utf-8")

            # Always derive .cproject from the original so the linker flag is restored
            # for task-enabled builds and removed only for task-disabled builds.
            cproject_text = original_cproject
            if bits[2] == "0":
                cproject_text, removed = WRAP_LINE_RE.subn("", cproject_text)
                if removed != wrap_count:
                    raise RuntimeError(
                        f"Configuration {bits}: expected to remove {wrap_count} linker wrapper entries, removed {removed}."
                    )
            cproject_file.write_text(cproject_text, encoding="utf-8")

            workspace = Path(tempfile.mkdtemp(prefix=f"mrubyc-profiler-{bits}-"))
            command = [
                str(headless), "-configuration", str(workspace / "config"), "-data", str(workspace / "ws"),
                "-import", str(project_dir),
                "-cleanBuild", f"{project_name}/{args.configuration}",
                "-printErrorMarkers",
            ]

            log_path = log_dir / f"{number:02d}_{bits}.log"
            build_start = time.monotonic()
            return_code: int | None = None
            error = ""
            output = ""
            try:
                completed = subprocess.run(
                    command,
                    cwd=project_dir.parent,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    errors="replace",
                    timeout=args.timeout,
                    check=False,
                )
                return_code = completed.returncode
                output = completed.stdout or ""
                if return_code != 0:
                    error = f"headless build exited with status {return_code}"
            except subprocess.TimeoutExpired as exc:
                partial = exc.stdout or ""
                if isinstance(partial, bytes):
                    partial = partial.decode("utf-8", errors="replace")
                output = partial + f"\nTIMEOUT after {args.timeout} seconds\n"
                error = f"build timed out after {args.timeout} seconds"
            except OSError as exc:
                error = f"could not execute headless builder: {exc}"

            elapsed = time.monotonic() - build_start
            shutil.rmtree(workspace, ignore_errors=True)
            log_path.write_text(
                "COMMAND: " + " ".join(command) + "\n\n" + output + ("\nERROR: " + error if error else ""),
                encoding="utf-8",
            )

            artifact_path: Path | None = None
            text_bytes = data_bytes = bss_bytes = flash_bytes = ram_bytes = None
            build_ok = return_code == 0 and not error
            if build_ok:
                if not elf_file.is_file():
                    build_ok = False
                    error = f"build returned success, but ELF was not found: {elf_file}"
                else:
                    size_result = subprocess.run(
                        [size_tool, str(elf_file)],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        errors="replace",
                        check=False,
                    )
                    parsed = parse_size(size_result.stdout)
                    if size_result.returncode != 0 or parsed is None:
                        build_ok = False
                        error = "could not parse arm-none-eabi-size output: " + size_result.stdout.strip()
                    else:
                        text_bytes, data_bytes, bss_bytes = parsed
                        flash_bytes = text_bytes + data_bytes
                        ram_bytes = data_bytes + bss_bytes
                        if args.save_elf:
                            artifact_path = artifact_dir / f"{bits}_firmware.elf"
                            try:
                                shutil.copy2(elf_file, artifact_path)
                            except OSError as exc:
                                build_ok = False
                                error = f"could not preserve ELF artifact: {exc}"

            status = "PASS" if build_ok else "FAIL"
            results.append({
                "config": bits,
                "status": status,
                "text": text_bytes,
                "data": data_bytes,
                "bss": bss_bytes,
                "flash": flash_bytes,
                "ram": ram_bytes,
                "seconds": elapsed,
                "error": error,
                "log": str(log_path),
            })
            size_summary = (
                f"flash={flash_bytes} RAM={ram_bytes}"
                if build_ok else f"error={error}"
            )
            print(f"    {status} ({elapsed:.1f}s) {size_summary}", flush=True)

            report_lines.append(
                f"{bits}  {status}  text={text_bytes}  data={data_bytes}  bss={bss_bytes}  "
                f"flash={flash_bytes}  ram={ram_bytes}  seconds={elapsed:.1f}  log={log_path}"
                + (f"  elf={artifact_path}" if artifact_path else "")
                + (f"  ERROR={error}" if error else "")
            )
            # Keep a partial report available throughout a long matrix run.
            report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    finally:
        # Restore the isolated copy before its final build.
        config_header.write_text(original_header, encoding="utf-8")
        cproject_file.write_text(original_cproject, encoding="utf-8")

    # Rebuild once more with the exact original files restored. Without this,
    # firmware.elf would still correspond to the final matrix configuration.
    restore_ok = False
    restore_summary = "not run"
    restore_workspace = Path(tempfile.mkdtemp(prefix="mrubyc-profiler-restore-"))
    restore_command = [
        str(headless), "-configuration", str(restore_workspace / "config"), "-data", str(restore_workspace / "ws"),
        "-import", str(project_dir),
        "-cleanBuild", f"{project_name}/{args.configuration}",
        "-printErrorMarkers",
    ]
    restore_log = log_dir / "restore_original_configuration.log"
    try:
        restore_result = subprocess.run(
            restore_command,
            cwd=project_dir.parent,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=args.timeout,
            check=False,
        )
        restore_output = restore_result.stdout or ""
        restore_log.write_text(
            "COMMAND: " + " ".join(restore_command) + "\n\n" + restore_output,
            encoding="utf-8",
        )
        if restore_result.returncode == 0 and elf_file.is_file():
            restore_size = subprocess.run(
                [size_tool, str(elf_file)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                check=False,
            )
            parsed_restore = parse_size(restore_size.stdout)
            if restore_size.returncode == 0 and parsed_restore is not None:
                rt, rd, rb = parsed_restore
                restore_ok = True
                restore_summary = (
                    f"PASS text={rt} data={rd} bss={rb} "
                    f"flash={rt + rd} ram={rd + rb}"
                )
            else:
                restore_summary = "FAIL: unable to parse size output"
        else:
            restore_summary = f"FAIL: headless build exit={restore_result.returncode}; see {restore_log}"
    except subprocess.TimeoutExpired:
        restore_summary = f"FAIL: restore build timed out; see {restore_log}"
    except OSError as exc:
        restore_summary = f"FAIL: could not run restore build: {exc}"
    finally:
        shutil.rmtree(restore_workspace, ignore_errors=True)

    elapsed_all = time.monotonic() - started_all
    passed = sum(1 for item in results if item["status"] == "PASS")
    failed = len(results) - passed
    report_lines.extend([
        "",
        "RESTORED ORIGINAL CONFIGURATION BUILD",
        restore_summary,
        "",
        "SUMMARY",
        f"Passed: {passed}",
        f"Failed: {failed}",
        f"Total matrix build time: {elapsed_all:.1f} seconds",
        "Source isolation: only the temporary copy was edited.",
        f"Per-build logs: {log_dir}",
        "",
    ])
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("\n===== MATRIX SUMMARY =====")
    print(f"Passed: {passed} / {len(results)}")
    print(f"Failed: {failed} / {len(results)}")
    print(f"Restored-original build: {restore_summary}")
    print(f"Report: {report_path}")
    print(f"Logs: {log_dir}")
    print("Only the temporary project copy was edited.")
    return 0 if failed == 0 and restore_ok else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrupted. The source project was not edited.", file=sys.stderr)
        raise SystemExit(130)

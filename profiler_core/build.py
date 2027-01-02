import re
import subprocess
import xml.etree.ElementTree as ET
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



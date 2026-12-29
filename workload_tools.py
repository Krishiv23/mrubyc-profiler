"""Select custom legacy tasks without changing any controlled benchmark inputs."""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from firmware_provenance import digest, require, sha

APP = Path(__file__).resolve().parent / "firmware/Core/mrubyc"
VM = APP.parent / "mrubyc_src"
HEADER = APP / "custom_tasks.h"
MAGIC = b"// profiler custom tasks "
RESERVED = re.compile(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", re.I)


def compiler(request=None):
    name = request or os.getenv("MRBC") or "mrbc"
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(f"Cannot find {name}. Use --mrbc PATH or set MRBC.")
    path = Path(found).resolve()
    result = subprocess.run([path, "--version"], capture_output=True, timeout=10)
    version = (result.stdout + result.stderr).decode(errors="replace").strip()
    require(not result.returncode and re.fullmatch(r"mruby 4\.0\.0(?: \([0-9-]+\))?", version),
            f"Need mruby 4.0.0 mrbc, found {version!r}")
    return path, version


def validate(raw):
    """Check the RITE subset consumed by load.c and the stock VM configuration."""
    def take(pos, count):
        require(pos + count <= len(raw), "Truncated RITE")
        return raw[pos:pos + count]

    def number(pos, count=2):
        return int.from_bytes(take(pos, count), "big")

    require(raw[:8] == b"RITE0400" and number(8, 4) == len(raw)
            and raw[12:24] == b"MATZ0000IREP" and raw[28:32] == b"0400"
            and raw[-8:] == b"END\0\0\0\0\x08", "Incompatible RITE0400 bytecode")
    forms = re.findall(r"OP_(\w+)\s*=\s*(0x\w+),\s*//!<\s+([ZBSW]+)",
                       (VM / "opcode.h").read_text(encoding="utf8"))
    ops = {int(code, 16): (name, sum({"Z": 0, "B": 1, "S": 2, "W": 3}[c] for c in form))
           for name, code, form in forms}
    unsupported = set(re.findall(r"case OP_(\w+):\s+op_unsupported",
                                 (VM / "vm.c").read_text(encoding="utf8")))
    pending, pos = 1, 32
    while pending:
        size, local, regs, children, catches, length = struct.unpack(">IHHHHI", take(pos, 16))
        require(0 < local <= regs <= 110 and 0 < length <= 65535, "VM register or instruction limit")
        end = pos + size
        pending += children - 1
        pos += 16
        stop = pos + length
        while pos < stop:
            code = number(pos, 1)
            require(code in ops, f"Unknown opcode {code}")
            name, width = ops[code]
            require(name not in unsupported and not name.startswith("EXT"), f"Unsupported OP_{name}")
            pos += width + 1
        require(pos == stop, "Invalid instruction length")
        pos += 13 * catches
        pools = number(pos)
        pos += 2
        for _ in range(pools):
            kind = number(pos, 1)
            pos += 1
            require(kind in (0, 1, 2, 5), "Unsupported literal, use 32-bit integers")
            pos += number(pos) + 3 if kind in (0, 2) else {1: 4, 5: 8}[kind]
        symbols = number(pos)
        pos += 2
        require(symbols <= 255, "Too many symbols")
        for _ in range(symbols):
            pos += number(pos) + 3
            require(take(pos - 1, 1) == b"\0", "Bad symbol")
        require(pos == end, "Invalid IREP record")
    require(pos == 20 + number(24, 4), "Invalid IREP size")
    if raw[pos:pos+4] == b"LVAR":
        pos += number(pos + 4, 4)
    require(pos == len(raw) - 8, "Unexpected RITE sections")


def generate(tool, name, source):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / name).write_bytes(source)
        run = subprocess.run([tool, "-otask.mrb", name], cwd=folder, capture_output=True, timeout=30)
        require(run.returncode == 0, name + ": " + (run.stderr + run.stdout).decode(errors="replace"))
        raw = (folder / "task.mrb").read_bytes()
        validate(raw)
        return raw


def probe(tool):
    generate(tool, "probe.rb", b"i = 1 + 2\n")


def discover(source):
    paths = sorted((p for p in source.iterdir() if p.suffix.lower() == ".rb"),
                   key=lambda p: p.name.casefold()) if source.is_dir() else [source]
    require(1 <= len(paths) <= 5, "Select 1 to 5 Ruby tasks (MAX_VM_COUNT)")
    seen = set()
    for path in paths:
        require(path.is_file() and not path.is_symlink() and path.suffix == ".rb" and
                re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,14}", path.stem) and
                not RESERVED.fullmatch(path.stem), f"Invalid task file {path}. See HOW_TO_RUN.md")
        require(path.stem.lower() not in seen, f"Duplicate task {path.stem}")
        seen.add(path.stem.lower())
    return paths


def select(source, requested):
    require(not HEADER.is_symlink() and (not HEADER.exists() or HEADER.read_bytes().startswith(MAGIC)),
            f"Refusing to overwrite unrelated file {HEADER}")
    body = []
    if source is None:
        body.append("// Historical five-task configuration")
    else:
        paths = discover(source)
        tool, version = compiler(requested)
        identity = sha(tool)
        entries = []
        metadata = dict(mrbc=version, compiler_sha256=identity, format="RITE0400", tasks=[])
        for path in paths:
            src = path.read_bytes()
            raw = generate(tool, path.name, src)
            symbol = "custom_" + path.stem
            metadata["tasks"].append(dict(file=path.name, source_sha256=digest(src),
                                          symbol=symbol, bytecode_sha256=digest(raw)))
            body.append(f"static const uint8_t {symbol}[] = {{")
            for i in range(0, len(raw), 16):
                body.append("  " + "".join(f"0x{x:02x}," for x in raw[i:i+16]))
            body.append("};")
            entries.append(f'  {{"{path.stem}", {symbol}}},')
        require(sha(tool) == identity, "Compiler changed during generation")
        body.insert(0, "// " + json.dumps(metadata, sort_keys=True))
        body += ["#define PROFILER_CUSTOM 1",
                 "static const struct { const char *name; const uint8_t *code; } profiler_registry[] = {",
                 *entries, "};"]
    payload = ("\n".join(body) + "\n").encode()
    with tempfile.TemporaryDirectory(dir=APP, prefix=".custom-") as tmp:
        staged = Path(tmp) / HEADER.name
        staged.write_bytes(MAGIC + digest(payload).encode() + b"\n" + payload)
        staged.replace(HEADER)
    print(body[0])
    print("Selected", HEADER, "Refresh, clean and rebuild firmware in CubeIDE.")

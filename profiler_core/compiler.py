"""Select custom Ruby tasks without changing any controlled benchmark inputs."""
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from profiler_core.firmware import digest, require, sha, identity as map_id

APP = Path(__file__).resolve().parents[1] / "firmware/Core/mrubyc"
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
    records, names = [], ["main"]
    pending, pos = 1, 32
    while pending:
        size, local, regs, children, catches, length = struct.unpack(">IHHHHI", take(pos, 16))
        require(0 < local <= regs <= 110 and 0 < length <= 65535, "VM register or instruction limit")
        end = pos + size
        pending += children - 1
        pos += 16
        stop = pos + length
        base, offsets, defs = pos, [], {}
        while pos < stop:
            offsets.append(pos - base)
            code = number(pos, 1)
            require(code in ops, f"Unknown opcode {code}")
            name, width = ops[code]
            require(name not in unsupported and not name.startswith("EXT"), f"Unsupported OP_{name}")
            require(pos + width < stop, "Truncated instruction")
            if name == "DEF" and len(offsets) > 1:
                prev = base + offsets[-2]
                if ops[raw[prev]][0] == "METHOD" and raw[prev+1] == raw[pos+1]+1:
                    defs[raw[prev+2]] = raw[pos+2]
            if name in ("TDEF", "SDEF"):
                defs[number(pos+3, 1)] = number(pos+2, 1)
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
        labels = []
        for _ in range(symbols):
            labels.append(take(pos+2, number(pos)).decode("utf8", "replace"))
            pos += number(pos) + 3
            require(take(pos - 1, 1) == b"\0", "Bad symbol")
        require(pos == end and all(k < children and v < symbols for k,v in defs.items()),
                "Invalid IREP record")
        records.append((base, names.pop(), offsets))
        for child in reversed(range(children)):
            names.append(labels[defs[child]] if child in defs else "<body>")
    require(pos == 20 + number(24, 4), "Invalid IREP size")
    if raw[pos:pos+4] == b"LVAR":
        pos += number(pos + 4, 4)
    require(pos == len(raw) - 8, "Unexpected RITE sections")
    return records


def source_map(raw, debug, filename):
    """mrbc 4 packed lines. One filename per compilation, IREPs in preorder."""
    records = validate(raw)
    start = 20 + int.from_bytes(raw[24:28], "big")
    size = int.from_bytes(debug[start+4:start+8], "big")
    require(debug[:8] == raw[:8] and int.from_bytes(debug[8:12], "big") == len(debug)
            and debug[12:start] == raw[12:start] and debug[start:start+4] == b"DBG\0"
            and debug[start+size:] == raw[start:], "Debug/executable RITE mismatch")
    pos = start + 8

    def read(n):
        nonlocal pos
        pos += n
        require(pos <= start + size, "Truncated debug section")
        return int.from_bytes(debug[pos-n:pos], "big")

    name = filename.encode()
    require(read(2) == 1 and read(2) == len(name) and debug[pos:pos+len(name)] == name,
            "Debug file mismatch")
    pos += len(name)

    def packed():
        value = 0
        for shift in range(0, 35, 7):
            byte = read(1)
            value |= (byte & 127) << shift
            if byte < 128 and value <= 0xffffffff:
                return value
        raise ValueError("Invalid packed line")

    result = []
    for base, method, offsets in records:
        length = read(4)
        end = pos - 4 + length
        require(read(2) == 1 and read(4) == 0 and read(2) == 0 and
                read(4) == length - 17 and read(1) == 2, "Unsupported debug record")
        lines = {}
        pc = line = 0
        while pos < end:
            pc += packed()
            line = (line + packed()) & 0xffffffff
            require(pc < int.from_bytes(raw[base-4:base], "big") and line <= 65535 and pc not in lines, "Invalid line change")
            lines[pc] = line
        require(pos == end, "Invalid debug length")
        current = 0
        changes = iter(lines.items())
        change = next(changes, None)
        points = []
        for offset in offsets:
            while change and change[0] <= offset:
                current = change[1]
                change = next(changes, None)
            points.append([offset, current])
        result.append(dict(base=base, method=method, points=points))
    require(pos == start + size, "Extra debug data")
    return result


def generate(tool, name, source, mapped=False):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / name).write_bytes(source)
        run = subprocess.run([tool, "-otask.mrb", name], cwd=folder, capture_output=True, timeout=30)
        require(run.returncode == 0, name + ": " + (run.stderr + run.stdout).decode(errors="replace"))
        raw = (folder / "task.mrb").read_bytes()
        if mapped:
            subprocess.run([tool, "-g", "-odebug.mrb", name], cwd=folder, check=True, timeout=30)
            return raw, source_map(raw, (folder/"debug.mrb").read_bytes(), name)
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


def select(source, requested, mode="legacy", interval=1, capacity=512, output=None):
    require(1 <= interval <= 65535 and 1 <= capacity <= 2048, "Invalid interval or capacity")
    detailed = mode in ("hotspot", "trace")
    require(detailed or (interval == 1 and capacity == 512 and not output),
            "Observation options require HOTSPOT or TRACE")
    require(mode == "hotspot" or interval == 1, "Only HOTSPOT supports --interval")
    require(source or mode == "legacy", "Select Ruby files for a mode")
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
            if detailed:
                raw, locations = generate(tool, path.name, src, True)
            else:
                raw = generate(tool, path.name, src)
            symbol = "custom_" + path.stem
            metadata["tasks"].append(dict(file=path.name, source_sha256=digest(src),
                                          symbol=symbol, bytecode_sha256=digest(raw)))
            if detailed:
                metadata["tasks"][-1]["ireps"] = locations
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
        options = []
        if mode != "legacy":
            options = [f"#define MRBC_PROFILE_MODE {dict(off=0, hotspot=2, trace=3)[mode]}",
                       "#define OBS_CUSTOM 1"]
            from profiler_core.build import BIT_FIELDS
            options.extend(f"#define {key} 0" for key, _ in BIT_FIELDS)
        if detailed:
            output = output or Path("workload.map.json")
            options += [f'#define OBS_ID "{map_id(metadata)}"', f"#define OBS_PERIOD {interval}",
                        f"#define OBS_LIMIT {capacity}"]
            body[0] = "// Map " + map_id(metadata)
            with output.open("x", encoding="utf8") as f:
                json.dump(metadata, f, separators=(",", ":"))
            print("Source map", output)
        body = [body[0], "#ifdef PROFILER_OPTIONS", *options, "#else", *body[1:], "#endif"]
    payload = ("\n".join(body) + "\n").encode()
    with tempfile.TemporaryDirectory(dir=APP, prefix=".custom-") as tmp:
        staged = Path(tmp) / HEADER.name
        staged.write_bytes(MAGIC + digest(payload).encode() + b"\n" + payload)
        staged.replace(HEADER)
    print(body[0])
    print("Selected", HEADER, "Refresh, clean and rebuild firmware in CubeIDE.")

"""Inspect an isolated MVP bundle. No target connection or legacy replay."""
import gzip
import tempfile
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, ".")
import firmware_provenance as fp


def function(asm, name):
    found = re.search(r"^([0-9a-f]+) <" + name + r">:\n(.*?)(?:\n\n|\Z)", asm, re.M | re.S)
    fp.require(found, "missing " + name)
    return found[2]


def inspect(bundle, live=True):
    elf_id = fp.verify(bundle, Path("firmware") if live else None, installed=True)
    m = json.loads((bundle/"manifest.json").read_text())
    o = m["observations"]
    c = m["configuration"]
    spec = c["profile"]
    ins = bundle/"inspection"
    print(bundle, elf_id, spec, m["size_bytes"])
    print(m["snapshot"]["mode"], c["compiler_flags"], "units", len(m["compile"]),
          "runtime", c["runtime_units"], "IDE delta", o["ide_metadata_changes"])
    elf = bundle/"firmware.elf"
    tools = Path(o["tools"]["gcc"]["real"]).parent
    asm = fp.output(tools/"arm-none-eabi-objdump", "-d", elf)
    nm = fp.output(tools/"arm-none-eabi-nm", "-S", "-n", elf)
    fp.require((ins/"symbols.txt").read_text().rstrip() == nm and
               (ins/"linked.asm").read_text().splitlines()[3:] == asm.splitlines()[3:],
               "ELF inspection mismatch")
    fp.require(o["scheduler_calls"] == ["mrbc_vm_run"], "VM route")
    start = function(asm, "start_mrubyc")
    tick = function(asm, "SysTick_Handler")
    fp.require("<mrbc_vm_run>" in function(asm, "mrbc_run") and "<mrbc_tick>" in tick and
               "<HAL_IncTick>" in tick and start.count("<mrbc_create_task>") == 5 and
               "<mrbc_run>" in start and "<mrbc_init>" in start, "application coverage")
    fp.require(not re.search(r"__wrap_mrbc_vm_run|mrbc_(task_profiler|profiler_|opcode_cycle)|"
                             r"benchmark_cycles|opcode_report$|alloc_event_stats|mrbc_opcode_fetch_count",
                             nm, re.M), "legacy instrumentation")
    fp.require("warning:" not in (bundle/"build.log").read_text(), "compiler warnings")
    load_map = (bundle/"firmware.map").read_text().split("Linker script and memory map")[1]
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp)/"flash"
        fp.output(tools/"arm-none-eabi-objcopy", "-O", "binary", elf, binary)
        image = binary.read_bytes()
        print("Load image", len(image), fp.digest(image))
    for name, row in o["ruby"].items():
        sym = row["symbol"]
        h = re.search(r"^([0-9a-f]+) ([0-9a-f]+) [rR] " + sym + r"$", nm, re.M)
        fp.require(h and int(h[2], 16) == row["length"] and sym in load_map, "payload "+sym)
        start_addr = int(h[1],16)
        offset = start_addr - 0x08000000
        raw = image[offset:offset+row["length"]]
        fp.require(fp.digest(raw) == row["sha256"], "ELF payload bytes "+name)
    print("ELF Ruby payloads", len(o["ruby"]), "matched, direct scheduler call, app and tick present")
    if spec["name"] == "OFF":
        for name in ("profiler", "opcode_report", "task_profiler"):
            fp.require(not re.search(r"\s[TtDbBdrR] (?!MRBC_TASK_DEFAULT_(PRIORITY|STATE)\b)", (ins/(name+".nm")).read_text()),
                       "retained code or storage " + name)
        for source in ins.glob("*.i.gz"):
            pp = gzip.decompress(source.read_bytes()).decode()
            pp = re.sub(r"^#.*$", "", pp, flags=re.M)
            fp.require(not re.search(r"->CYCCNT\b|\bprofile_\w+\s*\(|\b(?:old_tail_usable|old_usable|"
                                     r"added_usable|alloc_profile_record_\w+)\b", pp),
                       "OFF preprocessed leftovers "+source.name)
        fp.require(not re.search(r" [TtDdBbRr] (?:profile_|tb_)", nm), "live OFF instrumentation")
        fp.require("profile_" not in load_map.split("OUTPUT(")[0].replace("profile_config","")
                   or not re.search(r"0x[0-9a-f]+ +profile_", load_map), "live profile section")
        if spec["experiment"] == "none":
            fp.require("e000100" not in asm and "experiment_" not in start, "DWT or harness in OFF")
        print("OFF compiled removal passed")
    return m


if __name__ == "__main__":
    for path in sys.argv[1:]:
        inspect(Path(path))

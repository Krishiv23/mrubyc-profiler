"""Offline accounting of the two approved plain images and availability of cost evidence."""
import re

import profile_analysis as stats
import profile_eligibility as gate
import profile_workloads as work
from firmware_provenance import require
import firmware_provenance as fp

PINS = {"off":"696f8e9c6bea631f841ca69e9c9116136934aea1d4b83510f2628224098ee4b8",
        "summary":work.SUMMARY_ELF}
COSTS = {
    "application":("cycles","MISSING_PAIR","Balanced direct mrbc_run PAIR brackets, B service"),
    "hooks":("cycles/event","NO_HOOK_CONTROL","Matched batches with empty bracket and event counts"),
    "reconciliation":("cycles","NO_PHASE_BRACKET","Bracket finish with same memory walks and tasks"),
    "serialization":("cycles","NO_SINK_CONTROL","Same report, bracket formatting with counting sink"),
    "uart":("us","NO_TRANSPORT_CAPTURE","Measure same bytes at transport start and final drain"),
    "host":("ns","NO_HOST_TIMER","Monotonic brackets around same captured input and processing"),
    "dynamic":("bytes","NO_MATCHED_POOL_PEAK","Independent matched allocator high-water observations"),
    "stack":("bytes","NO_STACK_WATERMARK","Independent MSP watermark under equivalent IRQ load"),
}


def duration_example(control, measured):
    require(all(type(x) is int and x>=0 for x in (control,measured)), "invalid durations")
    return dict(origin="synthetic",percent=stats.change(control,measured,"PAIR")["percent"])


def image(bundle,mode):
    require(fp.verify(bundle)==PINS[mode],"wrong plain Release P image")
    m = fp.manifest(bundle)
    elf = bundle/"firmware.elf"
    loads,symbols = work.elf_data(elf)
    sections = {}
    for line in fp.output("readelf","-SW",elf).splitlines():
        match = re.match(r"\s*\[\s*\d+\]\s+(\.\S+)\s+(\S+)\s+\w+\s+\w+\s+(\w+)\s+\w+\s+(\S+)",line)
        if match and "A" in match[4]:
            sections[match[1]] = int(match[3],16)
    data = sections[".data"]
    bss = sections[".bss"]
    reserve = sections["._user_heap_stack"]
    flash = sum(sections.values())-bss-reserve
    ram = data+bss+reserve
    size = m["size_bytes"]
    require([flash,ram,data,bss+reserve]==[size[k] for k in ("flash","static_ram","data","bss")],
            "inconsistent section accounting")
    span = max(a+n for _,_,a,n,_ in loads if n)-min(a for _,_,a,n,_ in loads if n)
    owned = {k:symbols[k][0][1] for k in ("output_line","profile","leased","enabled_trace","profile_pool_bytes")
             if k in symbols}
    return dict(elf_sha256=m["build_id"],elf_file=elf.stat().st_size,sections=sections,
                flash=flash,load_span=span,holes=span-flash,static_ram=ram,data=data,bss=bss,
                minimum_stack=1024,linker_heap=512,reserve_padding=reserve-1536,owned=owned),m


def resources(root=work.TARGET):
    off,a = image(root/"off","off")
    summary,b = image(root/"summary","summary")
    require(a["snapshot"]["original"]==b["snapshot"]["original"] and
            a["observations"]["ruby"]==b["observations"]["ruby"] and
            a["observations"]["tools"]==b["observations"]["tools"] and
            all(a["configuration"][k]==b["configuration"][k] for k in
                ("assertions","runtime_debug","target_flags","ndebug")), "unmatched controls")
    delta = {k:summary[k]-off[k] for k in ("flash","static_ram","data","bss","load_span")}
    delta.update({k:summary["sections"][k]-off["sections"][k] for k in (".text",".rodata")})
    delta["ram_padding"] = delta["static_ram"]-sum(summary["owned"].values())+sum(off["owned"].values())
    control = gate.overhead(root/"pair-off",root/"pair-summary")
    costs = {key:dict(unit=unit,unavailable=reason,required=technique)
             for key,(unit,reason,technique) in COSTS.items()}
    for k in ("flash","static_ram"):
        costs[k] = dict(unit="bytes",delta=delta[k])
    return dict(schema="mrubyc-profiler/resources/1",scope="Release P plain linked images only",
                off=off,summary=summary,delta=delta,paired_controls=control["controls"],
                overhead=costs,physical_qualification="deferred")


def display(data):
    for k in ("flash","static_ram","data","bss","load_span"):
        print(k,data["off"][k],"->",data["summary"][k],"delta",data["delta"][k],"bytes")
    for k,item in data["overhead"].items():
        if "unavailable" in item:
            print(k,"unavailable",item["unavailable"])

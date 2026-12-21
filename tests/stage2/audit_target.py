"""Cross-check a trusted set of isolated captures with binutils and source inventories.
Run at the repo root. This never builds, imports a project or runs firmware.
"""
import json
from pathlib import Path
import re
import sys
import tempfile

from check_image import function, inspect
import firmware_provenance as fp
from firmware_provenance import require, sha, digest, identity, output
from profile_capture import describe


NAMES = ("off", "summary", "repeat-off", "repeat-summary", "Release-C-off", "Release-C-summary",
         "Debug-C-off", "Debug-C-summary", "minimal", "pair-off", "pair-summary", "qualification",
         "Release-legacy", "Debug-legacy", "validation")
XML = ".settings/language.settings.xml"
ABI = ["-mcpu=cortex-m4", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard", "-mthumb"]


def tools(m):
    return {k: v['sha256'] for k,v in m["observations"]["tools"].items()}


def normalized(m, matched=False):
    o=m['observations']
    root=o['command'][o['command'].index('-import')+1]
    require('-T'+root+'/'+o['script'] in m["link"], "unexpected script path")
    link=[x.replace(root+'/', '<copy>/') for x in m['link']]
    rows=m['compile']
    if matched:
        # Preserve experiment flag, tool, runtime, ABI, diagnostics and assertion policy.
        rows=[[x for x in r if not x.startswith(("-DMRBC_PROFILE_MODE=", "-DMRBC_PROFILE_MASK=",
                                                 "-DMRBC_PROFILE_TAG="))] for r in rows]
    return sorted(rows),link


def calls(asm, name):
    return re.findall(r"\b(?:bl|b\.w|blx)\s+\w+ <([\w.]+)>",function(asm,name))


def chain(seq, wanted):
    start=0
    for name in wanted:
        require(name in seq[start:], f"{name} not in order {seq}")
        start=seq.index(name,start)+1


def verify_inspection(bundle,m,asm,nm,image):
    o,c,ss=m["observations"],m["configuration"],m["snapshot"]
    spec=c["profile"]
    exp=spec["experiment"]
    ins=bundle/"inspection"
    require((ins/"symbols.txt").read_text().rstrip()==nm and
            (ins/"linked.asm").read_text().splitlines()[3:]==asm.splitlines()[3:], "code inspection")
    require(sha(ins/"original.xml")==ss["original"][XML] and
            sha(ins/"imported.xml")==o["ide_metadata_changes"].get(XML,ss["inputs"][XML]),"XML identity")
    # Only these provider attributes may vary. Compare every other byte.
    def xml(path):
        cleaned,n=re.subn(rb'(CrossBuiltinSpecsDetector"[^<>]* env-hash=")-?\d+"',rb'\1HASH"',path.read_bytes())
        require(n==2,"XML provider count")
        return cleaned
    require(xml(ins/"original.xml")==xml(ins/"imported.xml"), "unexpected XML drift")
    for p,h in o["generated_make"].items():
        require(sha(ins/p)==h,"make fragment "+p)
    for p in ins.glob("*.ld"):
        require(sha(p)==ss["inputs"][p.name],"linker script")
    for row in m['compile']:
        src,=[x for x in row if x.endswith((".c",".s"))]
        if not src.endswith(".c"):
            continue
        mk=(ins/Path(src[3:]).parent/"subdir.mk").read_text()
        require(src in mk and all(x in mk for x in row if x.startswith(("-O","-D","-mcpu=","-mfpu="))),
                "compiler fragment "+src)
    app=calls(asm,"start_mrubyc")
    tick=calls(asm,"SysTick_Handler")
    sched=calls(asm,"mrbc_run")
    require(app.count("mrbc_create_task")==5 and app[0]=="mrbc_init", "startup")
    require(sched.count("mrbc_vm_run")==1 and o["scheduler_calls"]==["mrbc_vm_run"],"scheduler")
    require(not re.search(r"__wrap_mrbc_vm_run|mrbc_(task_profiler|profiler_|opcode_cycle)|"
                          r"benchmark_cycles|opcode_report$|alloc_event_stats|mrbc_opcode_fetch_count",nm,re.M),
            "legacy collector")
    banner=("BUILD "+spec["recipe_id"]+"\n").encode()
    require(image.count(banner)==int(spec["embedded"]),"embedded load identity")
    sites=["profile_enter","mrbc_vm_run","profile_leave"]
    entry="experiment_run" if exp=="pair" else "mrbc_run"
    if spec["name"]=="OFF":
        require(tick==["mrbc_tick","HAL_IncTick"],"OFF heartbeat")
        require(not any(x.startswith(("profile_","experiment_","tb_")) for x in sched),"OFF scheduler hook")
        require(b"M2 " not in image and b"app.cycles" not in image,"M2 in OFF")
        require(not re.search(r" [BbDd] (?:profile|output_line|profile_pool_bytes)$",nm,re.M),"optional RAM")
        if exp=="none":
            inspect(bundle)
            off_rows=[line for x in ins.glob("profile_*.nm") for line in x.read_text().splitlines() if line]
            require(all(ss["mode"]=="Debug" and re.fullmatch(r"00000000 n wm4\..+",r) for r in off_rows),
                    "OFF module content other than Debug macro sections")
            print("  OFF unlinked Debug macro markers",len(off_rows))
            require(not re.search(r" [Tt] (?:experiment_|HAL_UART_Receive$)",nm,re.M),"OFF handshake")
            tx=[b.split("<",1)[1].split(">",1)[0] for b in asm.split("\n\n")
                if re.search(r"\b(?:bl|b\.w)\s+\w+ <HAL_UART_Transmit>",b)]
            require(tx==["__io_putchar"], "OFF has a non-stdio transmit path")
            print("  HAL_UART_Transmit callers",tx)
            require(app[-1]=="mrbc_run" and b"BUILD p" not in image,"OFF app")
        else:
            require("experiment_off" in app and "experiment_run" in calls(asm,"experiment_off"),"pair control")
            allowed={"tb_lock","tb_unlock","tb_observe","profile_port_send","profile_port_receive",
                     "profile_port_acquire","profile_port_release"}
            require(set(re.findall(r" [Tt] ((?:tb_|profile_)\w+)$",nm,re.M))==allowed,"OFF pair ownership")
    else:
        chain(app,["profile_application_prepare","profile_begin",entry,"profile_finish","profile_emit"])
        chain(sched,sites)
        chain(tick,["profile_heartbeat","mrbc_tick","HAL_IncTick"])
        require("profile_emit" not in sched+tick and "HAL_UART_Transmit" not in sched+tick,"hot output")
        require(b"app.cycles" in image and b"task.calls" in image, "no catalogue")
        require("PRIMASK" in function(asm,"tb_lock") and "cpsid" in function(asm,"tb_lock") and
                "PRIMASK" in function(asm,"tb_unlock") and "dmb" in function(asm,"tb_unlock"),
                "PRIMASK nesting")
        if spec["mask"]==127:
            require(all("<"+s+">" in asm for s in ("profile_commit","profile_walk","profile_request",
                    "profile_transition","profile_idle","profile_failure")), "missing SUMMARY site")
        elif spec["mask"]==3:
            require(not any("<"+s+">" in asm for s in ("profile_commit","profile_walk","profile_request",
                    "profile_transition","profile_idle","profile_failure")), "minimal retained site")
    if exp=="pair":
        require(calls(asm,entry)==["tb_observe","mrbc_run","tb_observe"],"match bracket")
        region=function(asm,entry)
        require(re.search(r"ldr\s+r7, \[r6, #4\]\n.*\bbl\s+[\da-f]+ <mrbc_run>\n.*ldr\s+r3, \[r6, #4\]",region)
                and "0xe0001000" in region and "subs\tr3, r3, r7" in region, "paired counter")
    if spec["embedded"]:
        info=describe(bundle,service="B" if exp=="pair" else "U")
        require(info["expected"]["build"]["elf"]==m["build_id"],"host join")
    print("  recipe",spec["recipe_id"],"embedded",spec["embedded"],"debug",c['runtime_debug'],
          "assert",c['assertions'],"mask",spec["mask"],"experiment",exp,
          "imported XML",sha(ins/"imported.xml"),"make",len(o["generated_make"]))


def audit(bundle, source, workloads):
    label=bundle.name
    elf=bundle/"firmware.elf"
    elf_id=fp.verify(bundle)
    require(fp.verify(bundle,source,True)==elf_id and sha(elf)==elf_id, "build identity")
    m=json.loads((bundle/"manifest.json").read_bytes())
    ss,o,c=m["snapshot"],m["observations"],m["configuration"]
    print("Checking",label,elf_id,flush=True)
    require(ss["mode"]==("Debug" if label.startswith("Debug") else "Release"),"mode")
    require(ss["reference"] is None and o["target"]=="STM32F401xE","target")
    require(not set(o["ide_metadata_changes"])-{XML} and ss["inputs"][XML]==ss["original"][XML],"XML")
    spec=c.get("profile")
    changed={k for k in set(ss["original"])|set(ss["inputs"]) if ss["inputs"].get(k)!=ss["original"].get(k)}
    want=set() if label.endswith("legacy") else {".cproject",fp.VM+"profiler_config.h"}
    if label=="qualification":
        want.add(o["script"])
    require(changed==want,"unplanned input change "+str(changed))
    require(o["collector_sha256"]==sha(Path("firmware_provenance.py")) and
            o["matrix_helper_sha256"]==sha(Path("run_profiler_build_matrix.py")), "collector identity")
    require(o["ruby"]==workloads and len(workloads)==6,"workload drift")
    require(c["target_flags"]==ABI and len(m["compile"])==len(o["objects"])==61,"compiler inventory")
    require(all(o["tools"][x]["observed"] for x in ("gcc","cc1","as","collect2","ld")), "tool observations")
    log=(bundle/"build.log").read_text()
    require("warning:" not in log and "error:" not in log and "Verified reviewed workload inputs" in log,
            "build diagnostics")
    require(("-Wl,--wrap=mrbc_vm_run" in m["link"])==label.endswith("legacy"),"wrapper")
    for r in m["compile"]:
        if any(x.endswith(".c") for x in r):
            require([x for x in r if x.startswith("-O")]==["-O0" if ss["mode"]=="Debug" else "-Os"] and
                    ("-g3" in r)==(ss["mode"]=="Debug") and set(ABI)<=set(r), "effective flags")
    directory=Path(o["tools"]["gcc"]["real"]).parent
    def tool(name,*args):
        return output(directory/("arm-none-eabi-"+name),*args)
    asm=tool("objdump","-d",elf)
    nm=tool("nm","-S","-n",elf)
    require(tool("size","-A",elf).splitlines()[1:]==o["sections"].splitlines()[1:], "section layout")
    require(list(fp.parse_size(tool("size",elf)))==[m["size_bytes"][k] for k in ("text","data","bss")],"sizes")
    load_map=(bundle/"firmware.map").read_text().split("Linker script and memory map")[1]
    with tempfile.TemporaryDirectory() as td:
        binary=Path(td)/"load"
        tool("objcopy","-O","binary",elf,binary)
        image=binary.read_bytes()
    for item in workloads.values():
        symbol=item["symbol"]
        addr,n=re.search(r"^([0-9a-f]+) ([0-9a-f]+) [Rr] "+symbol+r"$",nm,re.M).groups()
        pos=int(addr,16)-0x08000000
        require(int(n,16)==item["length"] and pos>=0 and digest(image[pos:pos+int(n,16)])==item["sha256"]
                and re.search(r"0x"+addr+r"\s+"+symbol+r"\s",load_map),"workload map or bytes "+symbol)
    if spec:
        expect="OFF" if label.endswith("off") else "SUMMARY"
        require(spec["name"]==expect and spec["policy"]==("C" if "-C-" in label else "P") and
                spec["mask"]==(0 if expect=="OFF" else 3 if label=="minimal" else 127),"profile request")
        require(spec["experiment"]==("pair" if label.startswith("pair") else
                "qualification" if label=="qualification" else "none"), "wrong harness")
        verify_inspection(bundle,m,asm,nm,image)
    else:
        require(not c["ndebug"] and c["runtime_debug"] and "profile_begin" not in nm, "legacy policy")
        if label=="validation":
            require(c["bits"]=="0000101" and o["scheduler_calls"]==[] and "mrbc_run" not in calls(asm,"start_mrubyc")
                    and "mrbc_memory_validation_run" in calls(asm,"start_mrubyc"), "validation-only")
        else:
            require(c["bits"]=="1111110" and o["scheduler_calls"]==["__wrap_mrbc_vm_run"] and
                    "__wrap_mrbc_vm_run" in calls(asm,"mrbc_run"),"legacy route")
    sections={name:[int(size),int(addr)] for name,size,addr in re.findall(
        r"^(\.\S+)\s+(\d+)\s+(\d+)$",o["sections"],re.M)}
    static={name:int(n,16) for n,name in re.findall(
        r"^2[\da-f]{7} ([\da-f]+) [bBdD] (profile|profile_pool_bytes|output_line|enabled_trace|leased|trial|"
        r"ceiling|floor_mark|bracket|status)$",nm,re.M)}
    summary=dict(elf=elf_id,load_sha256=digest(image),load_bytes=len(image),map_sha256=sha(bundle/"firmware.map"),
                 manifest=sha(bundle/"manifest.json"),inputs=m["input_sha256"],sizes=m["size_bytes"],sections=sections,
                 allocations=static,policy=c,tool_hashes=tools(m),dependencies=len(o["external_sha256"]),
                 original=identity(ss["original"]),runtime=m["runtime_sha256"])
    print("  load",len(image),digest(image),"map",summary["map_sha256"],"objects",len(o["objects"]),
          "inputs",len(ss["inputs"]),"external",len(o["external_sha256"]),"storage",static)
    return m,summary


def main(root,out):
    actual=fp.tree(Path("firmware"))
    require(set(NAMES)=={p.name for p in root.iterdir() if p.is_dir()}, "unexpected campaign")
    baseline=json.loads(Path("stage0_results/s05_ref01/c/R0-P1/manifest.json").read_bytes())
    workloads=baseline["observations"]["ruby"]
    records,results={},{}
    for label in NAMES:
        records[label],results[label]=audit(root/label,Path("firmware"),workloads)
    cmd=[m["observations"]["command"] for m in records.values()]
    for n in ("-import","-configuration","-data"):
        require(len({a[a.index(n)+1] for a in cmd})==len(cmd),"isolation "+n)
    for name in ("off","summary"):
        left,right=records[name],records["repeat-"+name]
        require(normalized(left)==normalized(right),"commands")
        a,b=left["observations"],right["observations"]
        for key in ("objects","effective_units","generated_make","external_sha256","ruby"):
            require(a[key]==b[key],"repeat "+key)
        require(left["snapshot"]["inputs"]==right["snapshot"]["inputs"],"inputs")
        l,r=results[name],results["repeat-"+name]
        for key in ("elf","map_sha256","load_sha256","sections","sizes","tool_hashes","policy","runtime"):
            require(l[key]==r[key],"repeat "+key)
        for fname in ("firmware.elf","firmware.map","inspection/linked.asm","inspection/symbols.txt"):
            require((root/name/fname).read_bytes()==(root/("repeat-"+name)/fname).read_bytes(),fname)
        print("REPEAT",name,"61/61 identical object digests. Identical ELF, MAP, linked asm, symbols,"
              " load, sections, tools, external dependencies, effective units, inputs, commands and make fragments.")
    for prefix in ("","pair-","Debug-C-","Release-C-"):
        a,b=(records[prefix+n] for n in ("off","summary"))
        require(normalized(a,True)==normalized(b,True),"unmatched compiler/linker commands")
        require(tools(a)==tools(b),"matched tools")
        for k,h in a["observations"]["objects"].items():
            if k.endswith("mrblib.o") or "/bench_" in k:
                if a["snapshot"]["mode"]=="Release":
                    require(b["observations"]["objects"][k]==h,"workload object")
        print("MATCH",prefix or "P","workload bytes, tool identities and matched flags")
    require(fp.tree(Path("firmware"))==actual,"live input change")
    print("PASS",len(records),"isolated, offline + installed + exact live checks, 6 payloads per image")
    fp.dump(out,dict(blueprint=identity(actual),workload=workloads,images=results))


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))

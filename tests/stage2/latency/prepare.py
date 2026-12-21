"""Reconstruct, build or inspect only the two isolated IRQ-response observers.

The copy is a temporary subdirectory of the checkout. Git sees the copied inputs
as untracked. Keep the actual root inventory, patches and overlay hashes as well.
The collector and verifier are the ordinary build/1 implementations.
"""
from pathlib import Path
from contextlib import contextmanager
import difflib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT/"tests/stage2")]
import firmware_provenance as fp
from audit_target import normalized,tools
from check_image import function

APP="Core/mrubyc/"
TICK="Core/Src/stm32f4xx_it.c"
LD="STM32F401RETX_FLASH.ld"
NAMES=("irq-off","irq-summary")


def replace(s,old,new):
    fp.require(s.count(old)==1,"source anchor changed: "+old)
    return s.replace(old,new)


def overlay(copy):
    """Share the MSP guard and build handshake, without modifying their originals."""
    source=copy/(APP+"profile_experiment.c")
    s=source.read_text()
    guard=s[s.index("extern char _estack,"):s.index("bool experiment_setup(void)")]
    s=replace(s,"static enum tb_status status;\n",
              'static enum tb_status status;\n'+guard+'#include "profile_latency.inc"\n')
    s=replace(s,"    uint32_t first = DWT->CYCCNT;\n    int rc = mrbc_run();\n    bracket = DWT->CYCCNT - first;",
                "    int rc = status == TB_OK ? observe_run() : -1;")
    s=replace(s,'(void)result_line("PAIR",token,bracket,(uint32_t)result,status);',
              'if (result_line("PAIR",token,bracket,(uint32_t)result,status)) observe_result(token);')
    source.write_text(s)
    (copy/(APP+"profile_latency.inc")).write_bytes(Path(__file__).with_name("profile_latency.inc").read_bytes())
    tick=copy/TICK
    anchor="  EXPERIMENT_PROBE(SITE_HEARTBEAT"
    tick.write_bytes(replace(tick.read_bytes().decode(),anchor,
                     "  extern void latency_tick(void);\r\n  latency_tick();\r\n"+anchor).encode())
    script=copy/LD
    script.write_bytes(replace(script.read_bytes().decode(),"_Min_Stack_Size = 0x400;",
                               "_Min_Stack_Size = 0x2000;").encode())


@contextmanager
def isolated(out,save):
    base=ROOT/"firmware"
    before=fp.tree(base)
    fp.require(APP+"profile_latency.inc" not in before,"unexpected preinstalled observer")
    with tempfile.TemporaryDirectory(prefix="s2-irq-copy-",dir=ROOT) as temp:
        parent=Path(temp)
        copy=parent/"firmware"
        shutil.copytree(base,copy,ignore=shutil.ignore_patterns("Debug","Release"))
        fp.require(fp.tree(copy)==before,"copy changed")
        shutil.copyfile(ROOT/"run_profiler_build_matrix.py",parent/"run_profiler_build_matrix.py")
        overlay(copy)
        after=fp.tree(copy)
        changes={p for p in before.keys()|after.keys() if before.get(p)!=after.get(p)}
        assert changes=={LD,TICK,APP+"profile_latency.inc",APP+"profile_experiment.c"}
        patch=""
        for p in sorted(changes):
            a=(base/p).read_bytes().decode().splitlines(True) if p in before else []
            b=(copy/p).read_bytes().decode().splitlines(True)
            patch+="".join(difflib.unified_diff(a,b,"a/"+p if a else "/dev/null","b/"+p))
        if save:
            out.mkdir()
            (out/"overlay.patch").write_bytes(patch.encode())
            fp.dump(out/"inputs.json",dict(base=before,observer=after,repository=fp.repository()))
        else:
            recorded=json.loads((out/"inputs.json").read_bytes())
            assert recorded["base"]==before and recorded["observer"]==after
            assert (out/"overlay.patch").read_bytes()==patch.encode()
        try:
            yield copy
        finally:
            assert fp.tree(copy)==after and fp.tree(base)==before
            print("unchanged ordinary and observer trees",fp.identity(before),fp.identity(after))


def audit(copy,out):
    builds=[]
    for name in NAMES:
        path=out/name
        digest=fp.verify(path,copy,True)
        m=json.loads((path/"manifest.json").read_bytes())
        obs=m["observations"]
        assert m["configuration"]["profile"]["experiment"]=="pair"
        assert m["configuration"]["profile"]["name"]==name[4:].upper()
        assert not m["configuration"]["vm_wrapper"] and len(m["compile"])==61
        log=(path/"build.log").read_text()
        assert "warning:" not in log and "error:" not in log
        elf=path/"firmware.elf"
        def tool(key,*args):
            return fp.output(obs["tools"][key]["real"],*args)
        nm=tool("nm","-S","-n",elf)
        asm=tool("objdump","-d",elf)
        assert re.search(r"^0*2000 A _Min_Stack_Size$",nm,re.M)
        assert re.search(r"^20018000 [A-Za-z] _estack$",nm,re.M)
        addr=int(re.search(r"^(\w+) \w+ T TIM2_IRQHandler$",nm,re.M)[1],16)
        vector=copy.parent/(name+".vectors")
        tool("objcopy","-O","binary","-j",".isr_vector",elf,vector)
        assert struct.unpack_from("<I",vector.read_bytes(),4*(16+28))[0]==addr+1
        assert "<latency_tick>" in function(asm,"SysTick_Handler")
        helper=function(asm,"edge_call")
        assert re.search(r"\bblx\s+r\d+\b",helper) and len(re.findall(r"\bldr\S*\s+.*#4\]",helper))>=2
        assert len(re.findall(r"\bbl\s+\w+ <edge_call>",asm))==2
        assert "mrbc_vm_run" in (path/"scheduler.asm").read_text()
        assert "__wrap_mrbc_vm_run" not in nm
        print(name,digest,m["size_bytes"],"vector 44 IRQ handler",hex(addr),"verified")
        print(helper)
        builds.append(m)
    a,b=builds
    assert a["snapshot"]["original"]==b["snapshot"]["original"]
    assert normalized(a,True)==normalized(b,True) and tools(a)==tools(b)
    assert a["observations"]["ruby"]==b["observations"]["ruby"]
    print("PASS matched observer builds. TIM2 response and physical timing unexecuted.")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=3 or sys.argv[1] not in ("capture","verify"):
        raise SystemExit("python3 -B tests/stage2/latency/prepare.py capture|verify DIRECTORY")
    save=sys.argv[1]=="capture"
    out=Path(sys.argv[2]).resolve()
    with isolated(out,save) as copy:
        if save:
            for name in NAMES:
                cmd=[sys.executable,"-B",str(ROOT/"firmware_provenance.py"),"capture",str(out/name),
                     "--profile",name[4:].upper(),"--experiment","pair"]
                print("isolated cwd",copy.parent,"command",cmd,flush=True)
                subprocess.run(cmd,cwd=copy.parent,check=True)
        audit(copy,out)

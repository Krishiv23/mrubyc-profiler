"""Generate test captures in a fresh copy. Synthetic ticks and clock, real interpreter."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import workload_tools as work

PORT = """
#include "profile_experiment.h"
#include <stdio.h>
#include <stdlib.h>
void Error_Handler(void) { abort(); }
static uint32_t now = UINT32_MAX-40000;
static unsigned phase;
extern void mrbc_tick(void);
void simulate(void) {
    now += 200;
    if (++phase == 420) { phase=0; mrbc_tick(); }
}
void idle(void) { now += 84000; mrbc_tick(); }
uint32_t tb_lock(void) { return 0; }
void tb_unlock(uint32_t key) {}
observation tb_observe(void) { now+=10; return (observation){now,PROFILE_HZ,TB_OK}; }
bool profile_port_acquire(void) {return true;}
void profile_port_release(void) {}
bool profile_port_send(void *p,const char *buf,unsigned len) {return fwrite(buf,1,len,stdout)==len;}
void start_mrubyc(void);
int main(void) {start_mrubyc();return 0;}
"""


def generate(folder, mode, capacity=512):
    folder.mkdir()
    app, vm = folder/"mrubyc", folder/"mrubyc_src"
    shutil.copytree(work.APP, app, ignore=shutil.ignore_patterns("custom_tasks.h"))
    shutil.copytree(work.VM, vm)
    work.APP, work.HEADER = app, app/"custom_tasks.h"
    try:
        work.select(ROOT/"workloads/observe", None, mode, 1, capacity, folder/"map.json")
    finally:
        work.APP, work.HEADER = ROOT/"firmware/Core/mrubyc", ROOT/"firmware/Core/mrubyc/custom_tasks.h"
    (folder/"port.c").write_text(PORT)
    for file, old, new in [("vm.c","    uint8_t op = *vm->inst++;",
                            "    extern void simulate(void); simulate();\n    uint8_t op = *vm->inst++;"),
                           ("hal.h","#define mrbc_hal_idle_cpu()    ((void)0)",
                            "void idle(void);\n#define mrbc_hal_idle_cpu() idle()")]:
        path = vm/file
        assert old in path.read_text()
        path.write_text(path.read_text().replace(old,new))
    subprocess.run(["cc","-std=gnu11","-O1","-DMRBC_PROFILE_HOST=1","-I",ROOT/"tests/stage0/host",
                    "-I",app,"-I",vm,folder/"port.c",*app.glob("*.c"),*vm.glob("*.c"),
                    "-Wl,--wrap=mrbc_vm_run","-lm","-o",folder/"native"],check=True)
    data = subprocess.check_output([folder/"native"],timeout=10)
    (folder/"capture.txt").write_bytes(data)
    print(data[:145])
    assert data.startswith(b"OBS1 ") and data.splitlines()[0].endswith(b" 0 0")
    return data


if __name__ == "__main__":
    for kind in ("hotspot","trace"):
        generate(Path(sys.argv[1])/kind,kind)

"""Produce an isolated native emitter fixture with its own identity, never an ARM claim."""
import json
from pathlib import Path
import sys
import subprocess
import shutil

sys.path.insert(0, ".")
import firmware_provenance as fp

app = Path("firmware/Core/mrubyc")
vm = Path("firmware/Core/mrubyc_src")
tests = Path("tests/stage2")


def recipe(debug, *, single=False):
    """The same reviewed settings for native reports and bounded benchmark builds."""
    firmware = fp.tree(Path("firmware"))
    cc = Path(shutil.which("cc")).resolve()
    settings = ["-std=c11", "-O1", "-g", "-Wall", "-Wextra",
                "-D_POSIX_C_SOURCE=200809L", "-DMRBC_PROFILE_HOST=1", "-DMRBC_PROFILE_MODE=1",
                "-DMRBC_PROFILE_MASK=127", "-ffunction-sections", "-fdata-sections",
                "-fsanitize=address,undefined", "-fno-sanitize=alignment", "-fno-sanitize-recover=all",
                "-fno-pie", "-no-pie", "-Wl,--gc-sections", "-Itests/stage0/host", "-I"+str(vm), "-I"+str(app)]
    settings.extend("-D"+name+"=0" for name, _ in fp.BIT_FIELDS)
    settings.extend(["-DMRBC_RUNTIME_DEBUG=1"] if debug else ["-DMRBC_RUNTIME_DEBUG=0", "-DNDEBUG"])
    files = [*vm.glob("*.c"), *[app / f"bench_{name}.c" for name in fp.WORKLOADS], app/"start_mrubyc.c",
             *app.glob("profile_*.c"), tests/"test_report.c", tests/"port.c"]
    files.remove(app/"profile_report.c")  # included by the boundary fixture
    if single:
        runner = Path("tests/stage3/native_once.c")
        files[files.index(tests/"test_report.c")] = runner
    sources = sorted(map(str, files))
    side = dict(firmware=firmware, fixture={str(p):fp.sha(p) for p in
                [tests/"test_report.c", tests/"port.c", tests/"port.h", Path("tests/stage0/host/main.h")]},
                flags=settings, sources=sources, cc=str(cc), compiler=fp.sha(cc),
                version=fp.output(cc,"--version"), ruby=fp.ruby_inputs(Path("firmware"),firmware))
    if single:
        side["fixture"][str(runner)] = fp.sha(runner)
    return side


def build(path, debug, *, single=False):
    path.mkdir()
    side = recipe(debug, single=single)
    cc, settings, sources = side["cc"], side["flags"], side["sources"]
    side["tag"] = "p"+fp.identity(side)
    args = [str(cc), *settings, "-DMRBC_PROFILE_TAG="+side["tag"], *sources, "-lm", "-o", str(path/"emitter")]
    print(args,flush=True)
    subprocess.run(args,check=True)
    side["elf"] = fp.sha(path/"emitter")
    fp.dump(path/"native.json",side)
    if single:
        return
    subprocess.run(["./emitter"],cwd=path,check=True,timeout=30)
    print(path,side["elf"],flush=True)


if __name__ == "__main__":
    directory=Path(sys.argv[1])
    directory.mkdir()
    single = sys.argv[2:] == ["--single"]
    for name in ["P","C"]:
        build(directory/name, name=="C", single=single)

"""Integration checks against a trusted capture. Mutate temporary copies only."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

bundle = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
    copied = Path(tmp)/"moved"
    source = Path(tmp)/"firmware"
    shutil.copytree(bundle, copied)
    shutil.copytree("firmware", source, ignore=shutil.ignore_patterns("Debug", "Release"))

    def check(label, expected, *options):
        cmd = [sys.executable, "-B", "firmware_provenance.py", "verify", str(copied), *options]
        p = subprocess.run(cmd, capture_output=True, text=True)
        print(label, p.returncode, p.stderr.strip() or p.stdout.strip())
        if expected is None:
            p.check_returncode()
        elif p.returncode != 1 or expected not in p.stderr or "Traceback" in p.stderr:
            raise RuntimeError(label)

    check("relocated", None)
    check("live", None, "--installed", "--source", source)
    for file in ("Core/mrubyc_src/vm.c", "Core/mrubyc/bench_method.rb", ".cproject",
                 "Core/mrubyc/bench_method.c", "STM32F401RETX_FLASH.ld"):
        path = source/file
        original = path.read_bytes()
        path.write_bytes(original+b" ")
        check(file, "source snapshot differs", "--source", source)
        path.write_bytes(original)
    (source/"Core/new.h").write_text("/* added */")
    check("new file", "source snapshot differs", "--source", source)
    for file in ("firmware.elf", "firmware.map", "observations.json", "snapshot.json",
                 "objects.list", "manifest.json", "build.log"):
        path = copied/file
        path.rename(copied/"hidden")
        check("missing "+file, "No such file")
        (copied/"hidden").rename(path)
    for file in ("firmware.elf", "firmware.map", "processes.json", "build.log"):
        path = copied/file
        path.write_bytes(path.read_bytes()+b" ")
        check("altered "+file, "manifest or bundle differs")
        shutil.copyfile(bundle/file, path)
    manifest = copied/"manifest.json"
    for field, key in [("configuration","runtime_debug"), ("size_bytes","text"),
                       ("observations","tools"), ("snapshot","inputs"),
                       ("observations","external_sha256"), ("compile",0)]:
        obj = json.loads((bundle/"manifest.json").read_text())
        obj[field][key] = None
        manifest.write_text(json.dumps(obj))
        check("inconsistent "+field+"."+str(key), "manifest or bundle differs")
    manifest.write_text("{")
    check("malformed JSON", "Expecting property name")
    shutil.copyfile(bundle/"manifest.json", manifest)
    check("restored", None)

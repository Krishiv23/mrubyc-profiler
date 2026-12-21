"""Run from project root with a trusted absolute mrbc path and expected digest."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from run_profiler_build_matrix import check_build_copy

compiler, digest = sys.argv[1:]
with tempfile.TemporaryDirectory() as tmp:
    project = Path(tmp) / "firmware"
    shutil.copytree("firmware", project, ignore=shutil.ignore_patterns("Release", "Debug"))
    source = project / "Core/mrubyc"
    out = Path(tmp) / "generated"

    def run(*args, error=None):
        p = subprocess.run(["make", *args], cwd=source, capture_output=True, text=True)
        print(args, p.returncode, p.stdout, p.stderr)
        if (p.returncode != 0) != bool(error) or (error and error not in p.stderr):
            raise RuntimeError(args)

    check_build_copy(project)
    (source / "bench_method.rb").touch()
    run("MRBC=/missing")
    for name in ("bench_method.rb", "bench_control.c", "../mrubyc_src/mrblib.c"):
        path = source / name
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        run("verify", error="digest mismatch")
        path.write_bytes(original)
    (source / "bench_method.c").rename(source / "saved")
    run("verify", error="bench_method.c")
    (source / "saved").rename(source / "bench_method.c")
    generate = ["regenerate", f"OUT={out}", f"MRBC_SHA256={digest}"]
    run(*generate, "MRBC=mrbc", error="absolute")
    run(*generate, "MRBC=/missing", error="executable path")
    run("regenerate", f"MRBC={compiler}", "MRBC_SHA256=bad", error="incorrect")
    run(*generate, f"MRBC={compiler}")
    for src in source.glob("bench_*.c"):
        if src.read_bytes() != (out / src.name).read_bytes():
            raise RuntimeError(src)
        print("identical", src.name)
    run(*generate, f"MRBC={compiler}", error="File exists")
    run("verify")
    xml = project / ".cproject"
    xml.write_text(xml.read_text().replace("../Core/mrubyc", "/incorrect", 1))
    try:
        check_build_copy(project)
    except ValueError as exc:
        if "unexpected prebuild" not in str(exc):
            raise
    else:
        raise RuntimeError("unexpected hook accepted")
    print("PASS")

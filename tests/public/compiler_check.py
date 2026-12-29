"""Run with a real mrbc on PATH or configured via MRBC. Only writes in a temporary copy."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix="compiler test ") as tmp:
    folder = Path(tmp)
    for name in ["profiler.py", "workload_tools.py", "firmware_provenance.py", "run_profiler_build_matrix.py"]:
        shutil.copy2(root / name, folder)
    for name in ["studio/src", "firmware/Core", "workloads/examples"]:
        shutil.copytree(root / name, folder / name)
    header = folder / "firmware/Core/mrubyc/custom_tasks.h"

    def run(arg, success=True):
        p = subprocess.run([sys.executable, folder / "profiler.py", "compile", arg],
                           cwd=folder, timeout=60, capture_output=True)
        assert (p.returncode == 0) == success, p

    run("workloads/examples")
    assert header.read_bytes().count(b"static const uint8_t") == 5
    task = folder / "tasks.rb"
    task.write_text("i = 0\n")
    run(task)
    before = header.read_bytes()
    assert b"custom_tasks[]" in before
    for source in ["if (", "x = 9999999999999", "x = -> { 1 }"]:
        task.write_text(source)
        run(task, False)
        assert before == header.read_bytes()
    run("--restore")
    assert b"PROFILER_CUSTOM" not in header.read_bytes()
    print("Compiler, limits, failed replacement and restoration passed.")

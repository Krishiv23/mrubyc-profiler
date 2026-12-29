"""Portable CubeIDE prebuild. Do not regenerate reviewed inputs."""
from hashlib import sha256
from pathlib import Path

root = Path(__file__).resolve().parent
names = ["bench_" + x for x in ("arithmetic", "control", "method", "preempt", "yield")]
for manifest, inputs in [
    ("workloads.sha256", [n + ext for ext in (".rb", ".c") for n in names] + ["../mrubyc_src/mrblib.c"]),
    ("single.sha256", ["bench_single.rb", "bench_single.c"]),
]:
    actual = "".join(f"{sha256((root / n).read_bytes()).hexdigest()}  {n}\n" for n in inputs)
    if actual.encode() != (root / manifest).read_bytes():
        raise SystemExit("Reviewed workload digest mismatch in " + manifest)
header = root / "custom_tasks.h"
if header.exists():
    line, _, body = header.read_bytes().partition(b"\n")
    if line != b"// profiler custom tasks " + sha256(body).hexdigest().encode():
        raise SystemExit("Custom registry changed. Run profiler.py compile again.")
    print(body.splitlines()[0].decode())
print("Verified reviewed workload inputs")

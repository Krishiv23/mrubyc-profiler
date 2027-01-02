"""Compatibility checks, build joins and a conservative v0 reference adapter."""
import re
import hashlib
from pathlib import Path
from profiler_core.contracts.report import require, rowkey, validate

HEADER = "========== MRUBY/C PROFILER =========="
OFF_LABELS = ["Opcode counting: DISABLED", "Opcode distribution: DISABLED",
              "Opcode cycle profiling: DISABLED"]


def reference_capture(raw):
    """The archived B0/R0 summary dialect only. Caller retains the original bytes."""
    lines = [line.strip() for line in raw.decode("ascii").splitlines() if line.strip()]
    require(lines and len(lines) % 8 == 0, "incomplete legacy report")
    out = []
    for index in range(0, len(lines), 8):
        block = lines[index:index + 8]
        require(block[0] == HEADER and block[-1] == "=" * 40 and block[4:7] == OFF_LABELS,
                "wrong legacy dialect")
        observed = {}
        for line, key, unit in zip(block[1:4], ["System clock", "Total cycles", "Execution time"],
                                   [" Hz", "", " us"]):
            match = re.fullmatch(key + r":\s+([0-9]{1,10})" + unit, line)
            require(match, "legacy label")
            observed[key] = int(match[1])
        hz, cycles, us = observed.values()
        require(hz == 84000000 and 0 < cycles < 2**32 and us == cycles * 1000000 // hz,
                "legacy conversion")
        out.append({"schema": "legacy/summary", "occurrence": len(out) + 1,
                    "labels": observed, "disabled_labels": block[4:7]})
    return {"sha256": hashlib.sha256(raw).hexdigest(), "occurrences": out}


def bundle_ids(path):
    """Extract existing identifiers only after the offline collector check."""
    from profiler_core.firmware import verify, identity, sha, manifest
    path = Path(path)
    verify(path)
    m = manifest(path)
    obs = m["observations"]
    return {"manifest": sha(path / "manifest.json"), "elf": m["build_id"],
            "inputs": m["input_sha256"], "runtime": m["runtime_sha256"],
            "workload": identity({k: v["sha256"] for k, v in obs["ruby"].items()}),
            "tools": identity({k: v["sha256"] for k, v in obs["tools"].items()})}


def compare(a, b, key, verified=False):
    """Gate a single metric. No arithmetic before the gate. Same task slot only."""
    validate(a)
    validate(b)
    reasons = []
    for field in ("catalogue", "target", "clock", "window"):
        if a[field] != b[field]:
            reasons.append(field)
    if a["build"]["workload"] != b["build"]["workload"]:
        reasons.append("workload")
    if a["build"]["scenario"] != b["build"]["scenario"]:
        reasons.append("workload schedule or inputs")
    if a["outcome"] != "normal" or b["outcome"] != "normal":
        reasons.append("workload outcome")
    if "vm" in a["effective"] and "vm" in b["effective"]:
        def completions(x):
            return [(row["subject"], row.get("value"), row["status"]) for row in
                    sorted(x["records"], key=rowkey) if row["id"] == "task.completed"]
        if a["tasks"] != b["tasks"] or completions(a) != completions(b):
            reasons.append("task population or outcomes")
    if a["session"] == b["session"]:
        reasons.append("duplicate")
    if key[1]:
        names = [next((t["key"] for t in x["tasks"] if t["id"] == key[1]), "unknown") for x in (a, b)]
        if names[0] != names[1] or "unknown" in names:
            reasons.append("task identity")
    for x in (a, b):
        row = next((r for r in x["records"] if rowkey(r) == key), None)
        if not row or row["status"] != "measured" or not x["complete"] or x["clock"]["status"] != "ok":
            reasons.append("coverage")
        if x["loss"] or x["loss_overflow"]:
            reasons.append("loss")
    if reasons:
        return "incompatible", sorted(set(reasons))
    if not verified:
        reasons.append("unverified provenance")
    if a["mode"] != b["mode"]:
        reasons.append("mode")
    for field in ("compiled", "effective"):
        if set(a[field]) != set(b[field]):
            reasons.append(field)
    for field in set(a["build"]) | set(b["build"]):
        if a["build"].get(field) != b["build"].get(field):
            reasons.append(field)
    return ("qualified", sorted(reasons)) if reasons else ("direct", [])

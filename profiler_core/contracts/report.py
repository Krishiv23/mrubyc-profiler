"""Structural and semantic checks for the SUMMARY aggregate contract."""
import hashlib
import json
import re
from pathlib import Path

from profiler_core.contracts.catalogue import CAT, DEFAULT_PATH
from profiler_core.contracts.policy import Config, runtime_debug, SUMMARY

STRUCTURE = json.loads(Path(__file__).with_name("session.schema.json").read_text())
VERSION = STRUCTURE["properties"]["schema"]["const"]
CATALOGUE = hashlib.sha256(DEFAULT_PATH.read_bytes()).hexdigest()
BITS = STRUCTURE["$defs"]["mask"]["items"]["enum"]
MAX_JSON = 65536


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def loads(raw):
    require(isinstance(raw, bytes) and len(raw) <= MAX_JSON, "logical size")
    try:
        return validate(json.loads(raw.decode("utf-8"), object_pairs_hook=unique))
    except RecursionError as exc:
        raise ValueError("depth") from exc


def shape(x, spec=STRUCTURE, path="$"):
    """Only the finite keyword set in the checked-in schema. No remote refs."""
    if "$ref" in spec:
        return shape(x, STRUCTURE["$defs"][spec["$ref"].split("/")[-1]], path)
    if "const" in spec:
        require(type(x) is type(spec["const"]) and x == spec["const"], path + " const")
    if "enum" in spec:
        require(type(x) is str and x in spec["enum"], path + " enum")
    t = spec.get("type")
    if not t:
        return
    require(type(x) is {"integer": int, "boolean": bool, "string": str,
                        "object": dict, "array": list}[t], path + " type")
    if t == "string":
        require(len(x) <= spec["maxLength"] and re.fullmatch(spec["pattern"], x), path)
    if t == "integer":
        require(spec["minimum"] <= x <= spec["maximum"], path + " range")
    if t == "object":
        fields = spec.get("properties", {})
        require(len(x) <= spec.get("maxProperties", len(fields)), path + " size")
        require(set(spec.get("required", ())) <= x.keys(), path + " missing field")
        for name, value in x.items():
            if "propertyNames" in spec:
                shape(name, spec["propertyNames"], path)
            rule = fields.get(name, spec["additionalProperties"])
            require(rule, path + " unknown field")
            shape(value, rule, path + "." + name)
    if t == "array":
        require(spec.get("minItems", 0) <= len(x) <= spec["maxItems"], path + " length")
        for i, item in enumerate(x):
            shape(item, spec["items"], path + f"[{i}]")
        if spec.get("uniqueItems"):
            require(len(x) == len(set(x)), path + " duplicate")


def rowkey(row):
    return row["id"], row["subject"], row["point"]


def points(meta):
    if meta["window"] == "snapshot":
        return ("open", "close")
    return ("post",) if meta["window"] == "post" else ("run",)


def required_rows(effective, ids):
    for key, meta in CAT.items():
        if meta["phase"] == "mvp" and meta["cap"] in effective:
            for subject in ids if meta["scope"] == "task" else (0,):
                for point in points(meta):
                    yield key, subject, point


def check_row(r, cfg, ids, data):
    key, sub, point = rowkey(r)
    require(key in CAT, "unknown metric")
    m = CAT[key]
    require(m["unit"] == r["unit"] and point in points(m), "definition mismatch")
    if m["scope"] == "task":
        require(sub in ids, "unregistered subject")
    elif m["scope"] == "session":
        require(sub == 0, "session subject")
    active = m["cap"] in cfg.effective and m["phase"] == "mvp"
    status = r["status"]
    require(active == (status not in {"disabled", "unsupported"}), "capability mismatch")
    valued = status in ("measured", "partial")
    require(("value" in r) == valued and ("reason" in r) == (status != "measured"), "record shape")
    require(all((k in r) == (status == "partial") for k in ("seen", "expected")), "coverage shape")
    if "reason" in r:
        require(r["reason"] != "-" and (r["reason"] != "overflow" or status == "invalid"), "reason")
    if status == "partial":
        require(0 < r["seen"] < r["expected"], "coverage")
    if status == "missing":
        require(not data["complete"], "missing value in complete session")
    if valued:
        require(r["value"] <= m["limit"], "width")
        if m["unit"] == "ppm":
            require(r["value"] <= 1000000, "ratio")
        if m["unit"] == "cycles":
            require(data["clock"]["status"] == "ok", "invalid timebase")
        if m["unit"] == "bytes" and key != "alloc.requested":
            require(r["value"] <= data["target"]["arena"], "arena exceeded")


def ratios(data):
    """Host-only snapshot ratios. Do not manufacture a value from partial operands."""
    if "heap" not in data["effective"]:
        return
    arena = data["target"]["arena"]
    require(type(arena) is int and arena > 0, "arena")
    for point in ("open", "close"):
        values = {r["id"]: r["value"] for r in data["records"]
                  if r.get("point") == point and r.get("status") == "measured" and "value" in r}
        for key in ("heap.pressure", "heap.fragment"):
            row = dict(id=key, point=point, unit="ppm", subject=0)
            if key == "heap.pressure":
                n, d = values.get("heap.occupied"), arena
            else:
                d, largest = values.get("heap.free"), values.get("heap.largest")
                n = None if d is None or largest is None else d - largest
            if n is None:
                row.update(status="unavailable", reason="inputs")
            elif d == 0:
                row.update(status="unavailable", reason="no_free")
            else:
                row.update(status="measured", value=n * 1000000 // d)
            yield row


def check_totals(data, rows, ids):
    def value(key, sub=0, point="run"):
        r = rows.get((key, sub, point))
        return r["value"] if r and r["status"] == "measured" else None

    window = value("app.cycles")
    if window is not None and data["clock"]["service"] == "bounded":
        require(window <= data["clock"]["gap"], "bounded session too long")
    for r in rows.values():
        if r["unit"] == "cycles" and "value" in r and window is not None:
            require(r["value"] <= window, "span exceeds window")
    for i in ids:
        for k in ("ready", "wake", "response"):
            if value(f"task.{k}_max", i) is not None:
                require(value(f"task.{k}_n", i), "maximum without population")
        for count, ceiling in (("wake_n", "ready_n"), ("response_n", "calls"), ("ready_n", "calls")):
            measured, bound = value("task." + count, i), value("task." + ceiling, i)
            if measured is not None and bound is not None and data["window"] == "scheduler-v1":
                require(measured <= bound, "population mismatch")
        for short, long in (("wake_max", "ready_max"), ("ready_max", "ready"),
                            ("response_max", "cycles")):
            a, b = (value("task." + name, i) for name in (short, long))
            if None not in (a, b):
                require(a <= b, "latency exceeds enclosing span")
        late = value("task.late_ticks", i)
        require(late is None or 0 < late < 1 << 31, "wake horizon")
        times = [value("task." + k, i) for k in ("running", "waiting", "suspended", "dormant", "ready")]
        if window is not None:
            require(sum(x for x in times if x is not None) <= window, "state partition")
        n, ok, err = (value("task." + k, i) for k in ("calls", "completed", "exceptions"))
        if data["outcome"] == "normal" and err is not None:
            require(err == 0, "inconsistent terminal outcome")
        if n == 0 and data["window"] == "scheduler-v1":
            require(value("task.cycles", i) in (None, 0), "duration without call")
        if None not in (n, ok, err):
            require(ok + err <= n, "outcome mismatch")
    calls, misses, switches = (value("vm." + k) for k in ("dispatches", "unmatched", "changes"))
    counts = [value("task.calls", i) for i in ids]
    if calls is not None:
        identified = sum(x for x in counts if x is not None)
        require(identified <= calls and (misses is None or identified + misses <= calls),
                "excess calls")
        if None not in counts and misses is not None:
            require(calls == identified + misses, "dispatch mismatch")
    if switches is not None:
        require(calls is not None and switches <= max(0, calls - 1) and misses == 0,
                "owner coverage")
        if None not in counts:
            require(not switches or sum(x > 0 for x in counts) >= 2, "one owner")
    if window is not None:
        # A lower bound even with some missing spans. Never publish as a total.
        known = [value("task.cycles", i) for i in ids] + [value("sched.idle")]
        require(sum(x for x in known if x is not None) <= window, "overlapping VM or idle")
    arena, header = data["target"]["arena"], data["target"]["header"]
    if value("alloc.errors"):
        require(value("alloc.peak") is None, "invalid peak after ledger error")
    for p in ("open", "close"):
        live, used, free, holes, largest = (
            value("heap." + k, 0, p)
            for k in ("live", "occupied", "free", "holes", "largest"))
        if None not in (used, free, holes):
            require(used + free + holes * header == arena, "pool conservation")
        if None not in (live, used):
            require(live + header <= used, "sentinel")
        if None not in (live, value("alloc.peak")):
            require(live <= value("alloc.peak"), "peak")
        if None not in (free, largest):
            require(largest <= free and bool(largest) == bool(free), "free payload")
        if None not in (holes, free):
            require(bool(free) == bool(holes), "free block count")
            if largest is not None:
                require(free <= largest * holes, "largest payload")
        edges = value("heap.edges", 0, p)
        if None not in (edges, holes):
            require(edges <= 2 * holes and bool(edges) == bool(holes), "physical transitions")
    for expected in ratios(data):
        require(rows[rowkey(expected)] == expected, "derived snapshot")


def validate(data):
    shape(data)
    require(data["catalogue"] == CATALOGUE, "catalogue mismatch")
    require(int(data["session"], 16), "session zero")
    b, c, t = data["build"], data["clock"], data["target"]
    require(b["assertions"] != b["ndebug"], "assertions")
    override = None if b["override"] == "auto" else b["override"]
    require(b["diagnostics"] == runtime_debug(override, b["ndebug"], b["external_debug"]), "runtime")
    require(0 < t["header"] < t["arena"] < t["pool"], "pool")
    require(c["hz"] and c["gap"], "clock")
    if c["service"] == "extended" and t["mcu"] == "STM32F401RE":
        require(c["gap"] <= 84000000, "extended service gap")
    if data["complete"] and data["window"] == "scheduler-v1":
        require(data["outcome"] != "unobserved", "missing scheduler outcome")
    require(not data["loss_overflow"] or data["loss"] == 0xffffffff, "loss saturation")
    cfg = Config(data["mode"], frozenset(data["compiled"]), frozenset(data["effective"]))
    require(cfg.effective <= SUMMARY, "later profile")
    ids = [task["id"] for task in data["tasks"]]
    keys = [task["key"] for task in data["tasks"] if task["key"] != "unknown"]
    require(ids == list(range(1, len(ids) + 1)) and len(set(keys)) == len(keys), "identity")
    require(not ids or "vm" in cfg.effective, "task registry disabled")
    rows = {}
    for row in data["records"]:
        require(rowkey(row) not in rows, "duplicate record")
        check_row(row, cfg, ids, data)
        rows[rowkey(row)] = row
    require(set(required_rows(cfg.effective, ids)) <= rows.keys(), "missing required records")
    check_totals(data, rows, ids)
    return data

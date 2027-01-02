"""One bounded ASCII aggregate frame joined to a trusted local capture plan."""
import re
from zlib import crc32
from copy import deepcopy
from profiler_core.contracts.report import BITS, CATALOGUE, VERSION, require, validate, ratios

MAX_FRAME = 36000
MAX_LINE = 160
PLAN_KEYS = ("schema", "session", "catalogue", "build", "target", "clock", "mode",
             "compiled", "effective", "window", "extensions")
ROW = ("id", "subject", "point", "unit", "status", "value", "reason", "seen", "expected")


def plan(obj):
    """Pre-run fields. The host must establish these independently of the frame."""
    out = {k: deepcopy(obj[k]) for k in PLAN_KEYS if k in obj}
    out["clock"].pop("status", None)
    return out


def mask(caps):
    return "%04x" % sum(1 << BITS.index(name) for name in caps)


def policy_line(obj):
    clock, build, target = obj["clock"], obj["build"], obj["target"]
    return " ".join(map(str, (
        "P", obj["mode"], mask(obj["compiled"]), mask(obj["effective"]), obj["window"],
        int(build["diagnostics"]), int(build["assertions"]), clock["hz"], clock["service"],
        clock["gap"], target["pool"], target["arena"], target["header"])))


def encode(obj):
    validate(obj)
    body = [f'M2 {obj["session"]} {CATALOGUE}', policy_line(obj),
            'S {} {} {} {} {}'.format(int(obj["complete"]), obj["outcome"], obj["clock"]["status"],
                                   obj["loss"], int(obj["loss_overflow"]))]
    body += [f'T {x["id"]} {x["key"]}' for x in obj["tasks"]]
    records = [r for r in obj["records"]
               if "heap" not in obj["effective"] or r["unit"] != "ppm"]
    body += ["R " + " ".join(str(r.get(k, "-")) for k in ROW) for r in records]
    data = ("\n".join(body) + "\n").encode("ascii")
    tail = f'END {obj["session"]} {len(records)} {len(data)} {crc32(data):08x}\n'
    result = data + tail.encode("ascii")
    require(len(result) <= MAX_FRAME and all(len(line) <= MAX_LINE for line in result.splitlines(True)),
            "report too long")
    return result


def number(word):
    require(re.fullmatch(r"0|[1-9][0-9]{0,19}", word), "integer")
    return int(word)


def flag(word):
    require(word in ("0", "1"), "flag")
    return word == "1"


def frame(raw):
    """Read wire fields and check framing without binding capture identity."""
    require(type(raw) is bytes and len(raw) <= MAX_FRAME and raw.endswith(b"\n"), "incomplete or oversized")
    lines = raw.splitlines(True)
    require(5 <= len(lines) <= 3 + 8 + 224 + 1, "frame length")
    require(all(len(x) <= MAX_LINE and re.fullmatch(rb"[!-~]+(?: [!-~]+)*\n", x)
                for x in lines), "line format")
    head, policy, status, *rows, trailer = [x[:-1].decode("ascii") for x in lines]
    tag, sid, digest = head.split()
    require(tag == "M2" and digest == CATALOGUE, "version or catalogue")
    end, same, count, length, check = trailer.split()
    body = raw[:-len(lines[-1])]
    require(end == "END" and sid == same and len(body) == number(length), "end or length")
    require(check == "%08x" % crc32(body), "CRC")
    obj = {}
    marker, complete, outcome, clock, loss, overflow = status.split()
    require(marker == "S", "status")
    obj.update(complete=flag(complete), outcome=outcome, loss=number(loss), loss_overflow=flag(overflow),
               records=[], tasks=[])
    obj["clock_status"] = clock
    for line in rows:
        tag, *fields = line.split()
        if tag == "T":
            require(not obj["records"] and len(fields) == 2, "task order")
            obj["tasks"].append({"id": number(fields[0]), "key": fields[1]})
        else:
            require(tag == "R" and len(fields) == len(ROW), "unknown or malformed row")
            record = {}
            for name, token in zip(ROW, fields):
                if token != "-":
                    record[name] = number(token) if name in ("subject", "value", "seen", "expected") else token
            obj["records"].append(record)
    require(number(count) == len(obj["records"]), "record count")
    return sid, policy, obj


def decode(raw, expected, seen):
    sid, policy, fields = frame(raw)
    require(sid not in seen, "duplicate session")
    require(expected.get("session") == sid and expected.get("catalogue") == CATALOGUE
            and expected.get("schema") == VERSION, "capture identity")
    obj = deepcopy(expected)
    try:
        require(policy_line(obj) == policy, "effective policy")
    except (KeyError, TypeError) as exc:
        raise ValueError("plan") from exc
    obj["clock"]["status"] = fields.pop("clock_status")
    obj.update(fields)
    obj["records"].extend(list(ratios(obj)))
    validate(obj)
    seen.add(sid)
    return obj

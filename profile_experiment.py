"""Offline experiment journal. No build, serial, programming or comparison operations."""
import argparse
import base64
import sys
if sys.platform != "win32":
    import fcntl
import json
import os
from pathlib import Path
import re
import tempfile

import firmware_provenance as fp
import profile_capture as capture
from report import loads, require, unique
from studio_bridge import aggregate
from transport import plan

ROOT = Path(__file__).resolve().parent
VERSION = "mrubyc-profiler/experiment/1"
ARMS = ("baseline", "candidate")
TERMINAL = ("failed", "interrupted", "incomplete", "successful")


def read(path):
    require(not path.is_symlink() and path.is_file(), f"missing or unsafe {path}")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def fields(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()), "missing or unknown fields")


def label(value):
    require(type(value) is str and value.strip(), "nonempty string required")


def identifier(value):
    label(value)
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value), "experiment id")


def local(name):
    label(name)
    path = (ROOT / name).resolve()
    require(path.is_relative_to(ROOT) and path.relative_to(ROOT).as_posix() == name,
            "canonical repository-relative path required")
    return path


def binding(origin, source):
    """Derive plan from the existing authority. Re-evaluate on each inspection."""
    require(origin in ("native", "synthetic", "physical", "historical"), "origin")
    if origin == "synthetic":
        fields(source, "fixture")
        path = local(source["fixture"])
        session = loads(path.read_bytes())
        require(session.get("extensions", {}).get("origin") == "synthetic"
                and session["mode"] == "SUMMARY", "synthetic SUMMARY fixture required")
        expected = plan(session)
        info = dict(fixture_sha256=fp.sha(path), load=None, mrbc="not applicable")
    elif origin == "native":
        fields(source, "directory case")
        path = local(source["directory"])
        side = read(path / "native.json")
        require(fp.sha(path / "emitter") == side["elf"] and side["tag"] == "p" + fp.identity(
            {k: v for k, v in side.items() if k not in ("tag", "elf")}), "native identity")
        # Reuse the native oracle's plan builder, including synthetic clock attribution.
        from check_reports import host_plan
        if source["case"] == "benchmark":
            from profile_workloads import binding as benchmark_binding
            return benchmark_binding(path,source,side)
        if source["case"] == "execute":
            require("tests/stage3/native_once.c" in side["fixture"] and
                    all(fp.sha(local(k)) == v for k,v in side["fixture"].items())
                    and fp.sha(Path(side["cc"])) == side["compiler"]
                    and fp.tree(ROOT/"firmware") == side["firmware"]
                    and fp.ruby_inputs(ROOT/"firmware",side["firmware"]) == side["ruby"],
                    "native inputs changed")
            expected = host_plan(path,side,"application","0"*32+"007fB")
            expected.pop("session")
            return dict(source=source, expected=expected, execution="native-once",
                        recipe=side["tag"],load=None,mrbc="unknown")
        commands = dict(line.split() for line in (path / "index.txt").read_text().splitlines())
        case = source["case"]
        require(case in commands and re.fullmatch(r"[a-z0-9_]+", case), "unknown native case")
        cmd = commands[case]
        require(re.fullmatch(r"[0-9a-f]{32}007f[BEU]", cmd), "unsupported native request")
        expected = host_plan(path, side, case, cmd)

        info = dict(request=cmd, recipe=side["tag"], load=None, mrbc="unknown",
                    raw_sha256=fp.sha(path / (case + ".raw")))
    else:
        fields(source, "bundle audit mask service")
        bundle = local(source["bundle"])
        desc = capture.describe(bundle, source["mask"], source["service"])
        expected = desc.pop("expected")
        audit = local(source["audit"])
        row = read(audit)["images"][bundle.name]
        require(all(row[k] == expected["build"][k] for k in ("manifest", "elf"))
                and re.fullmatch("[0-9a-f]{64}", row["load_sha256"]), "load audit mismatch")
        info = dict(ledger=desc, audit_sha256=fp.sha(audit), load=row["load_sha256"],
                    mrbc="see build/1 observations, historical compiler unconfirmed")
    expected.pop("session", None)
    return dict(source=source, expected=expected, **info)


def validate(spec, verify_inputs=True):
    fields(spec, "schema id purpose hypothesis origin workload runs order baseline candidate reproduce")
    require(spec["schema"] == VERSION, "schema")
    identifier(spec["id"])
    for key in ("purpose", "hypothesis", "reproduce"):
        label(spec[key])
    require(spec["origin"] in ("synthetic", "native", "historical", "physical"), "origin")
    require(type(spec["runs"]) is int and 1 <= spec["runs"] <= 10000, "runs per arm")
    require(spec["order"] in ("AB", "BA", "ABBA"), "ordering policy")
    require(spec["order"] != "ABBA" or spec["runs"] % 2 == 0, "unbalanced ABBA")
    work = spec["workload"]
    fields(work, "name parameters sha256")
    label(work["name"])
    require(type(work["parameters"]) is dict, "parameters")
    for key, val in work["parameters"].items():
        label(key)
        require(type(val) in (int, str, bool), "scalar parameter")
    for arm in ARMS:
        ref = spec[arm]
        require(type(ref) is dict and "source" in ref, "build reference")
        if verify_inputs:
            actual = binding(spec["origin"], ref["source"])
            require(fp.identity(ref) == fp.identity(actual), "build identity mismatch")
        require(work["sha256"] == ref["expected"]["build"]["workload"], "workload mismatch")

    if spec["origin"] == "native" and "execution" in spec["baseline"]:
        if spec["baseline"]["execution"] in ("mixed-v1", "environment-v1"):
            from profile_workloads import workload
            require(fp.identity(spec["baseline"]) == fp.identity(spec["candidate"]) and
                    fp.identity(work)==fp.identity(workload(spec["baseline"])),
                    "benchmark workload or arm mismatch")
        else:
            require(spec["candidate"].get("execution")=="native-once" and
                    work["parameters"] == {}, "native pair required")
    elif spec["origin"] == "native":
        require("request" in spec["candidate"], "recorded pair required")
        require(spec["runs"] == 1 and spec["baseline"]["request"][:32] !=
                spec["candidate"]["request"][:32], "native replay needs two distinct recorded tokens")


def reservation(ref, ledger, sid):
    """Bind an existing capture reservation without issuing a token or attesting execution."""
    path = local(ledger)
    require(path.name == sid, "ledger token")
    expected = dict(ref["expected"], session=sid)
    info = dict(ref["ledger"], expected=expected)
    require(fp.identity(read(path / "plan.json")) == fp.identity(info), "ledger plan mismatch")
    cmd = f'{sid}{info["mask"]:04x}{info["service"]}\n'.encode()
    require((path / "request").read_bytes() == cmd, "ledger request mismatch")


def transition(state, event, verify_inputs=True):
    action = event.get("action")
    phase = state["phase"]
    if action == "create":
        fields(event, "action manifest")
        require(phase == "new", "duplicate experiment")
        validate(event["manifest"], verify_inputs)
        state.update(phase="planned", manifest=event["manifest"], attempts=[], completed=0)
        return
    require(phase != "new", "unknown experiment")
    spec = state["manifest"]
    if action == "abandon":
        fields(event,"action session arm reason")
        require(phase == "prepared" and re.fullmatch("[0-9a-f]{32}",event["session"])
                and int(event["session"],16), "invalid abandoned slot")
        order = spec["order"]
        require(event["arm"] == ARMS["AB".index(order[state["completed"] % len(order)])],
                "abandoned arm mismatch")
        label(event["reason"])
        state["attempts"].append(dict(session=event["session"],arm=event["arm"],status="interrupted",
                                      reason=event["reason"],validation="not-admitted",eligibility="blocked"))
        state["phase"] = "paused"
    elif action == "start":
        target = spec["origin"] in ("physical", "historical")
        managed = "capture" in event and not target
        fields(event, ("action session arm ledger evidence" if "evidence" in event else "action session arm ledger") if target else
               "action session arm capture method" if managed else "action session arm")
        require(phase == "prepared", "not prepared")
        sid = event["session"]
        require(type(sid) is str and re.fullmatch("[0-9a-f]{32}", sid) and int(sid, 16), "session")
        order = spec["order"]
        arm = ARMS["AB".index(order[state["completed"] % len(order)])]
        require(event["arm"] == arm, "out of order")
        if target and verify_inputs:
            reservation(spec[arm], event["ledger"], sid)
        if "execution" in spec[arm]:
            require(managed and event["method"]=="native-exec", "managed native only")
        elif spec["origin"] == "native":
            require(sid == spec[arm]["request"][:32], "native request mismatch")
        state["attempts"].append(dict(session=sid, arm=arm, status="active",
                                      validation="pending", eligibility="blocked"))
        if managed:
            require(Path(event["capture"]).name==sid, "capture token")
            if verify_inputs:
                capture.verify_offline(local(event["capture"]),spec[arm],event["method"],state["head"])
            state["attempts"][-1].update(capture=event["capture"],method=event["method"],prior=state["head"])
        if target:
            state["attempts"][-1]["ledger"] = event["ledger"]
            if "evidence" in event:
                proof = event["evidence"]
                fields(proof,"method record raw")
                require(proof["method"] in ("reservation","target-replay"),"target attribution")
                if verify_inputs:
                    directory = local(event["ledger"])
                    require(fp.identity(read(directory/"record.json"))==proof["record"],"record drift")
                    if proof["method"]=="target-replay":
                        require(fp.sha(directory/"attempt.raw")==proof["raw"],"replay drift")
                state["attempts"][-1].update(method=proof["method"], evidence=proof)
        state["phase"] = "active"
    elif action in TERMINAL:
        fields(event, "action session raw sha256 reason")
        require(phase == "active", "no active attempt")
        attempt = state["attempts"][-1]
        require(event["session"] == attempt["session"], "wrong active session")
        raw = base64.b64decode(event["raw"], validate=True)
        require(fp.digest(raw) == event["sha256"], "raw digest")
        if action == "successful":
            require(spec["origin"] in ("native", "synthetic") and event["reason"] == "",
                    "only offline fixture completion supported")
            ref = spec[attempt["arm"]]
            expected = dict(ref["expected"], session=attempt["session"])
            if "capture" in attempt and verify_inputs:
                path = local(attempt["capture"])
                require(read(path/"issued")==dict(active=state["head"]), "issue record")
                receipt = capture.offline_receipt(path,ref,attempt["method"],attempt["prior"],raw)
                require(read(path/"receipt.json")==receipt, "offline receipt mismatch")
            if "execution" in ref:
                raw = raw.removeprefix(("BUILD " + ref["recipe"] + "\n").encode())
            elif spec["origin"] == "native":
                require(fp.digest(raw) == ref["raw_sha256"], "native capture mismatch")
                banner = ("BUILD " + ref["recipe"] + "\n").encode()
                raw = raw.removeprefix(banner)
            session, = aggregate(raw, expected, set(), capture.FROZEN).reports
            require(session["complete"] and session["outcome"] == "normal"
                    and not session["loss"] and not session["loss_overflow"], "unusable result")
            require(not ref.get("request", "").endswith("U") or session["clock"]["status"] != "ok",
                    "unassured timing")
            attempt.update(validation="frame-checked", measurement=fp.identity(session))
            state["completed"] += 1
            state["phase"] = "completed" if state["completed"] == 2 * spec["runs"] else "prepared"
        else:
            label(event["reason"])
            attempt.update(validation="not-admitted")
            state["phase"] = "paused"
        attempt.update(status=action, reason=event["reason"], raw_sha256=event["sha256"])
    else:
        fields(event, "action")
        edges = {"prepare": (("planned",), "prepared"), "resume": (("paused",), "prepared"),
                 "archive": (("completed", "paused"), "archived")}
        require(action in edges and phase in edges[action][0], "invalid transition")
        state["phase"] = edges[action][1]


def finish(session, status, raw, reason=""):
    require(status in TERMINAL and type(raw) is bytes, "attempt outcome")
    return dict(session=session, action=status, raw=base64.b64encode(raw).decode(), sha256=fp.digest(raw), reason=reason)


def record_frame(root, name, session, raw, *, head):
    """Close a known offline attempt. Preserve rejected bytes under the same token."""
    require(type(head) is str and re.fullmatch("[0-9a-f]{64}", head), "active head")
    state = journal(root, name, head=head)
    require(state["phase"] == "active" and state["attempts"][-1]["session"] == session
            and state["manifest"]["origin"] in ("native", "synthetic"), "offline attempt required")
    event = finish(session, "successful", raw)
    try:
        transition(state, event)
    except (ValueError, KeyError, TypeError, IndexError) as error:
        event = finish(session, "failed", raw, "frame rejected: " + str(error))
    return journal(root, name, event, head=head)


def publish(directory, dest, data):
    # Only a complete, synced inode becomes visible under the final name.
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".pending-", delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.link(tmp.name, dest)
    os.unlink(tmp.name)
    os.fsync(directory)


def journal(root, name, event=None, *, head=None, structural=False):
    """Replay one experiment under a store-wide lock. The caller owns the store."""
    identifier(name)
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), "private existing directory required")
    fd = os.open(root, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX if event is not None else fcntl.LOCK_SH)
        # Negative outcomes must remain recordable during a dependency outage.
        # Always check the committed chain, raw digests and internal transitions.
        require(not structural or event is None, "structural mode is read-only")
        negative = structural or event is not None and event.get("action") in ("failed", "incomplete", "interrupted", "abandon")
        state = dict(phase="new", head=None, inputs_checked=not negative)
        paths = sorted(root.glob(name + ".*.json"))
        seen = set()
        for index, path in enumerate(paths):
            require(path.name == f"{name}.{index:08}.json", "journal gap")
            record = read(path)
            fields(record, "previous event sha256")
            payload = dict(previous=state["head"], event=record["event"])
            require(record["previous"] == state["head"] and record["sha256"] == fp.identity(payload),
                    "broken history")
            step = record["event"]
            if step["action"] in ("start","abandon"):
                require(step["session"] not in seen, "duplicate session")
                seen.add(step["session"])
            transition(state, step, verify_inputs=not negative)
            require(state["manifest"]["id"] == name, "wrong experiment")
            state["head"] = record["sha256"]
        require(head is None or head == state["head"], "unexpected journal head")
        if event is not None:
            if event["action"] in ("start","abandon"):
                for path in root.glob("*.*.json"):
                    other = read(path)["event"]
                    require(other.get("session") != event["session"], "duplicate session")
            transition(state, event)
            require(state["manifest"]["id"] == name, "wrong experiment")
            payload = dict(previous=state["head"], event=event)
            state["head"] = fp.identity(payload)
            data = json.dumps(dict(payload, sha256=state["head"]), sort_keys=True,
                              allow_nan=False, indent=2).encode() + b"\n"
            publish(fd, root / f"{name}.{len(paths):08}.json", data)
        require(state["phase"] != "new", "unknown experiment")
        state["pending_files"] = sorted(p.name for p in root.glob(".pending-*"))
        return state
    finally:
        os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("id")
    parser.add_argument("--head")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--append", type=Path, help="one JSON event, otherwise inspect")
    actions.add_argument("--frame", type=Path, help="record offline frame, including rejections")
    parser.add_argument("--session")
    args = parser.parse_args()
    if args.frame:
        result = record_frame(args.store, args.id, args.session, args.frame.read_bytes(), head=args.head)
    else:
        result = journal(args.store, args.id, read(args.append) if args.append else None, head=args.head)
    print(json.dumps(result, sort_keys=True, indent=2))
    if args.frame and result["attempts"][-1]["status"] != "successful":
        raise SystemExit(1)

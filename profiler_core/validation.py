from profiler_core.contracts import studio_bridge


def classify(raw):
    """Dialect triage only. Never authenticate a diagnostic from its prefix."""
    body = raw.partition(b"\n")[2] if raw.startswith(b"BUILD ") else raw
    if raw.startswith(b"BUILD ") and not body:
        return "BUILD_ONLY"
    if body.startswith(b"REJECT "):
        return "REJECT_DEBUG" if body.startswith(b"REJECT DEBUG") else "REJECT"
    if body.startswith(b"OBS2 "):
        return "OBS2"
    if body.startswith(b"PAIR "):
        return "PAIR"
    if body.startswith(b"M2 "):
        return "M2" if b"\nEND " in body else "MISSING_END"
    if body.lstrip().startswith(b"===="):
        studio_bridge.legacy(raw)
        return "LEGACY"
    return "PARTIAL"


def inspect_unbound(raw):
    """Inspect transport evidence without admitting the sender or execution."""
    from profiler_core.contracts import transport

    banner, _, remainder = raw.partition(b"\n")
    body = remainder if raw.startswith(b"BUILD ") else raw
    identity = banner[6:].decode("ascii", "replace")[:80] if raw.startswith(b"BUILD ") else None
    result = dict(origin="unbound M2 import", comparison="PROHIBITED", timing="unknown",
                  build_banner=identity, findings=[])
    kind = classify(raw) if not body.lstrip().startswith(b"====") else "PARTIAL"
    if kind in {"REJECT", "REJECT_DEBUG", "OBS2", "PAIR"}:
        result.update(status="diagnostic", response=body.splitlines()[0].decode("ascii", "replace")[:160])
        why = kind
    elif kind in {"MISSING_END", "BUILD_ONLY", "PARTIAL"}:
        why = "MISSING_END" if kind != "PARTIAL" else "PARTIAL_FRAME"
        result["status"] = "incomplete"
    else:
        try:
            sid, policy, fields = transport.frame(body)
        except ValueError as error:
            result.update(status="invalid", frame_error=str(error))
            why = "CRC" if str(error) == "CRC" else "FRAME_INVALID"
        else:
            result.update(status="limited" if fields["complete"] else "incomplete",
                          session=sid, policy=policy, wire_fields=fields)
            why = "NO_CAPTURE_PLAN"
    action = {
        "NO_CAPTURE_PLAN": "Associate the original capture plan and execution evidence offline.",
        "CRC": "Retain the bytes and inspect the capture link for corruption.",
        "REJECT": "Inspect the declared admission request and original programming record.",
        "REJECT_DEBUG": "Inspect the original debug and admission policy.",
        "OBS2": "Inspect the original diagnostic plan. This is not an M2 measurement.",
        "PAIR": "Inspect the original matched overhead evidence.",
    }.get(why, "Retrieve the complete capture and check its framing.")
    result["findings"].append(dict(code=why, action=action, observed=result.get("frame_error")))
    return result


def timing(session, service, synthetic, reviewed_bound=None):
    """A supplied bound means externally reviewed continuity, never inferred from stamps."""
    clock = session["clock"]
    if service == "U" or clock["status"] != "ok":
        return "invalid"
    if service in ("B","E") and clock["service"] != {"B":"bounded","E":"extended"}[service]:
        return "invalid"
    if synthetic:
        return "limited"
    limit = {"B": 4294967295, "E": 84000000}.get(service)
    if not limit:
        return "invalid"
    if type(reviewed_bound) is not int or not 0 < reviewed_bound <= min(limit, clock["gap"]):
        return "unknown"
    span = next((r.get("value") for r in session["records"] if r["id"]=="app.cycles"
                 and r["status"]=="measured"), None)
    if span is None or (service=="B" and span > reviewed_bound):
        return "invalid"
    return "valid"

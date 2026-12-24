"""Independent stdlib check over published files, without the journal or M2 reader."""
import base64
import hashlib
import json
from pathlib import Path
import sys
import zlib

assert __debug__
root = Path(sys.argv[1])
head = None
events = []
for i, path in enumerate(sorted(root.iterdir())):
    assert path.name == f"repeat.{i:08}.json"
    entry = json.loads(path.read_bytes())
    assert entry["previous"] == head
    head = entry.pop("sha256")
    assert head == hashlib.sha256(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    events.append(entry["event"])
assert [e["action"] for e in events] == [
    "create","prepare","start","incomplete","resume","start","successful","start","successful","archive"]
assert events[0]["manifest"]["origin"] == "synthetic"
for n, i in enumerate([3,6,8],1):
    event = events[i]
    sid = str(n)*32
    assert events[i-1]["session"] == sid == event["session"]
    raw = base64.b64decode(event["raw"], validate=True)
    assert hashlib.sha256(raw).hexdigest() == event["sha256"]
    if n == 1:
        assert raw == b"M2 "
        continue
    body, end = raw.rsplit(b"END ",1)
    token, count, size, crc = end.split()
    assert body.split()[1] == token == sid.encode()
    assert body.count(b"\nR ") == int(count) and len(body) == int(size)
    assert zlib.crc32(body) == int(crc,16)
    assert body.splitlines()[2] == b"S 1 normal ok 0 0"
    if n == 2:
        first = body.splitlines()[1:]
    else:
        assert first == body.splitlines()[1:]
print("PASS 10 events, three tokens, retained cutoff, matching M2 bodies after header, CRCs",head)

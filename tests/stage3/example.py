"""Run from the repository root with PYTHONPATH=. and a fresh output path."""
from pathlib import Path
import sys

import profile_experiment as ex
from transport import encode

FIXTURE = "prototypes/stage1/fixtures/v2/summary.json"


def manifest(name="repeat"):
    ref = ex.binding("synthetic", {"fixture": FIXTURE})
    return dict(schema=ex.VERSION, id=name, purpose="Check repeat capture storage",
                hypothesis="Two re-encodings retain the synthetic task metrics",
                origin="synthetic", workload=dict(name="Stage 1 synthetic scheduler",
                    parameters={"tasks": 2}, sha256=ref["expected"]["build"]["workload"]),
                baseline=ref, candidate=ref, runs=1, order="AB",
                reproduce="PYTHONPATH=. python3 -B tests/stage3/example.py NEW_DIRECTORY")


def frame(sid):
    return encode(dict(ex.loads(Path(FIXTURE).read_bytes()), session=sid))


def run(root):
    root.mkdir(mode=0o700)
    def add(action, **kw):
        return ex.journal(root, "repeat", dict(action=action, **kw))
    add("create", manifest=manifest())
    add("prepare")
    add("start", arm="baseline", session="1"*32)
    ex.journal(root, "repeat", ex.finish("1"*32, "incomplete", b"M2 ", "simulated cutoff"))
    add("resume")
    for arm, digit in zip(ex.ARMS, "23"):
        sid = digit*32
        add("start", arm=arm, session=sid)
        ex.journal(root, "repeat", ex.finish(sid, "successful", frame(sid)))
    print(add("archive")["head"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))

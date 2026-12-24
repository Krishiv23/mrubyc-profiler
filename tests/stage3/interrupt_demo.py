"""Run once against a fresh synthetic prepared store. Exit 77 simulates host loss."""
import os
from pathlib import Path
import sys
from unittest.mock import patch
import profile_pipeline as p

store = Path(sys.argv[1]).resolve()
name = sys.argv[2]
with p.locked(store) as ops:
    state = p.ex.journal(store,name)
    if state["manifest"]["origin"] != "synthetic":
        raise ValueError("synthetic only")
    active = p.begin(store,name,ops,state["head"])
    with patch.object(p,"settle",side_effect=lambda *args: os._exit(77)):
        p.execute(store,name,active)

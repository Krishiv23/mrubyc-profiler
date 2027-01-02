"""The pipe-separated table is normative. Resolve shared policies here."""
from csv import DictReader
from pathlib import Path
from profiler_core.contracts.policy import CAPS

STATES = ("measured", "disabled", "unavailable", "unsupported", "missing", "partial", "invalid")
DEFAULT_PATH = Path(__file__).with_name("catalogue.psv")


def load(path=DEFAULT_PATH):
    table = {}
    with path.open(encoding="utf-8") as data:
        for row in DictReader(data, delimiter="|"):
            key = row["id"]
            if key in table or None in row or not all(row.values()) or row["cap"] not in CAPS:
                raise ValueError(key)
            bits = int(row["bits"])
            if bits not in (32, 64):
                raise ValueError("width")
            row.update(bits=bits, type=f"u{bits}", availability=STATES,
                       overflow="saturate and invalidate", limit=(1 << bits) - 1)
            table[key] = row
    return table


CAT = load()

"""Frozen configuration contract. No firmware configuration is generated here."""
from dataclasses import dataclass

SUMMARY = frozenset("window vm state latency requests heap alloc".split())
DETAIL = frozenset("irq segments opcode_count opcode_time check".split())
MODES = {
    # required and allowed
    "OFF": (frozenset(), frozenset()),
    "SUMMARY": (frozenset({"window", "vm"}), SUMMARY),
    "DIAGNOSTIC": (frozenset({"window"}), SUMMARY | DETAIL),
    "HOTSPOT": (frozenset({"window", "sample"}), frozenset({"window", "sample", "vm"})),
    "TRACE": (frozenset({"window", "trace"}), SUMMARY | {"trace", "irq"}),
}
CAPS = frozenset.union(*(allowed for _, allowed in MODES.values()))
REQUIRES = {"state": "vm", "requests": "state", "latency": "state",
            "alloc": "heap", "check": "alloc", "segments": "state"}


def check_mask(mode, mask):
    if type(mode) is not str or mode not in MODES or type(mask) is not frozenset:
        raise ValueError("mode or immutable capability mask")
    required, allowed = MODES[mode]
    if not required <= mask <= allowed:
        raise ValueError("mode constraints")
    if any(key in mask and parent not in mask for key, parent in REQUIRES.items()):
        raise ValueError("missing dependency")


@dataclass(frozen=True)
class Config:
    mode: str
    compiled: frozenset
    effective: frozenset

    def __post_init__(self):
        check_mask(self.mode, self.compiled)
        check_mask(self.mode, self.effective)
        if not self.effective <= self.compiled:
            raise ValueError("absent from build")

    def admit(self, supported):
        if not self.effective <= supported:
            raise ValueError("port lacks requested capability")
        return self


def legacy_valid(bits):
    """Bits keep their original semantics even when no new profile is selected."""
    return (isinstance(bits, str) and len(bits) == 7 and set(bits) <= set("01")
            and bits[2:4] != "01" and not (bits[6] == "1" and bits[4] == "0"))


def runtime_debug(override, ndebug, external_debug):
    """Presence flags, not numeric contents of legacy macros."""
    if type(ndebug) is not bool or type(external_debug) is not bool:
        raise ValueError("presence flags")
    if override is None:
        return external_debug or not ndebug
    if type(override) is not str or override not in ("0", "1"):
        raise ValueError("expanded runtime token")
    if override == "0" and external_debug:
        raise ValueError("external debug contradicts override")
    return override == "1"

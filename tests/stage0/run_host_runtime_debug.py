"""Run from the repository root with python3 tests/stage0/run_host_runtime_debug.py."""
import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

SRC = Path("firmware/Core/mrubyc_src")
CC = [os.environ.get("CC", "cc"), "-std=c11", "-Itests/stage0/host", f"-I{SRC}"]
PROBE = r"""
#include "mrubyc.h"
#include <assert.h>
#include <stdio.h>
#ifdef MRBC_DEBUG
#define ACTIVE 1
#else
#define ACTIVE 0
#endif
#ifdef NDEBUG
#define NO_ASSERT 1
#else
#define NO_ASSERT 0
#endif
int main(void) {
    int evaluated = 0;
    assert(++evaluated);
    printf("%d %d %d %zu %zu\n", ACTIVE, NO_ASSERT, evaluated,
           sizeof(mrbc_class), sizeof(mrbc_irep));
    return 0;
}
"""


def run(args, source=None, diagnostic=None):
    print("+", shlex.join(map(str, args)), flush=True)
    p = subprocess.run(args, input=source, text=True, capture_output=True)
    if p.stderr:
        print(p.stderr, end="")
    if diagnostic:
        errors = [line for line in p.stderr.splitlines() if "error:" in line]
        if (not p.returncode or len(errors) != 1 or "vm_config.h:" not in errors[0]
                or diagnostic not in errors[0]):
            raise RuntimeError(f"expected only {diagnostic!r}, got exit {p.returncode}")
        print("expected compiler exit", p.returncode)
    else:
        p.check_returncode()
    return p.stdout


def main():
    layouts = {}
    count = 0
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "probe"
        for nd in (0, 1):
            base = CC + (["-DNDEBUG"] if nd else [])
            for flags, enabled in [
                ([], 1 - nd),
                (["-DMRBC_RUNTIME_DEBUG=0"], 0),
                (["-DMRBC_RUNTIME_DEBUG=1"], 1),
                (["-DMRBC_DEBUG="], 1),
                (["-DMRBC_DEBUG=0"], 1),
                (["-DMRBC_DEBUG=1", "-DMRBC_RUNTIME_DEBUG=1"], 1),
            ]:
                cmd = base + flags
                run(cmd + ["-Werror", "-x", "c", "-", "-o", exe], PROBE)
                active, no_assert, evaluated, cls, irep = map(int, run([exe]).split())
                if (active, no_assert, evaluated) != (enabled, nd, 1 - nd):
                    raise RuntimeError("runtime debug or assertion policy mismatch")
                if layouts.setdefault(enabled, (cls, irep)) != (cls, irep):
                    raise RuntimeError("inconsistent layout")
                # Inspect the actual generated Object function table via its consumer.
                text = run(cmd + ["-E", "-P", SRC / "c_object.c"])
                table = re.search(r"method_functions_Object\[\]\s*=\s*\{([^}]*)\}", text)
                if not table or ("c_object_object_id," in table[1]) != enabled:
                    raise RuntimeError("generated Object table mismatch")
                print(f"PASS NDEBUG={nd} {flags} debug={active} assert={evaluated} "
                      f"class={cls} irep={irep} object_id={enabled}")
                count += 1

            invalid = "MRBC_RUNTIME_DEBUG must be 0 or 1"
            conflict = "MRBC_RUNTIME_DEBUG=0 conflicts with defined MRBC_DEBUG"
            cases = [([f"-DMRBC_RUNTIME_DEBUG={v}"], invalid)
                     for v in ("2", "-1", "42", "", "off", "true", "01", "1U")]
            cases += [(["-DMRBC_RUNTIME_DEBUG=0", f"-DMRBC_DEBUG={v}"], conflict)
                      for v in ("", "0", "1")]
            cases += [([f"-DMRBC_RUNTIME_DEBUG={v}"], "mrbc_runtime_debug_must_be_one_token")
                      for v in ("foo && bar", "foo && bar || baz")]
            for flags, message in cases:
                run(base + flags + ["-fsyntax-only", "-x", "c", "-"],
                    '#include "vm_config.h"\n', message)
                print(f"PASS NDEBUG={nd} {flags} rejected")
                count += 1
    if not all(on > off for on, off in zip(layouts[1], layouts[0])):
        raise RuntimeError(f"expected debug class and IREP growth, got {layouts}")
    print(f"PASS {count} configurations, layout comparison passed")


if __name__ == "__main__":
    main()

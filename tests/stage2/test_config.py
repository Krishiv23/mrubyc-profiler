"""Cross-check production C admission against the accepted policy and matrix."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path[:0] = ['.', 'prototypes/stage1']
import firmware_provenance as fp
from policy import Config
from report import BITS

DISABLE = ["-D"+k+"=0" for k, _ in fp.BIT_FIELDS]
PROBE = '''#include "profile_hooks.h"
#include "vm_config.h"
#ifdef MRBC_DEBUG
#define RUNTIME 1
#else
#define RUNTIME 0
#endif
#ifdef NDEBUG
#define CHECKS 0
#else
#define CHECKS 1
#endif
'''


class Admission(unittest.TestCase):
    def compile(self, flags, code='', error=None, execute=False):
        with tempfile.TemporaryDirectory() as out:
            exe = Path(out)/"probe"
            cmd = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Ifirmware/Core/mrubyc",
                   "-Ifirmware/Core/mrubyc_src", *flags, "-x", "c", "-", "-o", str(exe)]
            if not execute:
                cmd.append("-c")
            p = subprocess.run(cmd, text=True, input=PROBE+code, capture_output=True)
            if error:
                self.assertNotEqual(p.returncode, 0, flags)
                self.assertIn(error, p.stderr)
            else:
                self.assertEqual(p.returncode, 0, (flags, p.stderr))
                if execute:
                    subprocess.run([exe], check=True)

    def test_all_masks(self):
        accepted = []
        for mask in range(128):
            caps = frozenset(k for i, k in enumerate(BITS) if mask & 1 << i)
            try:
                Config("SUMMARY", caps, caps)
            except ValueError:
                error = "invalid SUMMARY mask"
                with self.assertRaises(ValueError):
                    fp.profile_recipe("SUMMARY", mask, "C", "none")
            else:
                error = None
                accepted.append(fp.profile_recipe("SUMMARY", mask, "P", "none")["mask"])
            self.compile([*DISABLE, "-DMRBC_PROFILE_MODE=1", f"-DMRBC_PROFILE_MASK={mask}"],
                         error=error)
        self.assertEqual(len(accepted), 15)

    def test_conflicts(self):
        self.compile(["-DMRBC_PROFILE_MODE=0"], error="disabled legacy producers")
        for option, error in [("MODE=2", "unsupported profile"), ("MODE=oops", "oops"),
                              ("MASK=3", "requires SUMMARY"), ("MASK=oops", "oops")]:
            self.compile([*DISABLE, "-DMRBC_PROFILE_"+option], error=error)
        self.compile([*DISABLE, "-DMRBC_PROFILE_MODE=1", "-DMRBC_USE_ALLOC_PROF"],
                     error="disabled legacy producers")
        self.compile([*DISABLE, "-DMRBC_PROFILE_MODE=1", "-DMRBC_PROFILE_MASK=4294967299ULL"],
                     error="invalid SUMMARY mask")
        for arg in ["R0-P", "R0-C"]:
            with self.assertRaises(ValueError):
                fp.collect(None, "Release", None, reference=arg, profile={})

    def test_no_evaluation_and_independent_policies(self):
        for debug in range(2):
            for check in range(2):
                for mode in range(2):
                    flags = [*DISABLE, f"-DMRBC_PROFILE_MODE={mode}", f"-DMRBC_RUNTIME_DEBUG={debug}"]
                    if not check:
                        flags.append("-DNDEBUG")
                    if mode:
                        flags.append("-DMRBC_PROFILE_MASK=3")
                    code = f'_Static_assert(RUNTIME=={debug} && CHECKS=={check}, "policy");\n'
                    code += "int main(void){ int i=0;"
                    if mode == 0:
                        code += "PROFILE_HOOK(missing, ++i);"
                    code += "PROFILE_STATE_HOOK(missing, ++i); PROFILE_ALLOC_HOOK(missing, ++i); return i;}"
                    self.compile(flags, code, execute=True)

    def test_legacy(self):
        bits = '1111110'
        self.compile([], '_Static_assert(MRBC_PROFILE_MODE==PROFILE_LEGACY,"legacy");\n' +
                     ''.join(f'_Static_assert({k}=={v},"legacy bit");\n'
                             for (k,_),v in zip(fp.BIT_FIELDS, bits)))
        fp.set_header_config(Path("firmware/Core/mrubyc_src/profiler_config.h").read_text(), '0000000')

if __name__ == '__main__':
    unittest.main(verbosity=2)

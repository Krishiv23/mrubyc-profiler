import unittest
from firmware_provenance import check_routing

ON, OFF = "1111110", "1100110"
WRAP = ["-Wl,--wrap=mrbc_vm_run"]
DIRECT = "08000100 <mrbc_run>:\n 8000100: f000 b000 bl 8000104 <mrbc_vm_run>"
WRAPPED = DIRECT.replace("<mrbc_vm_run>", "<__wrap_mrbc_vm_run>")


class RoutingTests(unittest.TestCase):
    def test_enabled(self):
        self.assertEqual(check_routing(ON, WRAP, WRAPPED), ["__wrap_mrbc_vm_run"])

    def test_disabled(self):
        self.assertEqual(check_routing(OFF, [], DIRECT), ["mrbc_vm_run"])

    def test_mismatch(self):
        for args in [(ON, [], DIRECT), (ON, WRAP, DIRECT), (OFF, WRAP, WRAPPED),
                     (OFF, [], WRAPPED), (ON, WRAP, DIRECT + "\n" + WRAPPED),
                     (ON, WRAP, "08000000 <__wrap_mrbc_vm_run>:"), (OFF, [], "")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                check_routing(*args)

    def test_validation_only(self):
        self.assertEqual(check_routing("0000101", [], ""), [])

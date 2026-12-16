import unittest
from deploy.power_test import compare, measure

BOOT = "[    0.000000] pi kernel: Linux\n"


class PowerTests(unittest.TestCase):
    def test_long_cable(self):
        log = BOOT
        for a, b in [(13.520181, 17.690055), (26.000181, 32.250208), (34.320099, 44.730154)]:
            log += f"[ {a}] kernel: Undervoltage detected!\n[ {b}] kernel: Voltage normalised\n"
        self.assertEqual(measure(log, 300), dict(boot_events=3, boot_seconds=20.83,
                                                later_events=0, open_event=False))

    def test_boundary_and_pending(self):
        result = measure(BOOT + "[179.0] Undervoltage detected!\n[182.0] Voltage normalised\n"
                         "[190.0] Undervoltage detected!", 300)
        self.assertEqual(result, dict(boot_events=1, boot_seconds=1, later_events=1, open_event=True))

    def test_clean_and_incomplete(self):
        self.assertEqual(measure(BOOT, 300)["boot_events"], 0)
        for log, uptime in [(BOOT, 12), ("", 300), (BOOT + "[12.0] Voltage normalised", 300)]:
            with self.assertRaises(ValueError):
                measure(log, uptime)

    def test_compare(self):
        old = dict(boot="a", limit=800000, boot_seconds=20.83)
        with self.assertRaises(ValueError):
            compare(old, old)
        self.assertEqual(compare(old, dict(old, boot="b", boot_seconds=0)), -20.83)

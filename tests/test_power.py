from unittest.mock import patch
from deploy.power_test import read_boot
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

    @patch("deploy.power_test.subprocess.check_output")
    def test_late_journal_uses_kernel_ring(self, run):
        run.side_effect = ["[8.0] Linux", BOOT + "[14.0] Undervoltage detected!\n[17.0] Voltage normalised"]
        data = read_boot(300)
        self.assertEqual(data["source"], "dmesg")
        self.assertEqual(data["boot_seconds"], 3)

    @patch("deploy.power_test.subprocess.check_output")
    def test_no_false_zero(self, run):
        run.side_effect = ["", "[9.0] Linux"]
        with self.assertRaisesRegex(ValueError, "Keine Messung"):
            read_boot(300)

    def test_comma(self):
        data = measure(" [ 0,001] Linux\n [ 8,25] Undervoltage detected!", 200)
        self.assertEqual(data["boot_seconds"], 171.75)

    @patch("deploy.power_test.subprocess.check_output")
    def test_partial_event_uses_kernel_ring(self, run):
        partial = BOOT + "[14.0] Voltage normalised"
        run.side_effect = [partial, BOOT + "[9.0] Undervoltage detected!\n[14.0] Voltage normalised"]
        data = read_boot(300)
        self.assertEqual((data["source"], data["boot_seconds"]), ("dmesg", 5))
        run.side_effect = [partial, partial]
        with self.assertRaisesRegex(ValueError, "Keine Messung"):
            read_boot(300)

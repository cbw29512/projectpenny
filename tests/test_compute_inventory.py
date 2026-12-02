"""Verify inventory units and unknown measurements without real hardware."""
import unittest
from penny.progress.compute_inventory import parse_meminfo


class InventoryTests(unittest.TestCase):
    def test_bytes_and_unknown(self):
        result=parse_meminfo("MemTotal: 32768 kB\nMemAvailable: 16384 kB\n")
        self.assertEqual(result["memory_total_bytes"],33554432)
        self.assertEqual(result["memory_available_bytes"],16777216)
        self.assertIsNone(result["swap_total_bytes"])

    def test_invalid_measurements(self):
        for raw in ("MemTotal: 1 kB\nMemAvailable: 2 kB",
                    "MemTotal: 1 kB\nMemTotal: 2 kB",
                    "SwapTotal: 1 kB\nSwapFree: 2 kB",
                    "x"*65537):
            with self.assertRaises(ValueError):
                parse_meminfo(raw)

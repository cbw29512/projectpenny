"""Verify resource guards without requiring Apple Silicon in CI."""
from unittest import TestCase
from scripts.mlx_resident_monitor import parse_memory,guard


class MLXResidentGuardTests(TestCase):
    def test_observed_memory_and_swap(self):
        base=parse_memory("System-wide memory free percentage: 53%",
                          "total = 2048.00M used = 32.00M free = 2016.00M")
        self.assertEqual(base,{"free_percent":53,"swap_used_bytes":32*1024**2})
        guard(base,base)
        with self.assertRaises(ValueError):
            guard({**base,"free_percent":9},base)
        with self.assertRaises(ValueError):
            guard({**base,"swap_used_bytes":base["swap_used_bytes"]+1024**3+1},base)
        with self.assertRaises(ValueError):
            parse_memory("unknown","unknown")


class MLXPrecisionTests(TestCase):
    def test_exact_explicit_precision(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts.mlx_reference_models import MODELS,pinned_snapshot
        with TemporaryDirectory() as tmp:
            for precision,(name,revision) in MODELS.items():
                path=Path(tmp)/("models--"+name.replace("/","--"))/"snapshots"/revision
                path.mkdir(parents=True)
                self.assertEqual(pinned_snapshot(path,precision),(path.resolve(),name,revision))
                with self.assertRaises(ValueError):
                    pinned_snapshot(path,"q6" if precision=="q8" else "q8")
            with self.assertRaises(ValueError):
                pinned_snapshot(path,"q4")

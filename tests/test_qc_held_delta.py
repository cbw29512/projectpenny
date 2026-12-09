"""Offline exact predecessor and rollback regressions."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from qc_held_delta import blob, checked_delta, apply_delta, read_file


class HeldDeltaTests(unittest.TestCase):
    def test_only_exact_predecessor_or_candidate(self):
        old = {"a": b"old", "b": b"same", "c": b"old c"}
        new = {"a": b"new", "b": b"same", "c": b"new c"}
        before = {k: blob(v) for k, v in old.items()}
        after = {k: blob(v) for k, v in new.items()}
        self.assertEqual(checked_delta(old, new, before, after), {"a": b"new", "c": b"new c"})
        self.assertEqual(checked_delta(new, new, before, after), {})
        for installed in ({"a": b"new", "b": b"same", "c": b"old c"}, {"a": b"foreign"}):
            with self.assertRaises(ValueError):
                checked_delta(installed, new, before, after)
        with self.assertRaises(ValueError):
            checked_delta(old, old, before, after)

    def test_validation_failure_restores_both_files(self):
        with TemporaryDirectory() as folder:
            a, b = Path(folder)/"a", Path(folder)/"b"
            a.write_bytes(b"before a")
            b.write_bytes(b"before b")
            def fail():
                self.assertEqual(a.read_bytes(), b"after a")
                raise ValueError("fixture verification failure")
            with self.assertRaises(ValueError):
                apply_delta({a: b"after a", b: b"after b"},
                            {a: b"before a", b: b"before b"}, verify=fail)
            self.assertEqual(a.read_bytes(), b"before a")
            self.assertEqual(b.read_bytes(), b"before b")

    def test_symlink_is_refused(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"source"
            path.write_bytes(b"secret")
            link = Path(folder)/"link"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                read_file(link)

"""Offline exact-byte installation and rollback tests, no live services."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("bound_install_files",
    Path(__file__).resolve().parents[1] / "scripts/bound_install_files.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class BoundInstallFilesTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.live, self.bundle, self.backup = [root / p for p in ("live","bundle","backup")]
        for p in (self.live, self.bundle, self.backup):
            p.mkdir()
        self.rows = []
        for name, old, new in (("a.py", b"x=1\n", b"x=2\n"), ("b.py", None, b"y=3\n")):
            if old is not None:
                (self.live / name).write_bytes(old)
            (self.bundle / name).write_bytes(new)
            self.rows.append({"path":name,"before_sha256":M.digest(old),"after_sha256":M.digest(new)})

    def plan(self):
        return M.plan_files(self.live, self.bundle, self.rows)

    def test_exact_install_and_restore_preserves_unrelated(self):
        other = self.live / "keep.txt"
        other.write_text("keep")
        changed = M.install_files(self.live, self.plan(), self.backup)
        self.assertEqual((self.live / "a.py").read_bytes(), b"x=2\n")
        self.assertEqual((self.live / "b.py").read_bytes(), b"y=3\n")
        self.assertEqual((self.backup / "original/a.py").read_bytes(), b"x=1\n")
        self.assertEqual(other.read_text(), "keep")
        M.restore_files(self.live, changed)
        self.assertEqual((self.live / "a.py").read_bytes(), b"x=1\n")
        self.assertFalse((self.live / "b.py").exists())

    def test_changed_live_or_stage_refused(self):
        (self.live / "a.py").write_bytes(b"x=9\n")
        with self.assertRaisesRegex(ValueError, "Live bytes changed"):
            self.plan()
        (self.live / "a.py").write_bytes(b"x=1\n")
        (self.bundle / "b.py").write_bytes(b"y=9\n")
        with self.assertRaisesRegex(ValueError, "Staged bytes changed"):
            self.plan()

    def test_partial_install_refused(self):
        (self.live / "a.py").write_bytes(b"x=2\n")
        with self.assertRaisesRegex(ValueError, "Partial"):
            self.plan()

    def test_failure_rolls_back_prior_source_write(self):
        plan = self.plan()
        original = M.write_atomic
        def fail(target, raw, mode):
            if target == self.live / "b.py":
                raise OSError("injected write failure")
            original(target, raw, mode)
        with patch.object(M, "write_atomic", side_effect=fail):
            with self.assertRaises(OSError):
                M.install_files(self.live, plan, self.backup)
        self.assertEqual((self.live / "a.py").read_bytes(), b"x=1\n")
        self.assertFalse((self.live / "b.py").exists())

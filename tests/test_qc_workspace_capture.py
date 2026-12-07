"""Filesystem boundary tests using synthetic submitted bytes."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from penny.qc.request import manifest_sha256
from penny.qc.workspace_capture import capture_artifacts
from test_qc_request import LIMITS, request


@unittest.skipUnless(os.name == "posix", "POSIX secure file capture")
class WorkspaceCaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "product"
        self.root.mkdir()
        self.file = self.root / "src/main.py"
        self.file.parent.mkdir()
        self.raw = b"return a + b"
        self.file.write_bytes(self.raw)
        self.request = request()
        self.request["artifacts"][0].update(
            size_bytes=len(self.raw), sha256=sha256(self.raw).hexdigest())
        self.request["submission"]["manifest_sha256"] = manifest_sha256(
            self.request["artifacts"])
        self.paths = frozenset({"src/main.py"})

    def capture(self, root=None, paths=None):
        return capture_artifacts(self.request,
            approved_workspace=self.root if root is None else root,
            approved_paths=self.paths if paths is None else paths,
            limits=LIMITS, now=1000)

    def test_exact_bytes_are_immutable_after_capture(self):
        captured = self.capture()
        self.file.write_bytes(b"changed")
        self.assertEqual(captured["src/main.py"], self.raw)
        with self.assertRaises(TypeError):
            captured["src/main.py"] = b"changed"

    def test_same_length_tampering_refused(self):
        self.file.write_bytes(b"return a - b")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.capture()

    def test_wrong_allowlist_refused_before_reading(self):
        with self.assertRaisesRegex(ValueError, "allowlist"):
            self.capture(paths=frozenset({"other.py"}))

    def test_final_symlink_refused(self):
        outside = self.base / "outside"
        outside.write_bytes(self.raw)
        self.file.unlink()
        self.file.symlink_to(outside)
        with self.assertRaises(OSError):
            self.capture()

    def test_intermediate_symlink_refused(self):
        outside = self.base / "outside"
        self.file.parent.rename(outside)
        self.file.parent.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(OSError):
            self.capture()

    def test_workspace_symlink_refused(self):
        alias = self.base / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "canonical"):
            self.capture(root=alias)

    def test_hardlink_refused(self):
        os.link(self.file, self.base / "outside")
        with self.assertRaisesRegex(ValueError, "unshared"):
            self.capture()

    def test_fifo_refused_without_blocking(self):
        self.file.unlink()
        os.mkfifo(self.file)
        with self.assertRaisesRegex(ValueError, "regular"):
            self.capture()

    def test_missing_file_refused(self):
        self.file.unlink()
        with self.assertRaises(FileNotFoundError):
            self.capture()

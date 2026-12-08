"""Existing package reconciliation against actual same-path Git history."""
import importlib.util
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

PATH = Path(__file__).resolve().parents[1] / "scripts/bound_install_inventory.py"
SPEC = importlib.util.spec_from_file_location("bound_install_inventory", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.repo, self.live = root / "repo", root / "live"
        self.repo.mkdir()
        self.live.mkdir()
        self.relative = "penny/qc/check.py"
        self.target = self.live / self.relative
        self.target.parent.mkdir(parents=True)
        self.source = self.repo / self.relative
        self.source.parent.mkdir(parents=True)
        self.git("init", "-q")
        self.source.write_bytes(b"old\n")
        self.git("add", ".")
        self.commit("old")
        self.old = self.git("rev-parse", "HEAD").decode().strip()
        self.source.write_bytes(b"new\n")
        self.git("add", ".")
        self.commit("new")
        self.rev = self.git("rev-parse", "HEAD").decode().strip()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])

    def commit(self, message):
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "-qm", message)

    def row(self):
        return MODULE.package_row(self.repo, self.live, self.rev,
                                  self.relative, b"new\n")

    def test_missing_and_identical_are_safe(self):
        self.assertEqual(self.row()["action"], "add-in-maintenance")
        self.target.write_bytes(b"new\n")
        self.assertEqual(self.row()["action"], "already-staged")

    def test_known_ancestor_replacement_is_fenced_without_write(self):
        self.target.write_bytes(b"old\n")
        result = self.row()
        self.assertEqual(result["action"], "replace-in-maintenance")
        self.assertEqual(result["previous_revision"], self.old)
        self.assertEqual(self.target.read_bytes(), b"old\n")

    def test_unknown_bytes_never_accepted(self):
        self.target.write_bytes(b"local edit\n")
        with self.assertRaisesRegex(ValueError, "Unknown live QC"):
            self.row()
        self.assertEqual(self.target.read_bytes(), b"local edit\n")

    def test_unrelated_penny_department_is_preserved(self):
        other = self.live / "penny/runtime"
        other.mkdir()
        (other / "module.py").write_bytes(b"unchanged")
        MODULE.validate_namespace(self.live, [self.relative])
        self.assertEqual((other / "module.py").read_bytes(), b"unchanged")

    def test_unknown_qc_module_refused(self):
        (self.target.parent / "unexpected.py").write_text("unexpected")
        with self.assertRaisesRegex(ValueError, "Unqualified"):
            MODULE.validate_namespace(self.live, [self.relative])

    def test_unqualified_root_initializer_refused(self):
        (self.live / "penny/__init__.py").write_text("raise RuntimeError()")
        with self.assertRaisesRegex(ValueError, "initializer"):
            MODULE.validate_namespace(self.live, [self.relative])

    def test_symlinked_existing_source_refused(self):
        self.target.symlink_to(self.source)
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            self.row()

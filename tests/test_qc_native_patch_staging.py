"""Real Git regression for patch application below an enclosing checkout."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

HELPER = Path(__file__).resolve().parents[1] / "scripts/apply_isolated_native_patches.sh"


class NativePatchStagingTests(unittest.TestCase):
    def test_nested_archive_receives_patch_and_preserves_parent(self):
        with TemporaryDirectory() as directory:
            outer = Path(directory).resolve()
            subprocess.run(["git", "init", "-q", str(outer)], check=True)
            parent_file = outer / "example.txt"
            parent_file.write_text("parent\n")
            source = outer / "qualification" / "source"
            source.mkdir(parents=True)
            target = source / "example.txt"
            target.write_text("original\n")
            patch = outer / "change.patch"
            patch.write_text("diff --git a/example.txt b/example.txt\n"
                "--- a/example.txt\n+++ b/example.txt\n@@ -1 +1 @@\n"
                "-original\n+patched\n")
            result = subprocess.run(["bash", str(HELPER), str(source), str(patch)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Applied and reverse-verified", result.stdout)
            self.assertEqual(target.read_text(), "patched\n")
            self.assertEqual(parent_file.read_text(), "parent\n")
            root = subprocess.check_output(
                ["git", "-C", str(source), "rev-parse", "--show-toplevel"], text=True)
            self.assertEqual(root.strip(), str(source))

    def test_existing_git_checkout_is_refused(self):
        with TemporaryDirectory() as directory:
            source = Path(directory).resolve()
            subprocess.run(["git", "init", "-q", str(source)], check=True)
            result = subprocess.run(["bash", str(HELPER), str(source), "/missing.patch"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)

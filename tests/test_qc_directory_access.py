"""Check root-managed QC directory traversal without modifying system paths."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


class QCDirectoryAccessTests(unittest.TestCase):
    def test_modes_and_symlinks(self):
        helper = Path(__file__).resolve().parents[1] / "scripts/qc_directory_access.sh"
        with TemporaryDirectory() as folder:
            root = Path(folder)
            candidate = root / "candidate"
            candidate.mkdir()
            alias = root / "alias"
            alias.symlink_to(candidate, target_is_directory=True)
            # CI need not run as root: substitute only ownership metadata.
            script = """source "$1"
stat() {
    if [[ "$1 $2" == "-c %u" ]]; then printf '0\\n'; else command stat "$@"; fi
}
qc_traversable "$2"
"""
            for mode, allowed in ((0o755, True), (0o711, True), (0o700, False),
                                  (0o775, False), (0o777, False)):
                candidate.chmod(mode)
                result = subprocess.run(["bash", "-c", script, "test", str(helper),
                                         str(candidate)], capture_output=True, check=False)
                self.assertEqual(result.returncode == 0, allowed, result.stderr)
            result = subprocess.run(["bash", "-c", script, "test", str(helper),
                                     str(alias)], capture_output=True, check=False)
            self.assertNotEqual(result.returncode, 0)

    def test_explicit_application_parents_under_private_umask(self):
        helper = Path(__file__).resolve().parents[1] / "scripts/qc_directory_access.sh"
        with TemporaryDirectory() as folder:
            root = Path(folder)
            subprocess.run(["bash", "-ec", 'umask 077; source "$1"; qc_make_app_tree "$2"',
                            "test", str(helper), str(root)], check=True)
            for relative in ("app", "app/penny", "app/penny/qc"):
                self.assertEqual((root / relative).stat().st_mode & 0o777, 0o755)

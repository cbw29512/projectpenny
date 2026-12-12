"""Exercise read-only education inventory with synthetic private files."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/inspect_penny_education.py"
SPEC = importlib.util.spec_from_file_location("inspect_penny_education", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class EducationInventoryTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.bundle = self.root / "education"
        creative = self.bundle / "university/creative"
        creative.mkdir(parents=True)
        (creative / "manifest.json").write_text("{}")
        (creative / "answers.json").write_text("PRIVATE")
        self.profile = self.root / "penny"
        self.profile.mkdir()
        (self.profile / "SOUL.md").write_text("Identity")

    def test_no_answer_read_or_agent_access_claim(self):
        original = MODULE.file_digest
        paths = []

        def check(path, limit):
            paths.append(path.name)
            return original(path, limit)

        with patch.object(MODULE, "file_digest", side_effect=check):
            row = MODULE.inventory(self.bundle, [self.profile])
        self.assertEqual(paths, ["manifest.json", "SOUL.md"])
        self.assertEqual(row["groups"], {"university": 2})
        self.assertEqual(row["manifests"][0]["path"], "university/creative/manifest.json")
        self.assertFalse(row["agent_access_verified"])
        self.assertFalse(row["production_authorized"])

    def test_symlink_manifest_not_followed(self):
        (self.bundle / "manifest.json").symlink_to(self.profile / "SOUL.md")
        row = MODULE.inventory(self.bundle)
        self.assertEqual(row["symlinks_skipped"], 1)
        self.assertEqual(len(row["manifests"]), 1)

    def test_entry_limit_fails_closed(self):
        with patch.object(MODULE, "MAX_ENTRIES", 1):
            with self.assertRaises(ValueError):
                MODULE.inventory(self.bundle)

    def test_unreadable_subdirectory_refuses_partial_inventory(self):
        # Simulate an enumeration denial even when tests run as root.
        def denied_walk(root, *, followlinks, onerror):
            yield str(root), ["university"], []
            onerror(PermissionError(13, "Permission denied"))
        with patch.object(MODULE.os, "walk", side_effect=denied_walk):
            with self.assertRaises(PermissionError):
                MODULE.inventory(self.bundle)

    def test_foreign_duplicate_profile_refused(self):
        with self.assertRaises(ValueError):
            MODULE.inventory(self.bundle, [self.profile, self.profile])
        with self.assertRaises(ValueError):
            MODULE.inventory(self.bundle, [self.root])

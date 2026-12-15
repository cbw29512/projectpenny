"""Verify automatic history selection stays within its authorized workspace."""
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.discover_print_history import discover
from scripts.print_learning import scope
from scripts.print_feedback import capture


class DiscoverHistoryTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.profile = scope({"layout": {"style": "line art", "trim_width_mils": 8500,
                              "trim_height_mils": 11000, "margin_mils": 500}},
                             "coloring_book", "sdxl", "model", {"pillow": "v1"})

    def make_run(self, key, timestamp, *, nested=False, profile=None):
        path = self.root / key
        path.mkdir(mode=0o700)
        if nested:
            path = path / "production"
            path.mkdir(mode=0o700)
        profile = self.profile if profile is None else profile
        pdf = path / "draft/export/interior.pdf"
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(key.encode())
        assignment = {"schema": "penny.print-production/v1", "job_sha256": key,
                      "project_id": key, "learning_scope": profile}
        result = {"schema": "penny.print-production-result/v1", "job_sha256": key,
                  "state": "awaiting_owner", "owner_approved": False,
                  "pdf": "draft/export/interior.pdf", "pdf_sha256": sha256(key.encode()).hexdigest(),
                  "alternate_renders": 0, "elapsed_seconds": timestamp,
                  "learning": {**profile, "technical_outcome": "awaiting_owner",
                               "owner_quality_outcome": "unknown", "first_pass_selected_assets": 2,
                               "initial_rejected_assets": [], "initial_uncertain_assets": []}}
        (path / "assignment.json").write_text(json.dumps(assignment))
        (path / "result.json").write_text(json.dumps(result))
        os.utime(path / "result.json", (timestamp, timestamp))
        return path, result

    def test_recent_compatible_only_with_feedback(self):
        old, _ = self.make_run("old", 1)
        recent, result = self.make_run("recent", 2, nested=True)
        capture(recent, pdf_sha256=result["pdf_sha256"],
                decision="changes_requested", note="More open space.")
        self.make_run("wrong", 4, profile={**self.profile, "checkpoint": "other"})
        self.make_run("current", 5)
        (self.root / "partial").mkdir()
        paths, lessons = discover(self.root, self.profile, "current")
        self.assertEqual(paths, [str(recent), str(old)])
        self.assertEqual(lessons[0]["reported_owner_feedback"]["note"], "More open space.")

    def test_limits_and_symlinks(self):
        for index in range(6):
            self.make_run(f"run-{index}", index+1)
        (self.root / "link").symlink_to(self.root / "run-5", target_is_directory=True)
        paths, lessons = discover(self.root, self.profile, "current")
        self.assertEqual(len(lessons), 4)
        self.assertEqual([Path(p).name for p in paths], ["run-5", "run-4", "run-3", "run-2"])

    def test_modified_prior_pdf_stops_learning(self):
        path, _ = self.make_run("old", 1)
        (path / "draft/export/interior.pdf").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            discover(self.root, self.profile, "new")

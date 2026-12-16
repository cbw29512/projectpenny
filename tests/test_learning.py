"""Preserve evidence and reusable lessons without fabricating model learning."""
import json
import tempfile
import unittest
from pathlib import Path

from penny_originals.learning_capture import capture_owner_feedback
from penny_originals.learning_store import list_records, record_failure, record_lesson
from penny_originals.owner_decisions import decide
from penny_originals.owner_review import create_package
from penny_originals.submit_render import submit


class LearningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_backfills_owner_feedback_without_duplicate_events(self):
        package = self.root / "robot-r1"
        package.mkdir()
        record = create_package("robot-r1", "Robot", "movie.mp4", "sheet.jpg", "captions.srt", "tech.json")
        for key in ("video", "contact_sheet", "captions", "technical_report"):
            (package / record[key]).write_bytes(b"sample")
        (package / "review.json").write_text(json.dumps(record))
        decide(package, "regenerate", "The robot is basic and monochromatic.")
        capture_owner_feedback(self.root)
        capture_owner_feedback(self.root)
        records = list_records(self.root)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["category"], "owner_feedback")
        self.assertIn("The robot is basic and monochromatic.", records[0]["evidence"])
        self.assertEqual(records[0]["status"], "NEEDS_DIAGNOSIS")

    def test_lesson_requires_failure_and_real_worker_reported_fields(self):
        failure = record_failure(self.root, "robot-r1", "production_failure", "Three frames failed to render")
        with self.assertRaises(ValueError):
            record_lesson(self.root, "failure_" + "f" * 24, "cause", "check", "evidence")
        with self.assertRaises(ValueError):
            record_lesson(self.root, failure, "cause", "", "evidence")
        first = record_lesson(self.root, failure, "Missing render inputs",
                              "Verify required asset references before render",
                              "Input audit passed for 3 of 3 failed frames after correcting asset references")
        second = record_lesson(self.root, failure, "Missing render inputs",
                               "Verify required asset references before render",
                               "Input audit passed for 3 of 3 failed frames after correcting asset references")
        self.assertEqual(first, second)
        records = list_records(self.root)
        self.assertEqual(len(records), 2)
        lesson = next(row for row in records if row["schema"] == "penny.learning-lesson/v1")
        self.assertFalse(lesson["owner_approved"])
        self.assertEqual(lesson["status"], "WORKER_REPORTED_CHECK")
        self.assertEqual(lesson["failure_id"], failure)

    def test_submission_failure_preserves_evidence_and_still_raises(self):
        render = self.root / "render"
        render.mkdir()
        (render / "result.json").write_text('{"schema":"broken"}')
        with self.assertRaises(ValueError):
            submit(render, self.root, "robot-r2", "Robot")
        records = list_records(self.root)
        self.assertEqual(records[0]["category"], "submission_failure")
        self.assertIn("Unsupported Penny motion-story result schema", records[0]["evidence"])
        self.assertFalse((self.root / "robot-r2").exists())

    def test_identical_technical_failures_on_separate_attempts_are_recorded(self):
        first = record_failure(self.root, "robot-r2", "production_failure", "Render timed out")
        second = record_failure(self.root, "robot-r2", "production_failure", "Render timed out")
        self.assertNotEqual(first, second)
        self.assertEqual(len(list_records(self.root)), 2)

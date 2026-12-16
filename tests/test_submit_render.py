"""Tests for verified submission of completed Penny motion-story renders."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from penny_originals.submit_render import validate_render, submit


class SubmitRenderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "preview.mp4").write_bytes(b"video bytes")
        (self.root / "captions.srt").write_text("caption evidence", encoding="utf-8")
        self.result = {
            "schema": "penny.motion-story-result/v1",
            "video": "preview.mp4",
            "state": "awaiting_owner",
            "owner_approved": False,
            "publication_authorized": False,
            "technical_inspection": {
                "status": "passed",
                "video_sha256": hashlib.sha256(b"video bytes").hexdigest(),
                "captions_sha256": hashlib.sha256(b"caption evidence").hexdigest(),
                "production_authorized": False,
            },
        }
        self.write_result()

    def write_result(self):
        (self.root / "result.json").write_text(
            json.dumps(self.result), encoding="utf-8")

    def test_accepts_valid_completed_unpublished_render(self):
        video, captions = validate_render(self.root)
        self.assertEqual(video, self.root / "preview.mp4")
        self.assertEqual(captions, self.root / "captions.srt")

    def test_rejects_changed_video_bytes(self):
        (self.root / "preview.mp4").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Video SHA-256"):
            validate_render(self.root)

    def test_rejects_changed_caption_bytes(self):
        (self.root / "captions.srt").write_text("changed", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Captions SHA-256"):
            validate_render(self.root)

    def test_rejects_published_or_approved_render(self):
        self.result["owner_approved"] = True
        self.write_result()
        with self.assertRaisesRegex(ValueError, "prior owner approval"):
            validate_render(self.root)

    def test_submission_calls_existing_review_preparer(self):
        with patch("penny_originals.submit_render.prepare", return_value=self.root) as mocked:
            result = submit(self.root, self.root / "queue", "job-01", "Test story")
        self.assertEqual(result, self.root)
        self.assertEqual(mocked.call_args.args[:5], (
            self.root / "preview.mp4", self.root / "captions.srt",
            self.root / "queue", "job-01", "Test story"))


if __name__ == "__main__":
    unittest.main()

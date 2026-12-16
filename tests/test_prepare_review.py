"""Tests for completed-render review package preparation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

from penny_originals.prepare_review import prepare


class PrepareReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.video = self.root / "source.mp4"
        self.captions = self.root / "source.srt"
        self.video.write_bytes(b"video-bytes")
        self.captions.write_text("1\\n00:00:00,000 --> 00:00:01,000\\nHello\\n", encoding="utf-8")

    def test_prepares_copy_contact_sheet_and_manifest(self):
        probe_data = {
            "format": {"duration": "12.5"},
            "streams": [
                {"codec_type": "video", "width": 1080, "height": 1920},
                {"codec_type": "audio"},
            ],
        }
        def fake_run(command, **kwargs):
            if command[0] == "ffmpeg":
                Path(command[-1]).write_bytes(b"contact-sheet")
                return subprocess.CompletedProcess(command, 0, "", "")
            return subprocess.CompletedProcess(command, 0, json.dumps(probe_data), "")
        with patch("penny_originals.prepare_review.subprocess.run", side_effect=fake_run):
            package = prepare(self.video, self.captions, self.root / "queue",
                              "short_001", "A Test Short", "ffmpeg", "ffprobe")
        record = json.loads((package / "review.json").read_text(encoding="utf-8"))
        report = json.loads((package / "technical-report.json").read_text(encoding="utf-8"))
        self.assertEqual(record["state"], "AWAITING_OWNER")
        self.assertFalse(record["publication_authorized"])
        self.assertEqual(report["width"], 1080)
        self.assertEqual(report["height"], 1920)
        self.assertTrue((package / "candidate.mp4").is_file())
        self.assertTrue((package / "contact-sheet.jpg").is_file())
        self.assertTrue(self.video.is_file(), "source render must remain untouched")

    def test_missing_captions_fails_closed(self):
        with self.assertRaises(FileNotFoundError):
            prepare(self.video, self.root / "missing.srt", self.root / "queue",
                    "short_002", "No Captions", "ffmpeg", "ffprobe")
        self.assertFalse((self.root / "queue" / "short_002").exists())

    def test_existing_package_is_never_overwritten(self):
        existing = self.root / "queue" / "short_003"
        existing.mkdir(parents=True)
        marker = existing / "keep.txt"
        marker.write_text("preserve", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            prepare(self.video, self.captions, self.root / "queue",
                    "short_003", "Existing", "ffmpeg", "ffprobe")
        self.assertEqual(marker.read_text(encoding="utf-8"), "preserve")


if __name__ == "__main__":
    unittest.main()

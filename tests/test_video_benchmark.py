"""Tests use fake ffprobe so they require no video model or Mac hardware."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from penny_originals.video_benchmark import digest, inventory, probe


class VideoBenchmarkTests(unittest.TestCase):
    def test_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "a.mp4"
            p.write_bytes(b"sample")
            self.assertEqual(len(digest(p)), 64)

    def test_probe_metadata(self):
        fake = {"format": {"duration": "4.125"},
                "streams": [{"codec_type": "video", "width": 576,
                             "height": 1024, "avg_frame_rate": "24/1"},
                            {"codec_type": "audio"}]}
        with patch("penny_originals.video_benchmark.subprocess.run") as run:
            run.return_value.stdout = json.dumps(fake)
            row = probe(Path("/tmp/clip.mp4"), "ffprobe")
        self.assertEqual(row["height"], 1024)
        self.assertTrue(row["audio_present"])
        self.assertFalse(row["subtitle_present"])

    def test_failed_probe_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "bad.mp4").write_bytes(b"not video")
            with patch("penny_originals.video_benchmark.probe", side_effect=ValueError("bad")):
                rows = inventory(Path(folder), "ffprobe")
        self.assertEqual(rows[0]["status"], "error")
        self.assertEqual(rows[0]["error_type"], "ValueError")


if __name__ == "__main__":
    unittest.main()

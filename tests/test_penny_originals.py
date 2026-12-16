"""Run with: python -m unittest discover -s tests -v"""
import unittest
from penny_originals.research import normalize_video, unique_candidates
from penny_originals.upload_policy import UploadBlocked, validate_private_upload, EXPECTED_CHANNEL_ID


class ResearchTests(unittest.TestCase):
    def test_missing_metrics_remain_null(self):
        item = normalize_video({"videoId": "abcdefghijk"}, "test")
        self.assertIsNone(item["views"])
        self.assertIsNone(item["engagement_rate"])

    def test_duplicate_video_is_removed(self):
        items = [normalize_video({"videoId": "abcdefghijk"}, "a"),
                 normalize_video({"videoId": "abcdefghijk"}, "b")]
        self.assertEqual(len(unique_candidates(items)), 1)

    def test_invalid_id_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_video({"videoId": "bad"}, "test")


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.job = {"job_id": "pilot-001", "state": "VALIDATED", "checks": {
            "video_decodes": True, "vertical_video": True, "audible_audio": True,
            "captions_present": True, "rights_verified": True}}

    def test_private_valid_job(self):
        validate_private_upload(self.job, EXPECTED_CHANNEL_ID, "private")

    def test_wrong_channel_blocked(self):
        with self.assertRaises(UploadBlocked):
            validate_private_upload(self.job, "wrong", "private")

    def test_public_and_unlisted_blocked(self):
        for privacy in ("public", "unlisted"):
            with self.subTest(privacy=privacy), self.assertRaises(UploadBlocked):
                validate_private_upload(self.job, EXPECTED_CHANNEL_ID, privacy)

    def test_missing_audio_blocked(self):
        self.job["checks"]["audible_audio"] = False
        with self.assertRaises(UploadBlocked):
            validate_private_upload(self.job, EXPECTED_CHANNEL_ID, "private")

    def test_duplicate_upload_blocked(self):
        self.job["youtube_video_id"] = "already_uploaded"
        with self.assertRaises(UploadBlocked):
            validate_private_upload(self.job, EXPECTED_CHANNEL_ID, "private")


if __name__ == "__main__":
    unittest.main()

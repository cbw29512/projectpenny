"""Tests for owner decisions and scoped disapproval deletion."""
import json
import tempfile
import unittest
from pathlib import Path
from penny_originals.owner_review import create_package
from penny_originals.owner_decisions import decide


class OwnerDecisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("preview.mp4", "sheet.jpg", "captions.srt", "report.json", "source.png"):
            (self.root / name).write_text("fixture", encoding="utf-8")
        record = create_package("job-1", "Test Short", "preview.mp4",
                                "sheet.jpg", "captions.srt", "report.json")
        (self.root / "review.json").write_text(json.dumps(record), encoding="utf-8")

    def test_approve_is_not_publish_authorization(self):
        record = decide(self.root, "approve")
        self.assertEqual(record["state"], "APPROVED")
        self.assertFalse(record["publication_authorized"])
        self.assertTrue((self.root / "preview.mp4").exists())

    def test_regenerate_requires_reason_and_preserves_assets(self):
        with self.assertRaises(ValueError):
            decide(self.root, "regenerate", "no")
        record = decide(self.root, "regenerate", "Character design changes")
        self.assertEqual(record["state"], "CHANGES_REQUESTED")
        self.assertTrue((self.root / "preview.mp4").exists())
        request_path = self.root / "regeneration-request.json"
        request_bytes = request_path.read_bytes()
        self.assertTrue(request_bytes.endswith(b"\n"))
        self.assertFalse(request_bytes.endswith(b"\\n"))
        request = json.loads(request_bytes.decode("utf-8"))
        self.assertEqual(request["schema"], "penny.regeneration-request/v1")
        self.assertEqual(request["status"], "QUEUED")
        self.assertEqual(request["reason"], "Character design changes")
        self.assertEqual(request["source_video_sha256"], __import__("hashlib").sha256(b"fixture").hexdigest())

    def test_disapprove_deletes_review_outputs_but_preserves_source_and_audit(self):
        record = decide(self.root, "disapprove", "Story does not work")
        self.assertEqual(record["state"], "DISAPPROVED")
        for name in ("preview.mp4", "sheet.jpg", "captions.srt", "report.json"):
            self.assertFalse((self.root / name).exists())
        self.assertTrue((self.root / "source.png").exists())
        self.assertTrue((self.root / "review.json").exists())
        self.assertTrue((self.root / "decisions.jsonl").exists())

    def test_disapprove_does_not_require_reason(self):
        record = decide(self.root, "disapprove")
        self.assertEqual(record["state"], "DISAPPROVED")
        self.assertEqual(record["owner_reason"], "")

    def test_closed_review_cannot_be_decided_twice(self):
        decide(self.root, "approve")
        with self.assertRaises(ValueError):
            decide(self.root, "disapprove", "Changed my mind")

    def test_regeneration_request_closes_original_review(self):
        decide(self.root, "regenerate", "Change the character design")
        with self.assertRaisesRegex(ValueError, "already closed"):
            decide(self.root, "disapprove", "Changed my mind")


if __name__ == "__main__":
    unittest.main()

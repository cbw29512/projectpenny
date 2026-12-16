"""Owner-review contract tests. No browser or production machine required."""
import json
import tempfile
import unittest
from pathlib import Path

from penny_originals.owner_review import create_package, load_package, validate_package


class OwnerReviewTests(unittest.TestCase):
    def setUp(self):
        self.record = create_package(
            "short-001", "Original short", "preview.mp4",
            "contact-sheet.jpg", "captions.srt", "report.json",
        )

    def test_initial_state_cannot_publish(self):
        self.assertEqual(self.record["state"], "AWAITING_OWNER")
        self.assertFalse(self.record["owner_approved"])
        self.assertFalse(self.record["publication_authorized"])

    def test_rejects_path_traversal(self):
        self.record["video"] = "../secret.mp4"
        with self.assertRaises(ValueError):
            validate_package(self.record)

    def test_rejects_unauthorized_publication(self):
        self.record["publication_authorized"] = True
        with self.assertRaises(ValueError):
            validate_package(self.record)

    def test_rejects_fake_approval(self):
        self.record["owner_approved"] = True
        with self.assertRaises(ValueError):
            validate_package(self.record)

    def test_load_valid_package(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "review.json"
            file.write_text(json.dumps(self.record), encoding="utf-8")
            self.assertEqual(load_package(file)["job_id"], "short-001")


if __name__ == "__main__":
    unittest.main()

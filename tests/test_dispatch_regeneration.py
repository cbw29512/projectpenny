"""Tests for safe, idempotent dispatch of owner regeneration decisions."""
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from penny_originals.owner_review import create_package
from penny_originals.dispatch_regeneration import dispatch


class RegenerationDispatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.package = self.root / "job-01"
        self.package.mkdir()
        self.video = self.package / "candidate.mp4"
        self.video.write_bytes(b"original render")
        record = create_package("job-01", "Test original", "candidate.mp4",
                                "sheet.jpg", "captions.srt", "report.json")
        record["state"] = "CHANGES_REQUESTED"
        record["owner_reason"] = "Fix the ending"
        (self.package / "review.json").write_text(json.dumps(record), encoding="utf-8")
        request = {
            "schema": "penny.regeneration-request/v1",
            "job_id": "job-01",
            "status": "QUEUED",
            "reason": "Fix the ending",
            "source_video": "candidate.mp4",
            "source_video_sha256": hashlib.sha256(b"original render").hexdigest(),
            "attempts": 0,
        }
        (self.package / "regeneration-request.json").write_text(
            json.dumps(request), encoding="utf-8")

    def test_queued_request_creates_penny_task_and_records_id(self):
        with patch("penny_originals.dispatch_regeneration.subprocess.run",
                   return_value=SimpleNamespace(stdout='{"id":"t_abcd1234"}')) as run:
            result = dispatch(self.package, "/fake/hermes", workspace=self.root)
        self.assertEqual(result, {"status": "DISPATCHED", "task_id": "t_abcd1234"})
        request = json.loads((self.package / "regeneration-request.json").read_text())
        self.assertEqual(request["status"], "DISPATCHED")
        self.assertEqual(request["task_id"], "t_abcd1234")
        self.assertIn("Fix the ending", run.call_args.kwargs["input"])
        self.assertIn("PENNY_STUDIO_TOOLCHAIN.md", run.call_args.kwargs["input"])
        self.assertIn("penny_originals.studio_inventory", run.call_args.kwargs["input"])
        self.assertIn("Do not install new models", run.call_args.kwargs["input"])
        self.assertIn("CAPABILITY PREFLIGHT", run.call_args.kwargs["input"])
        self.assertIn("do not copy protected scripts", run.call_args.kwargs["input"])
        self.assertIn("promptly block the task", run.call_args.kwargs["input"])
        self.assertIn("--idempotency-key", run.call_args.args[0])

    def test_dispatched_request_is_not_submitted_twice(self):
        with patch("penny_originals.dispatch_regeneration.subprocess.run",
                   return_value=SimpleNamespace(stdout='{"id":"t_abcd1234"}')) as run:
            first = dispatch(self.package, "/fake/hermes", workspace=self.root)
            second = dispatch(self.package, "/fake/hermes", workspace=self.root)
        self.assertEqual(first["task_id"], second["task_id"])
        run.assert_called_once()

    def test_changed_source_is_rejected_before_task_creation(self):
        self.video.write_bytes(b"changed render")
        with patch("penny_originals.dispatch_regeneration.subprocess.run") as run:
            with self.assertRaisesRegex(ValueError, "Source video changed"):
                dispatch(self.package, "/fake/hermes", workspace=self.root)
        run.assert_not_called()

    def test_hermes_failure_leaves_request_queued_for_retry(self):
        with patch("penny_originals.dispatch_regeneration.subprocess.run",
                   side_effect=subprocess.CalledProcessError(1, "hermes")):
            with self.assertRaises(subprocess.CalledProcessError):
                dispatch(self.package, "/fake/hermes", workspace=self.root)
        request = json.loads((self.package / "regeneration-request.json").read_text())
        self.assertEqual(request["status"], "QUEUED")


if __name__ == "__main__":
    unittest.main()

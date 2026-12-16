"""Tests for periodic regeneration queue polling."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from penny_originals.dispatch_queue import process_queue


class DispatchQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspace = self.root / "deliverables"
        self.workspace.mkdir()

    def test_empty_queue_is_a_noop(self):
        result = process_queue(self.root, "/fake/hermes", "penny",
                               "penny-business", self.workspace)
        self.assertEqual(result, [])

    def test_only_packages_with_regeneration_requests_are_dispatched(self):
        package = self.root / "job-01"
        package.mkdir()
        (package / "regeneration-request.json").write_text(
            json.dumps({"status": "QUEUED"}), encoding="utf-8")
        ignored = self.root / "job-02"
        ignored.mkdir()
        with patch("penny_originals.dispatch_queue.dispatch",
                   return_value={"status": "DISPATCHED", "task_id": "t_123abc"}) as mocked:
            result = process_queue(self.root, "/fake/hermes", "penny",
                                   "penny-business", self.workspace)
        self.assertEqual(result, [{
            "job_id": "job-01", "status": "DISPATCHED", "task_id": "t_123abc"}])
        mocked.assert_called_once()

    def test_failed_dispatch_is_logged_and_left_for_retry(self):
        package = self.root / "job-01"
        package.mkdir()
        (package / "regeneration-request.json").write_text(
            json.dumps({"status": "QUEUED"}), encoding="utf-8")
        with patch("penny_originals.dispatch_queue.dispatch",
                   side_effect=RuntimeError("temporary failure")):
            result = process_queue(self.root, "/fake/hermes", "penny",
                                   "penny-business", self.workspace)
        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()

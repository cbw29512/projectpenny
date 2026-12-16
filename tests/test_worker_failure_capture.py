"""Worker failures survive abrupt termination without duplicate learning records."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from penny_originals.dashboard_board import FILENAME
from penny_originals.learning_store import list_records
from penny_originals.owner_review import create_package
from penny_originals.worker_failure_capture import capture_worker_failures, closed_failures, read_history


class WorkerFailureCaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.package = self.root / "garden-r1"
        self.package.mkdir()
        review = create_package("garden-r1", "Garden", "candidate.mp4", "sheet.jpg",
                                "caption.srt", "report.json")
        review.update(state="CHANGES_REQUESTED", owner_reason="Improve the character")
        (self.package / "review.json").write_text(json.dumps(review))
        (self.package / "regeneration-request.json").write_text(json.dumps({
            "schema": "penny.regeneration-request/v1", "job_id": "garden-r1",
            "status": "DISPATCHED", "task_id": "t_abc123",
            "source_video": "candidate.mp4", "source_video_sha256": "a" * 64
        }))
        self.history = {
            "task": {"id": "t_abc123"},
            "runs": [
                {"id": 34, "status": "finished", "outcome": "timed_out", "ended_at": 1797407103,
                 "error": "private provider output must not be copied"},
                {"id": 35, "status": "running", "ended_at": None},
            ],
        }
        self.snapshot()

    def snapshot(self, status="blocked", age=0):
        (self.root / FILENAME).write_text(json.dumps({
            "schema": "penny.dashboard-board/v1", "board": "penny-business",
            "observed_at": (datetime.now(timezone.utc) - timedelta(seconds=age)).isoformat(),
            "tasks": [{"id": "t_abc123", "title": "Garden", "assignee": "penny", "status": status},
                      {"id": "t_unrelated", "title": "Old work", "assignee": "penny", "status": "blocked"}],
        }))

    def collect(self):
        return capture_worker_failures(self.root, "/fake/hermes", "penny", "penny-business")

    def test_timeout_recorded_once_across_polls(self):
        with patch("penny_originals.worker_failure_capture.read_history", return_value=self.history) as read:
            first = self.collect()
            second = self.collect()
        self.assertEqual(first, second)
        self.assertEqual(len(first), 1)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(read.call_args.args[-1], "t_abc123")
        records = list_records(self.root)
        self.assertEqual(len(records), 1)
        self.assertIn("run 34", records[0]["evidence"])
        self.assertIn("timed_out", records[0]["evidence"])
        self.assertEqual(records[0]["worker_run"], {"task_id": "t_abc123", "run_id": 34, "outcome": "timed_out"})
        self.assertNotIn("private provider", json.dumps(records))
        self.assertEqual(records[0]["status"], "NEEDS_DIAGNOSIS")

    def test_distinct_closed_attempts_preserved(self):
        self.history["runs"].append({"id": 36, "status": "crashed", "ended_at": 1797407105})
        with patch("penny_originals.worker_failure_capture.read_history", return_value=self.history):
            self.assertEqual(len(self.collect()), 2)
        self.assertEqual(len(list_records(self.root)), 2)

    def test_unrelated_or_stale_board_not_queried(self):
        self.snapshot(age=600)
        with patch("penny_originals.worker_failure_capture.read_history") as read:
            self.assertEqual(self.collect(), [])
        read.assert_not_called()

    def test_running_worker_not_queried(self):
        self.snapshot(status="running")
        with patch("penny_originals.worker_failure_capture.read_history") as read:
            self.assertEqual(self.collect(), [])
        read.assert_not_called()

    def test_wrong_task_or_open_failure_not_captured(self):
        self.history["task"]["id"] = "t_other"
        with patch("penny_originals.worker_failure_capture.read_history", return_value=self.history):
            self.assertEqual(self.collect(), [])
        self.assertEqual(list_records(self.root), [])
        self.history["task"]["id"] = "t_abc123"
        self.history["runs"][0]["ended_at"] = None
        with self.assertRaises(ValueError):
            list(closed_failures(self.history, "t_abc123"))

    def test_only_read_only_cli_and_no_owner_token(self):
        with patch.dict(os.environ, {"PENNY_REVIEW_TOKEN": "secret"}):
            with patch("penny_originals.worker_failure_capture.subprocess.run",
                       return_value=SimpleNamespace(stdout=json.dumps(self.history).encode())) as run:
                self.assertEqual(read_history("/hermes", "penny", "penny-business", "t_abc123"), self.history)
        self.assertEqual(run.call_args.args[0],
                         ["/hermes", "-p", "penny", "kanban", "--board", "penny-business",
                          "show", "t_abc123", "--json"])
        self.assertNotIn("PENNY_REVIEW_TOKEN", run.call_args.kwargs["env"])

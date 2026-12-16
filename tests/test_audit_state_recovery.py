"""Adversarial state tests for concurrent decisions, recovery and bounded dispatch."""
import json
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from penny_originals.dispatch_regeneration import dispatch
from penny_originals.owner_decisions import decide, recover_package
from penny_originals.owner_review import create_package, load_package
from penny_originals.regeneration_intent import write_request
from penny_originals.learning_store import list_records


class StateRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.package = self.root / "robot"
        self.package.mkdir()
        record = create_package("robot", "Robot", "video.mp4", "sheet.jpg", "caption.srt", "report.json")
        (self.package / "review.json").write_text(json.dumps(record))
        for key in ("video", "contact_sheet", "captions", "technical_report"):
            (self.package / record[key]).write_bytes(key.encode())
        (self.package / "original.txt").write_text("preserve")

    def test_concurrent_owner_decisions_have_one_winner(self):
        barrier = Barrier(2)

        def attempt(action):
            barrier.wait(timeout=2)
            try:
                return decide(self.package, action, "Improve ending")["state"]
            except ValueError:
                return "REJECTED_CONFLICT"

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, ("approve", "regenerate")))
        self.assertEqual(results.count("REJECTED_CONFLICT"), 1)
        record = load_package(self.package / "review.json")
        self.assertIn(record["state"], ("APPROVED", "CHANGES_REQUESTED"))
        self.assertEqual((self.package / "regeneration-request.json").exists(),
                         record["state"] == "CHANGES_REQUESTED")
        self.assertEqual(len((self.package / "decisions.jsonl").read_text().splitlines()), 1)

    def test_intent_crash_recovers_without_duplicate_task_or_lost_feedback(self):
        record = load_package(self.package / "review.json")
        write_request(self.package, record, "Improve the robot", "2026-12-16T06:00:00+00:00")
        recovered = recover_package(self.package)
        self.assertEqual(recovered["state"], "CHANGES_REQUESTED")
        self.assertEqual(recovered["owner_reason"], "Improve the robot")
        recover_package(self.package)
        self.assertEqual(len((self.package / "decisions.jsonl").read_text().splitlines()), 1)
        with self.assertRaises(ValueError):
            decide(self.package, "approve")

    def test_partial_cleanup_recovers_and_original_is_untouched(self):
        original_unlink = Path.unlink

        def deny_video(path, *args, **kwargs):
            if path == self.package / "video.mp4":
                raise PermissionError("simulated access failure")
            return original_unlink(path, *args, **kwargs)

        with patch.object(Path, "unlink", deny_video):
            record = decide(self.package, "disapprove", "Reject")
        self.assertEqual(record["cleanup_status"], "PARTIAL")
        self.assertNotIn("video", record["deleted_assets"])
        self.assertTrue((self.package / "video.mp4").exists())
        recovered = recover_package(self.package)
        self.assertEqual(recovered["cleanup_status"], "COMPLETE")
        self.assertFalse((self.package / "video.mp4").exists())
        self.assertTrue((self.package / "original.txt").is_file())

    def test_three_failed_dispatch_attempts_stop_and_explicit_retry_works(self):
        decide(self.package, "regenerate", "Improve the robot")
        failure = subprocess.CalledProcessError(1, "hermes")
        with patch("penny_originals.dispatch_regeneration.subprocess.run", side_effect=failure) as run:
            for _ in range(3):
                with self.assertRaises(subprocess.CalledProcessError):
                    dispatch(self.package, "/hermes", workspace=self.root)
            result = dispatch(self.package, "/hermes", workspace=self.root)
        self.assertEqual(run.call_count, 3)
        self.assertEqual(result["status"], "DISPATCH_FAILED")
        self.assertEqual(len([r for r in list_records(self.root) if r["category"] == "dispatch_failure"]), 3)
        with patch.dict(os.environ, {"PENNY_REVIEW_TOKEN": "do-not-export"}):
            with patch("penny_originals.dispatch_regeneration.subprocess.run",
                       return_value=subprocess.CompletedProcess([], 0, '{"id":"t_recovered"}', "")) as run:
                result = dispatch(self.package, "/hermes", workspace=self.root, retry_failed=True)
        self.assertEqual(result["task_id"], "t_recovered")
        self.assertNotIn("PENNY_REVIEW_TOKEN", run.call_args.kwargs["env"])
        request = json.loads((self.package / "regeneration-request.json").read_text())
        self.assertEqual(request["status"], "DISPATCHED")

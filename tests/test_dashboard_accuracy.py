"""Protect the owner's counters from stale or incomplete production evidence."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from penny_originals.dashboard_audit import audit
from penny_originals.dashboard_board import FILENAME, SCHEMA
from penny_originals.dashboard_state import load_dashboard
from penny_originals.dashboard_view import render_dashboard
from penny_originals.learning_store import record_failure
from penny_originals.owner_review import create_package
from penny_originals.owner_decisions import decide
from penny_originals.production_progress import write_progress


class AccuracyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.package = self.root / "garden-r1"
        self.package.mkdir()
        record = create_package("garden-r1", "Garden", "video.mp4", "sheet.jpg",
                                "caption.srt", "report.json")
        for key in ("video", "contact_sheet", "captions", "technical_report"):
            (self.package / record[key]).write_bytes(b"test")
        (self.package / "review.json").write_text(json.dumps(record))

    def dispatch(self):
        decide(self.package, "regenerate", "Improve robot design")
        path = self.package / "regeneration-request.json"
        raw = json.loads(path.read_text())
        raw.update(status="DISPATCHED", task_id="t_robot")
        path.write_text(json.dumps(raw))

    def snapshot(self, status, age=0):
        observed = datetime.now(timezone.utc) - timedelta(seconds=age)
        rows = [{"id": "t_robot", "title": "Garden", "status": status},
                {"id": "t_old", "title": "Unrelated old work", "status": "running"}]
        (self.root / FILENAME).write_text(json.dumps({
            "schema": SCHEMA, "board": "penny-business",
            "observed_at": observed.isoformat(), "tasks": rows,
        }))

    def test_blocked_worker_reports_timeout_not_active_progress(self):
        self.dispatch()
        self.snapshot("blocked")
        write_progress(self.root, "t_robot", "Scenes", 3, 10, "shots")
        record_failure(self.root, "garden-r1", "production_failure", "Attempt timed out",
                       occurrence_id="hermes:t_robot:run:34", worker_outcome="timed_out")
        data = load_dashboard(self.root)
        self.assertFalse(data.working)
        self.assertFalse(data.finished)
        self.assertEqual(data.attention[0].status, "Blocked")
        page = render_dashboard(self.root)
        self.assertIn("Last confirmed failed attempt: run #34 - Timed out", page)
        self.assertIn("Last reported progress (not active)", page)
        self.assertNotIn("<progress ", page.split('<details class="other">')[0])
        self.assertIn("0 running reported", page)

    def test_stale_running_worker_cannot_count_as_active(self):
        self.dispatch()
        self.snapshot("running", age=400)
        data = load_dashboard(self.root)
        self.assertFalse(data.working)
        self.assertEqual(data.attention[0].worker_status, "unknown")
        self.assertEqual(data.other[0].worker_status, "unknown")
        page = render_dashboard(self.root)
        self.assertIn("Current running count unavailable", page)
        self.assertIn("Status unconfirmed - last reported: Working", page)
        self.assertIn("current status unconfirmed", page)
        self.assertNotIn("<progress ", page)

    def test_missing_or_empty_video_not_ready_for_owner(self):
        (self.package / "video.mp4").unlink()
        data = load_dashboard(self.root)
        self.assertFalse(data.review)
        self.assertEqual(len(data.attention), 1)
        (self.package / "video.mp4").touch()
        self.assertFalse(load_dashboard(self.root).review)
        (self.package / "video.mp4").write_bytes(b"video")
        self.assertEqual(len(load_dashboard(self.root).review), 1)

    def test_dashboard_read_does_not_create_learning_directory(self):
        self.dispatch()
        self.snapshot("blocked")
        render_dashboard(self.root)
        self.assertFalse((self.root / ".learning").exists())

    def test_worker_state_recovers_after_fresh_snapshot(self):
        self.dispatch()
        self.snapshot("running", age=400)
        self.assertEqual(len(load_dashboard(self.root).attention), 1)
        self.snapshot("running")
        data = load_dashboard(self.root)
        self.assertFalse(data.attention)
        self.assertEqual(data.working[0].worker_status, "running")
        self.assertIn("1 running reported", render_dashboard(self.root))

    def test_audit_matches_dashboard_and_marks_stale_count_unknown(self):
        self.dispatch()
        self.snapshot("running", age=400)
        result = audit(self.root)
        self.assertIsNone(result["running"])
        self.assertEqual(result["counts"], {"review": 0, "working": 0, "attention": 1, "finished": 0})
        self.assertEqual(result["items"]["attention"][0]["task_id"], "t_robot")
        self.snapshot("running")
        self.assertEqual(audit(self.root)["running"], 1)

    def test_old_progress_is_not_rendered_as_current_even_if_worker_reports_running(self):
        self.dispatch()
        self.snapshot("running")
        write_progress(self.root, "t_robot", "Scenes", 3, 10, "shots")
        path = self.root / ".production-progress" / "t_robot.json"
        raw = json.loads(path.read_text())
        raw["observed_at"] = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        path.write_text(json.dumps(raw))
        page = render_dashboard(self.root).split('<details class="other">')[0]
        self.assertIn("Last reported progress (not recently updated)", page)
        self.assertNotIn("<progress ", page)

"""Test the dashboard state projection and HTML against real review records."""
import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from penny_originals.dashboard_board import collect_board, load_board, FILENAME, SCHEMA
from penny_originals.dashboard_state import load_dashboard
from penny_originals.dashboard_view import render_dashboard
from penny_originals.owner_decisions import decide
from penny_originals.owner_review import create_package


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def package(self, job_id, title="Garden Story"):
        root = self.root / job_id
        root.mkdir()
        record = create_package(job_id, title, "candidate.mp4", "contact.jpg",
                                "captions.srt", "report.json")
        for name in ("candidate.mp4", "contact.jpg", "captions.srt", "report.json"):
            (root / name).write_bytes(b"fixture")
        (root / "review.json").write_text(json.dumps(record))
        return root

    def dispatched(self, job_id, task_id):
        root = self.package(job_id)
        decide(root, "regenerate", "Improve the main character")
        path = root / "regeneration-request.json"
        request = json.loads(path.read_text())
        request.update(status="DISPATCHED", task_id=task_id)
        path.write_text(json.dumps(request))

    def snapshot(self, tasks, age=0):
        observed = datetime.now(timezone.utc) - timedelta(seconds=age)
        (self.root / FILENAME).write_text(json.dumps({
            "schema": SCHEMA, "board": "penny-business",
            "observed_at": observed.isoformat(), "tasks": tasks,
        }))

    def test_owner_review_queued_and_completed_are_separate(self):
        self.package("awaiting")
        decide(self.package("queued"), "regenerate", "Improve the robot")
        decide(self.package("approved"), "approve")
        decide(self.package("rejected"), "disapprove", "Story needs work")
        dashboard = load_dashboard(self.root)
        self.assertEqual([i.job_id for i in dashboard.review], ["awaiting"])
        self.assertEqual([i.job_id for i in dashboard.working], ["queued"])
        self.assertEqual({i.job_id for i in dashboard.finished}, {"approved", "rejected"})
        self.assertEqual(dashboard.working[0].status, "Queued for Penny")
        self.assertFalse(next(i for i in dashboard.finished if i.job_id == "rejected").thumbnail)

    def test_dispatched_does_not_imply_running(self):
        self.dispatched("garden-r1", "t_165b8bf9")
        item = load_dashboard(self.root).attention[0]
        self.assertIn("worker status unconfirmed", item.status)
        self.assertEqual(item.task_id, "t_165b8bf9")

    def test_board_tasks_merge_by_task_id_and_show_current_state(self):
        self.dispatched("garden-r1", "t_165b8bf9")
        self.snapshot([
            {"id": "t_165b8bf9", "title": "Regenerate robot", "status": "running", "assignee": "penny"},
            {"id": "t_other", "title": "Penny Originals production: Another production", "status": "ready", "assignee": "penny"},
            {"id": "t_done", "title": "Penny Originals production: Planning finished", "status": "done", "assignee": "penny"},
        ])
        result = load_dashboard(self.root)
        self.assertEqual(len(result.working), 2)
        matched = next(i for i in result.working if i.job_id == "garden-r1")
        self.assertEqual(matched.status, "Working")
        self.assertFalse(result.finished)
        self.assertIn("without a linked owner-review receipt", result.attention[0].status)
        self.assertEqual(len(result.review), 0)

    def test_completed_worker_is_not_an_approved_video(self):
        self.dispatched("garden-r1", "t_165b8bf9")
        self.snapshot([{"id": "t_165b8bf9", "title": "Revise robot", "status": "done"}])
        data = load_dashboard(self.root)
        self.assertFalse(data.finished)
        self.assertIn("without a verified revision submission", data.attention[0].status)
        self.assertFalse(json.loads((self.root / "garden-r1/review.json").read_text())["owner_approved"])

    def test_stale_snapshot_and_unsafe_content_are_labeled(self):
        self.snapshot([{"id": "t_unsafe", "title": "<script>alert(1)</script>",
                        "status": "blocked", "assignee": "<owner>"}], age=400)
        html = render_dashboard(self.root)
        self.assertIn("Worker board is stale", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>alert(1)", html)
        self.assertIn("Blocked", html)
        self.assertIn("Needs Your Review", html)
        self.assertIn("Working Queue", html)
        self.assertIn("Finished", html)

    def test_collector_uses_read_only_cli_and_preserves_previous_on_error(self):
        payload = [{"id": "t_job", "title": "Robot", "status": "running", "assignee": "penny"}]
        response = subprocess.CompletedProcess([], 0, json.dumps(payload).encode(), b"")
        with patch("penny_originals.dashboard_board.subprocess.run", return_value=response) as run:
            self.assertEqual(collect_board(self.root, "/hermes", "penny", "penny-business"), 1)
            self.assertEqual(run.call_args.args[0],
                             ["/hermes", "-p", "penny", "kanban", "--board", "penny-business", "list", "--json"])
        old_snapshot = (self.root / FILENAME).read_bytes()
        with patch("penny_originals.dashboard_board.subprocess.run", side_effect=subprocess.TimeoutExpired([], 20)):
            with self.assertRaises(subprocess.TimeoutExpired):
                collect_board(self.root, "/hermes", "penny", "penny-business")
        self.assertEqual((self.root / FILENAME).read_bytes(), old_snapshot)
        self.assertIn("t_job", load_board(self.root)[0])

    def test_invalid_snapshot_does_not_hide_review_queue(self):
        self.package("ready")
        (self.root / FILENAME).write_text('{"schema":"other","tasks":[]}')
        data = load_dashboard(self.root)
        self.assertIn("unavailable", data.board_note)
        self.assertEqual(len(data.review), 1)

    def test_invalid_dispatch_metadata_cannot_create_fake_task(self):
        package = self.package("bad")
        decide(package, "regenerate", "Improve the robot")
        (package / "regeneration-request.json").write_text('{"status":"DISPATCHED","task_id":"fake"}')
        data = load_dashboard(self.root)
        self.assertFalse(data.attention[0].task_id)
        self.assertIn("unavailable", data.attention[0].status)


if __name__ == "__main__":
    unittest.main()

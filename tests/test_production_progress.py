"""Progress values come from actual reported units, never a timer."""
import json
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path

from penny_originals.dashboard_state import DashboardItem
from penny_originals.dashboard_view import render_dashboard
from penny_originals.dashboard_board import FILENAME, SCHEMA
from penny_originals.production_progress import read_progress, write_progress
from penny_originals.progress_view import render_progress


class ProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_measured_job_progress_and_scope(self):
        write_progress(self.root, "t_robot", "Rendering scenes", 3, 7, "milestones", "job")
        result = read_progress(self.root, "t_robot")
        self.assertEqual(result.percent, 42)
        self.assertEqual(result.scope, "job")
        item = DashboardItem("", "Robot", "TASK_RUNNING", "Working", progress=result, worker_status="running")
        markup = render_progress(item)
        self.assertIn("42% of job milestones", markup)
        self.assertIn('max="7" value="3"', markup)

    def test_measured_stage_is_not_whole_job_percent(self):
        result = write_progress(self.root, "t_robot", "<Render>", 6, 10, "scenes")
        item = DashboardItem("", "Robot", "TASK_RUNNING", "Working", progress=result, worker_status="running")
        markup = render_progress(item)
        self.assertIn("60% of stage", markup)
        self.assertIn("&lt;Render&gt;", markup)
        self.assertNotIn("<Render>", markup)

    def test_no_telemetry_uses_indeterminate_only_when_running(self):
        running = DashboardItem("", "Robot", "TASK_RUNNING", "Working", worker_status="running")
        markup = render_progress(running)
        self.assertIn("<progress aria-label=", markup)
        self.assertNotIn("value=", markup)
        running.worker_status = "ready"
        self.assertEqual(render_progress(running), "")

    def test_invalid_values_rejected_and_previous_report_preserved(self):
        write_progress(self.root, "t_robot", "Scene rendering", 1, 3, "scenes")
        for done, total in ((4, 3), (-1, 3), (1, 0), (True, 3)):
            with self.assertRaises(ValueError):
                write_progress(self.root, "t_robot", "Stage", done, total, "scenes")
        self.assertEqual(read_progress(self.root, "t_robot").completed, 1)

    def test_task_mismatch_and_traversal_do_not_render(self):
        write_progress(self.root, "t_robot", "Rendering", 1, 3, "scenes")
        source = self.root / ".production-progress/t_robot.json"
        record = json.loads(source.read_text())
        record["task_id"] = "t_other"
        source.write_text(json.dumps(record))
        self.assertIsNone(read_progress(self.root, "t_robot"))
        with self.assertRaises(ValueError):
            write_progress(self.root, "../escape", "Rendering", 1, 3, "scenes")

    def test_report_update_replaces_snapshot_without_invented_completion(self):
        write_progress(self.root, "t_robot", "Rendering", 1, 5, "scenes")
        write_progress(self.root, "t_robot", "Rendering", 2, 5, "scenes")
        self.assertEqual(read_progress(self.root, "t_robot").percent, 40)

    def test_dashboard_loads_measured_progress_for_actual_task(self):
        snapshot = {"schema": SCHEMA, "board": "penny-business",
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                    "tasks": [{"id": "t_robot", "title": "Penny Originals production: Robot",
                               "status": "running", "assignee": "penny"}]}
        (self.root / FILENAME).write_text(json.dumps(snapshot))
        self.assertIn("measured progress not reported yet", render_dashboard(self.root))
        write_progress(self.root, "t_robot", "Generating scenes", 4, 8, "scenes")
        markup = render_dashboard(self.root)
        self.assertIn("50% of stage", markup)
        self.assertNotIn("measured progress not reported yet", markup)

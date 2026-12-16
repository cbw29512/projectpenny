"""Prevent unrelated/legacy Hermes backlog from polluting production counts."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from penny_originals.dashboard_board import FILENAME, SCHEMA
from penny_originals.dashboard_state import load_dashboard
from penny_originals.dashboard_view import render_dashboard


class ScopeTests(unittest.TestCase):
    def test_nonproduction_tasks_are_separate_and_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / FILENAME
            tasks = [
                {"id": "t_legacy", "title": "Old calculator project", "status": "ready"},
                {"id": "t_active", "title": "Other project", "status": "running"},
                {"id": "t_complete", "title": "Old research", "status": "done"},
                {"id": "t_original", "title": "Penny Originals production: New story", "status": "ready"},
                {"id": "t_finished", "title": "Penny Originals production: New short", "status": "done"},
            ]
            path.write_text(json.dumps({"schema": SCHEMA, "board": "penny-business",
                                         "observed_at": datetime.now(timezone.utc).isoformat(),
                                         "tasks": tasks}))
            before = path.read_bytes()
            data = load_dashboard(root)
            self.assertEqual([item.task_id for item in data.working], ["t_original"])
            self.assertEqual([item.task_id for item in data.attention], ["t_finished"])
            self.assertFalse(data.finished)
            self.assertEqual({item.task_id for item in data.other}, {"t_legacy", "t_active", "t_complete"})
            page = render_dashboard(root)
            main = page.split('<details class="other">')[0]
            self.assertNotIn("Old calculator project", main)
            self.assertNotIn("Other project", main)
            self.assertIn("Other Hermes board tasks (3) - 1 running", page)
            self.assertEqual(path.read_bytes(), before)

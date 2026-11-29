"""Local CLI exercises existing planner without live credentials."""
import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from penny.runtime.planner_cli import main


class PlannerCliTests(unittest.TestCase):
    def setUp(self):
        self.reviewer = uuid4()
        self.args = ["--config", "private.json", "--reviewer-id", str(self.reviewer)]

    @patch("penny.runtime.planner_cli.load_config")
    def test_confirmation_required_before_config(self, config):
        self.assertEqual(main(self.args), 1)
        config.assert_not_called()

    @patch("penny.runtime.planner_cli.plan_hour")
    @patch("penny.runtime.planner_cli.load_config")
    def test_serializes_only_allowed_metadata(self, config, plan):
        config.return_value = SimpleNamespace(dsn="private")
        opportunity = uuid4()
        plan.return_value = dict(outcome="overdue_review_required", replayed=False,
                                 opportunity_id=opportunity, task_id=None, secret="hidden")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(self.args+["--confirm"]), 0)
        self.assertEqual(json.loads(out.getvalue()), dict(
            outcome="overdue_review_required", replayed=False,
            opportunity_id=str(opportunity), task_id=None))
        plan.assert_called_once_with("private", reviewer_id=self.reviewer, confirmed=True)

    @patch("penny.runtime.planner_cli.load_config", side_effect=RuntimeError("secret"))
    def test_config_failure_is_nonzero(self, config):
        self.assertEqual(main(self.args+["--confirm"]), 1)

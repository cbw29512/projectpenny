"""Activation must use the existing native producer transition, exactly once."""
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from activate_calculator_policy import check_card, release_card, TASK


class CalculatorActivationTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE tasks (id TEXT,status TEXT)")
        self.conn.execute("INSERT INTO tasks VALUES (?,?)",(TASK,"blocked"))
        self.policy=Row(submission=Row(workspace="/calculator"))
        self.task=Row(status="blocked",assignee="penny",current_run_id=None,
                      claim_lock=None,workspace_path="/calculator")
        self.kb=Mock()
        self.kb.get_task.return_value=self.task
        self.kb._resume_status_from_events.return_value="ready"
        self.kb._landing_status_after_parents.return_value="ready"
        self.kb.unblock_task.return_value=True

    def test_native_release_only_once(self):
        def unblock(conn,task_id):
            self.task.status="ready"
            return True
        self.kb.unblock_task.side_effect=unblock
        release_card(self.conn,self.policy,self.kb)
        with self.assertRaises(ValueError):
            release_card(self.conn,self.policy,self.kb)
        self.kb.unblock_task.assert_called_once_with(self.conn,TASK)

    def test_foreign_or_legacy_review_never_released(self):
        self.task.workspace_path="/other"
        with self.assertRaises(ValueError):
            release_card(self.conn,self.policy,self.kb)
        self.task.workspace_path="/calculator"
        self.kb._resume_status_from_events.return_value="review"
        with self.assertRaises(ValueError):
            release_card(self.conn,self.policy,self.kb)
        self.kb._resume_status_from_events.return_value="ready"
        self.conn.execute("INSERT INTO tasks VALUES ('other','ready')")
        with self.assertRaises(ValueError):
            release_card(self.conn,self.policy,self.kb)
        self.kb.unblock_task.assert_not_called()

    def test_native_refusal_not_success(self):
        self.kb.unblock_task.return_value=False
        with self.assertRaises(RuntimeError):
            release_card(self.conn,self.policy,self.kb)


if __name__=="__main__":
    unittest.main()

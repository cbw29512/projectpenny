"""Learning ticks select evidence only, with no automatic memory approval."""
import unittest
from contextlib import contextmanager
from unittest.mock import Mock, patch
from uuid import uuid4

from penny.business.learning_planner import plan_next_lesson
from penny.scheduler.storage_state import Receipt


class LearningPlannerTests(unittest.TestCase):
    def setUp(self):
        self.reviewer = uuid4()
        self.conn = Mock()
        self.control = {"paused": False, "rest_enabled": False}
        self.now = 7201

    @contextmanager
    def transaction(self, _dsn):
        yield self.conn, self.control, self.now

    def run_tick(self, rows, expected, *, submit=False):
        self.conn.execute.side_effect = [Mock(**{"fetchone.return_value": row}) for row in rows]
        with patch("penny.business.learning_planner.locked",self.transaction), \
             patch("penny.business.learning_planner.request_locked",
                   return_value=Receipt("accept",uuid4())) as request:
            receipt = plan_next_lesson("test",reviewer_id=self.reviewer,confirmed=True)
            self.assertEqual(receipt.status,expected)
            if submit:
                request.assert_called_once()
                self.assertEqual(request.call_args.args[:5],
                    (self.conn,self.control,self.now,rows[-1]["id"],self.reviewer))
            else:
                request.assert_not_called()

    def test_no_confirmation_no_database(self):
        with patch("penny.business.learning_planner.locked") as lock:
            self.assertEqual(plan_next_lesson("test",reviewer_id=self.reviewer).status,"denied")
            lock.assert_not_called()

    def test_gate_blocked(self):
        self.run_tick([{"enabled":True,"uncertain":True}],"blocked")

    def test_busy(self):
        self.run_tick([{"enabled":True,"uncertain":False},(1,)],"busy")

    def test_hour_already_used(self):
        self.run_tick([{"enabled":True,"uncertain":False},None,(1,)],"hour_already_requested")

    def test_empty(self):
        self.run_tick([{"enabled":True,"uncertain":False},None,None,None],"no_eligible_work")

    def test_select_and_delegate(self):
        self.run_tick([{"enabled":True,"uncertain":False},None,None,{"id":uuid4()}],
                      "accept",submit=True)

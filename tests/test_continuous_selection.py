"""Test route-local fallback, global stops and real durable admission."""
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg

from database_fixture import DSN, DatabaseFixture
from penny.business.continuous_selection import select_next
from penny.scheduler.storage_state import Receipt

MODULE = "penny.business.continuous_selection"


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.reviewer = uuid4()
        self.learning = self.enterContext(patch(MODULE+".plan_next_lesson"))
        self.discovery = self.enterContext(patch(MODULE+".plan_discovery"))

    def select(self, confirmed=True):
        return select_next("unused", reviewer_id=self.reviewer,
                           confirmed=confirmed)

    def test_no_authority_no_admission(self):
        self.assertEqual(self.select(False).status, "denied")
        self.learning.assert_not_called()
        self.discovery.assert_not_called()

    def test_learning_admission_stops_selection(self):
        task = uuid4()
        self.learning.return_value = Receipt("accept", task)
        result = self.select()
        self.assertEqual((result.lane, result.task_id), ("learning", task))
        self.discovery.assert_not_called()

    def test_global_and_unknown_stops(self):
        for status in ("blocked", "busy", "denied", "resting",
                       "identity_unavailable", "unexpected"):
            with self.subTest(status=status):
                self.learning.return_value = Receipt(status)
                self.assertEqual(self.select().status, status)
                self.discovery.assert_not_called()

    def test_fallback_only_on_lane_exhaustion(self):
        for status in ("no_eligible_work", "hour_already_requested",
                       "learning_quota"):
            with self.subTest(status=status):
                self.learning.return_value = Receipt(status)
                self.discovery.return_value = Receipt("accept", uuid4())
                result = self.select()
                self.assertEqual(result.lane, "discovery")
                self.assertEqual(result.status, "accept")

    def test_inconsistent_receipt_stops(self):
        self.learning.return_value = Receipt("no_eligible_work", uuid4())
        with self.assertRaises(RuntimeError):
            self.select()
        self.discovery.assert_not_called()

    def test_failure_is_not_permission_to_switch_lanes(self):
        self.learning.side_effect = RuntimeError("test failure")
        with self.assertRaises(RuntimeError):
            self.select()
        self.discovery.assert_not_called()

    def test_replayed_discovery_is_not_new_work(self):
        self.learning.return_value = Receipt("no_eligible_work")
        task = uuid4()
        self.discovery.return_value = Receipt("accept", task, True)
        result = self.select()
        self.assertTrue(result.replayed)
        self.assertEqual(result.task_id, task)


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class DurableSelectionTests(DatabaseFixture):
    def test_empty_learning_lane_creates_one_private_draft(self):
        reviewer = uuid4()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
        result = select_next(self.dsn, reviewer_id=reviewer, confirmed=True)
        self.assertEqual((result.lane, result.status, result.replayed),
                         ("discovery", "accept", False))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM work_task").fetchone()[0], 1)
            row = conn.execute(
                "SELECT requested_by FROM business_draft_task WHERE task_id=%s",
                (result.task_id,)).fetchone()
            self.assertEqual(row, (reviewer,))
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM business_opportunity").fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM business_memory").fetchone()[0], 0)
        next_result = select_next(self.dsn, reviewer_id=reviewer, confirmed=True)
        self.assertEqual(next_result.status, "busy")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM work_task").fetchone()[0], 1)

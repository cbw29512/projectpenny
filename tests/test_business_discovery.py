"""Bounded discovery uses real queue and no network."""
import unittest
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import psycopg
from database_fixture import DSN, DatabaseFixture
from penny.business.discovery import plan_discovery


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class DiscoveryTests(DatabaseFixture):
    def setUp(self):
        super().setUp()
        self.reviewer=uuid4()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")

    def plan(self):
        return plan_discovery(self.dsn,reviewer_id=self.reviewer,confirmed=True)

    def test_parallel_daily_admission(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(lambda _:self.plan(),range(3)))
        self.assertTrue(all(r.status=="accept" for r in results))
        self.assertEqual(sum(not r.replayed for r in results),1)
        self.assertEqual(len({r.task_id for r in results}),1)

    def test_pause_and_confirmation(self):
        self.assertEqual(plan_discovery(self.dsn,reviewer_id=self.reviewer).status,"denied")
        self.store.set_paused(True)
        self.assertEqual(self.plan().status,"blocked")

    def test_busy_queue_precedes_new_ideas(self):
        self.assertEqual(self.store.submit(None,"existing","existing").status,"accept")
        self.assertEqual(self.plan().status,"busy")

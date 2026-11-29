"""Decision journal derives bounded safe metadata from immutable records."""
import unittest
from uuid import uuid4
import psycopg
from database_fixture import DSN, DatabaseFixture
from penny.business.hourly import plan_hour


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class ThinkJournalTests(DatabaseFixture):
    def test_planner_event_persists(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
        result=plan_hour(self.dsn,reviewer_id=uuid4(),confirmed=True)
        with psycopg.connect(self.dsn) as conn:
            events=conn.execute("SELECT snapshot->'think_events' FROM kiosk_snapshot").fetchone()[0]
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["kind"],"planner")
        self.assertEqual(events[0]["status"],result["outcome"])
        self.assertEqual(set(events[0]),{"event_id","at","kind","status","title"})

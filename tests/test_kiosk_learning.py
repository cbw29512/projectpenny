"""Real DB learning summary is aggregate-only and distinguishes recall from approval."""
import unittest
import psycopg
from memory_review_fixture import DSN, CONTENT, ReviewFixture
from penny.memory.recall import recall
from penny.memory.review import revoke


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class KioskLearningTests(ReviewFixture):
    def read(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT snapshot FROM kiosk_snapshot").fetchone()[0]

    def test_actual_lifecycle(self):
        self.assertEqual(self.read()["learning"],dict(active=0,pending=0,
            recall_events=0,recalled_records=0,last_recall_at=None))
        source=self.candidate()
        self.assertEqual(self.read()["learning"]["pending"],1)
        self.assertTrue(self.approve(source))
        self.candidate("unreviewed","PRIVATE_UNREVIEWED_TEXT")
        snapshot=self.read()
        self.assertEqual(snapshot["learning"]["active"],1)
        self.assertEqual(snapshot["learning"]["pending"],1)
        claim=self.claim()
        self.assertEqual(self.read()["active"]["kind"],"memory-informed task")
        self.assertEqual(len(recall(self.dsn,claim.task_id,claim.fence)),1)
        snapshot=self.read()
        self.assertEqual(snapshot["learning"]["recall_events"],1)
        self.assertEqual(snapshot["learning"]["recalled_records"],1)
        self.assertIsInstance(snapshot["learning"]["last_recall_at"],int)
        self.assertNotIn(CONTENT,str(snapshot))
        self.assertNotIn("PRIVATE_UNREVIEWED_TEXT",str(snapshot))
        self.assertTrue(revoke(self.dsn,source,reviewer_id=self.reviewer,review_ref="review/2"))
        self.assertEqual(self.read()["learning"]["active"],0)
        self.assertEqual(self.read()["learning"]["pending"],1)
        self.assertEqual(self.read()["learning"]["recalled_records"],1)

"""The physical kiosk sees real internal queue metadata, not private prompts."""
import unittest
import time
import psycopg
from uuid import uuid4
from database_fixture import DSN, DatabaseFixture


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class KioskCommandTests(DatabaseFixture):
    def test_queue_uses_safe_rows(self):
        now=int(time.time())
        with psycopg.connect(self.dsn) as conn:
            for member,key in ((None,"memory-informed:a"),(None,"ordinary"),(uuid4(),"visitor")):
                conn.execute("""INSERT INTO work_task
                 (id,member_id,tier_snapshot,idempotency_key,payload,submitted_at,deadline,state)
                 VALUES (%s,%s,%s,%s,'PRIVATE_PROMPT',%s,%s,'queued')""",
                 (uuid4(),member,0 if member else None,key,now-1,now+600))
            s=conn.execute("SELECT snapshot FROM kiosk_snapshot").fetchone()[0]
        self.assertEqual(s["counts"]["queued"],2)
        self.assertEqual(len(s["queued_work"]),2)
        self.assertEqual({r["kind"] for r in s["queued_work"]},{"memory-informed task","internal task"})
        self.assertNotIn("PRIVATE_PROMPT",str(s))
        for row in s["queued_work"]:
            self.assertEqual(set(row),{"task_id","kind","title","submitted_at","deadline"})

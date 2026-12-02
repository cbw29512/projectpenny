"""Disposable database tests; no production or remote calls."""
import unittest
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class PermitTests(DatabaseFixture):
    def setUp(self):
        super().setUp()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=false,rest_enabled=false")
            conn.execute("UPDATE inference_runtime SET enabled=true,uncertain=false")

    def plan(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT * FROM penny_mailbox_plan()").fetchone()

    def permit(self, *, expired=False, revoked=False):
        key=uuid4()
        with psycopg.connect(self.dsn) as conn:
            now=conn.execute("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint").fetchone()[0]
            conn.execute("""INSERT INTO mailbox_work_permit
              (message_id,inbox_sha256,prompt,reviewer_id,issued_at,expires_at,revoked)
              VALUES (%s,%s,'Exact approved text',%s,%s,%s,%s)""",
              (key,"a"*64,uuid4(),now-120,now-1 if expired else now+600,revoked))
        return key

    def test_no_permit_no_work(self):
        self.assertEqual(self.plan(),("permit_required",None))
        self.permit(expired=True)
        self.permit(revoked=True)
        self.assertEqual(self.plan(),("permit_required",None))

    def test_exact_admission_and_replay(self):
        key=self.permit()
        status,task=self.plan()
        self.assertEqual(status,"accept")
        self.assertEqual(self.plan(),("busy",None))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT payload,idempotency_key FROM work_task WHERE id=%s",
               (task,)).fetchone(),("Exact approved text","mailbox:"+str(key)))
            self.assertEqual(conn.execute("SELECT task_id FROM mailbox_work_permit WHERE message_id=%s",
               (key,)).fetchone()[0],task)
            conn.execute("UPDATE work_task SET state='canceled' WHERE id=%s",(task,))
        self.assertEqual(self.plan(),("hourly_quota",None))

    def test_stop_and_uncertainty(self):
        self.permit()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=true")
        self.assertEqual(self.plan(),("blocked",None))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=false")
            conn.execute("UPDATE inference_runtime SET uncertain=true")
        self.assertEqual(self.plan(),("blocked",None))

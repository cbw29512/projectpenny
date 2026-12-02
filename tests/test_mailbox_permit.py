"""Disposable database tests; no production or remote calls."""
import unittest
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from psycopg import sql
from psycopg.conninfo import make_conninfo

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

    def test_stop_revokes_pending_even_after_resume(self):
        key=self.permit()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=true")
            conn.execute("UPDATE scheduler_control SET paused=false")
            self.assertTrue(conn.execute("SELECT revoked FROM mailbox_work_permit WHERE message_id=%s",
                                         (key,)).fetchone()[0])
        self.assertEqual(self.plan(),("permit_required",None))

    def test_concurrent_tick_single_admission(self):
        self.permit()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:self.plan()[0],range(2)))
        self.assertCountEqual(outcomes,["accept","busy"])

    def test_execute_only_worker(self):
        role="mailbox_"+uuid4().hex
        ident=sql.Identifier(role)
        with psycopg.connect(self.dsn) as conn:
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(ident))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(self.schema),ident))
            conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_mailbox_plan() TO {}").format(ident))
        def cleanup():
            with psycopg.connect(self.dsn) as conn:
                conn.execute(sql.SQL("DROP OWNED BY {}").format(ident))
                conn.execute(sql.SQL("DROP ROLE {}").format(ident))
        self.addCleanup(cleanup)
        worker=make_conninfo(self.dsn,options="-c search_path="+self.schema+" -c role="+role)
        for statement in ("SELECT prompt FROM mailbox_work_permit",
                          "SELECT payload FROM work_task",
                          "UPDATE scheduler_control SET paused=false",
                          "SELECT penny_mailbox_revoke_on_stop()"):
            with psycopg.connect(worker) as conn:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    with conn.transaction():
                        conn.execute(statement)
        self.permit()
        with psycopg.connect(worker) as conn:
            self.assertEqual(conn.execute("SELECT status FROM penny_mailbox_plan()").fetchone()[0],"accept")

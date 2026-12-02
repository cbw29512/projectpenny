"""Exercise the real scoped SQL routine in a disposable migrated schema."""
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from database_fixture import DSN, DatabaseFixture


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class CollectorDatabaseTests(DatabaseFixture):
    def setUp(self):
        super().setUp()
        self.key, self.task = uuid4(), uuid4()
        self.digest = "a" * 64
        with psycopg.connect(self.dsn) as conn:
            now = conn.execute("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint").fetchone()[0]
            conn.execute("""INSERT INTO work_task
              (id,idempotency_key,payload,submitted_at,deadline,state)
              VALUES (%s,%s,'Exact prompt',%s,%s,'queued')""",
              (self.task, "mailbox:" + str(self.key), now, now+600))
            conn.execute("""INSERT INTO mailbox_work_permit
              (message_id,inbox_sha256,prompt,reviewer_id,issued_at,expires_at,task_id,admitted_at)
              VALUES (%s,%s,'Exact prompt',%s,%s,%s,%s,%s)""",
              (self.key,self.digest,uuid4(),now,now+600,self.task,now))

    def rows(self, key=None, digest=None, dsn=None):
        with psycopg.connect(dsn or self.dsn) as conn:
            return conn.execute("SELECT * FROM penny_mailbox_collect(%s,%s)",
                (key or self.key,digest or self.digest)).fetchall()

    def finish(self, status, result):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE work_task SET state=%s WHERE id=%s",(status,self.task))
            conn.execute("""INSERT INTO task_outcome
                VALUES (%s,%s,%s,floor(extract(epoch FROM clock_timestamp()))::bigint,3)""",
                (self.task,status,result))

    def test_exact_digest_and_task_only(self):
        self.assertEqual(self.rows(),[(self.task,"queued",None,None,None)])
        self.assertEqual(self.rows(key=uuid4()),[])
        self.assertEqual(self.rows(digest="b"*64),[])
        self.finish("succeeded","Exact answer")
        self.assertEqual(self.rows(),[(self.task,"succeeded","succeeded","Exact answer",3)])
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE mailbox_work_permit SET revoked=true WHERE message_id=%s",(self.key,))
        self.assertEqual(self.rows(),[])

    def test_failed_result_never_exposes_diagnostic(self):
        self.finish("failed","private diagnostic")
        self.assertEqual(self.rows(),[(self.task,"failed","failed",None,3)])

    def test_prompt_mismatch_refused(self):
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE mailbox_work_permit SET prompt='changed' WHERE message_id=%s",(self.key,))
        self.assertEqual(self.rows(),[])

    def test_restricted_role_no_direct_access_or_admission(self):
        role = "collector_" + uuid4().hex
        ident = sql.Identifier(role)
        with psycopg.connect(self.dsn) as conn:
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(ident))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(self.schema),ident))
            conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_mailbox_collect(uuid,text) TO {}").format(ident))
        def cleanup():
            with psycopg.connect(self.dsn) as conn:
                conn.execute(sql.SQL("DROP OWNED BY {}").format(ident))
                conn.execute(sql.SQL("DROP ROLE {}").format(ident))
        self.addCleanup(cleanup)
        worker = make_conninfo(self.dsn,options="-c search_path="+self.schema+" -c role="+role)
        self.assertEqual(self.rows(dsn=worker),[(self.task,"queued",None,None,None)])
        for statement in ("SELECT prompt FROM mailbox_work_permit",
                          "SELECT payload FROM work_task",
                          "SELECT result FROM task_outcome",
                          "SELECT penny_mailbox_plan()"):
            with psycopg.connect(worker) as conn:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    with conn.transaction():
                        conn.execute(statement)

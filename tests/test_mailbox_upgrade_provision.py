"""Rehearse real production SQL on a disposable pre-mailbox upgrade database."""
import logging
import time
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from database_fixture import DSN, migration_paths
from restore_rehearsal import verify_archive
from penny.memory.review import approve
from penny.vault.journal import record
from penny.vault.state import Kind

logger = logging.getLogger(__name__)
ROLES = (
    "penny_rehearsal", "penny_inference", "penny_kiosk",
    "penny_learning_owner", "penny_learning_planner",
    "penny_sticker_cycle_owner", "penny_sticker_cycle_reader",
    "penny_sticker_retry_owner", "penny_sticker_retry_executor",
    "penny_sticker_render_owner", "penny_sticker_render_executor",
    "penny_mailbox_owner", "penny_mailbox_planner", "penny_mailbox_collector",
)
PROVISIONS = (
    "deployment/learning/provision.sql",
    "deployment/sticker-cycle/provision.sql",
    "deployment/sticker-cycle/provision-retry.sql",
    "deployment/sticker-cycle/provision-render.sql",
    "deployment/mailbox/provision.sql",
    "deployment/mailbox/provision-collector.sql",
)


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class MailboxUpgradeProvisionTests(unittest.TestCase):
    def test_upgrade_preserves_history_and_restricts_real_roles(self):
        db = "penny_upgrade_" + time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        with psycopg.connect(DSN, autocommit=True) as admin:
            self.assertEqual(admin.info.dbname, "penny_test")
            self.assertIsNone(admin.execute(
                "SELECT 1 FROM pg_roles WHERE rolname=ANY(%s)", (list(ROLES),)
            ).fetchone(), "refuse to modify pre-existing roles")
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(db)))
            try:
                for role in ROLES[:3]:
                    admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
                self.dsn = make_conninfo(DSN, dbname=db, options="-c search_path=public")
                with psycopg.connect(self.dsn, autocommit=True) as conn:
                    paths = migration_paths()
                    self.assertEqual([int(p.name.split("_", 1)[0]) for p in paths],
                                     list(range(1, len(paths) + 1)))
                    for path in paths[:102]:
                        conn.execute(path.read_text())
                    # Retain genuine pre-upgrade scheduler evidence, including outcome.
                    old_task = uuid4()
                    now = self.now(conn)
                    conn.execute("""INSERT INTO work_task
                        (id,idempotency_key,payload,submitted_at,deadline,state)
                        VALUES (%s,'upgrade-baseline','Retained prompt',%s,%s,'succeeded')""",
                        (old_task, now-100, now-1))
                    conn.execute("INSERT INTO task_outcome VALUES (%s,'succeeded','Retained answer',%s,3)",
                                 (old_task, now-2))
                    for path in paths[102:]:
                        conn.execute(path.read_text())
                    for path in PROVISIONS:
                        conn.execute(Path(path).read_text())
                    self.assertEqual(conn.execute(
                        "SELECT result FROM task_outcome WHERE task_id=%s", (old_task,)
                    ).fetchone(), ("Retained answer",))
                    self.exercise_roles(conn)
                    conn.execute("INSERT INTO memory_candidate(source_task_id,kind,content) VALUES (%s,'lesson',%s)",
                                 (old_task, 'Verify results before repeating work.'))
                    self.assertTrue(approve(self.dsn, old_task, reviewer_id=uuid4(),
                        review_ref='restore-test', evidence=b'synthetic reviewed evidence',
                        expected_content='Verify results before repeating work.', retention_seconds=3600))
                    self.assertIsNotNone(record(self.dsn, source_ref='restore-test-receipt',
                        kind=Kind.COMMERCIAL_RECEIPT, cents=1250, occurred_at=self.now(conn)-1,
                        evidence_ref='synthetic:restore', evidence=b'test only', reviewer_id=uuid4()))
                verify_archive(self, admin, db, self.dsn)
            except Exception:
                logger.exception("Disposable mailbox upgrade rehearsal failed")
                raise
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
                for role in reversed(ROLES):
                    admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))

    @staticmethod
    def now(conn):
        return conn.execute("SELECT floor(extract(epoch FROM clock_timestamp()))::bigint").fetchone()[0]

    def exercise_roles(self, conn):
        for role in ROLES[11:]:
            self.assertEqual(conn.execute(
                "SELECT rolcanlogin FROM pg_roles WHERE rolname=%s", (role,)
            ).fetchone(), (False,))
        conn.execute("UPDATE scheduler_control SET paused=false,rest_enabled=false")
        conn.execute("UPDATE inference_runtime SET enabled=true,uncertain=false")
        key, reviewer = uuid4(), uuid4()
        now = self.now(conn)
        digest = "a"*64
        conn.execute("SET ROLE penny_mailbox_planner")
        self.assertEqual(conn.execute("SELECT * FROM penny_mailbox_plan()").fetchone(),
                         ("permit_required", None))
        self.denied(conn, ("SELECT * FROM mailbox_work_permit", "SELECT * FROM task_outcome",
                          "SELECT * FROM penny_mailbox_collect(NULL,NULL)",
                          "SELECT * FROM penny_learning_plan()"))
        conn.execute("RESET ROLE")
        conn.execute("""INSERT INTO mailbox_work_permit
            (message_id,inbox_sha256,prompt,reviewer_id,issued_at,expires_at)
            VALUES (%s,%s,'Reviewed prompt',%s,%s,%s)""", (key,digest,reviewer,now,now+600))
        conn.execute("SET ROLE penny_mailbox_planner")
        status, task = conn.execute("SELECT * FROM penny_mailbox_plan()").fetchone()
        self.assertEqual(status, "accept")
        self.assertIsNotNone(task)
        conn.execute("RESET ROLE")
        # Synthetic terminal evidence exercises the real provisioned collector,
        # not a superuser-owned function or a simulated external model.
        conn.execute("UPDATE work_task SET state='succeeded' WHERE id=%s", (task,))
        conn.execute("INSERT INTO task_outcome VALUES (%s,'succeeded','Reviewed answer',%s,2)",
                     (task, self.now(conn)))
        conn.execute("SET ROLE penny_mailbox_collector")
        self.assertEqual(conn.execute("SELECT * FROM penny_mailbox_collect(%s,%s)",
                                     (key,digest)).fetchone(),
                         (task,"succeeded","succeeded","Reviewed answer",2))
        self.assertEqual(conn.execute("SELECT * FROM penny_mailbox_collect(%s,%s)",
                                     (key,"b"*64)).fetchall(), [])
        self.denied(conn, ("SELECT * FROM work_task", "SELECT * FROM task_outcome",
                          "SELECT * FROM mailbox_work_permit", "SELECT * FROM penny_mailbox_plan()"))
        conn.execute("RESET ROLE")
        pending = uuid4()
        conn.execute("""INSERT INTO mailbox_work_permit
            (message_id,inbox_sha256,prompt,reviewer_id,issued_at,expires_at)
            VALUES (%s,%s,'Pending prompt',%s,%s,%s)""", (pending,digest,reviewer,now,now+600))
        conn.execute("UPDATE scheduler_control SET paused=true")
        self.assertEqual(conn.execute("SELECT revoked FROM mailbox_work_permit WHERE message_id=%s",
                                     (pending,)).fetchone(), (True,))

    def denied(self, conn, statements):
        for statement in statements:
            with self.subTest(statement=statement):
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    conn.execute(statement)

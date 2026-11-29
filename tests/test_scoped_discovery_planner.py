"""Exercise the new discovery boundary in disposable PostgreSQL only."""
import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
from psycopg import sql

from database_fixture import DSN, DatabaseFixture
from penny.business.discovery import MICRO_BRIEF, plan_discovery
from penny.business.draft_admission import PROMPT


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ScopedDiscoveryTests(DatabaseFixture):
    def setUp(self):
        super().setUp()
        self.reviewer = uuid4()
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")

    def arm(self, conn, expired=False):
        now = int(time.time())
        bounds = (now-600, now-1) if expired else (now-1, now+600)
        conn.execute("INSERT INTO discovery_planner_permit VALUES(true,%s,%s,%s)",
                     (self.reviewer, *bounds))

    def tick(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT * FROM penny_discovery_plan()").fetchone()

    def test_learning_permit_does_not_authorize_discovery(self):
        with psycopg.connect(self.dsn) as conn:
            now = int(time.time())
            conn.execute("INSERT INTO learning_planner_permit VALUES(true,%s,%s,%s)",
                         (self.reviewer, now-1, now+600))
        self.assertEqual(self.tick(), ("permit_required", None))

    def test_expired_and_revoked_authority(self):
        with psycopg.connect(self.dsn) as conn:
            self.arm(conn, expired=True)
        self.assertEqual(self.tick(), ("permit_required", None))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("DELETE FROM discovery_planner_permit")
        self.assertEqual(self.tick(), ("permit_required", None))

    def test_global_pause_and_uncertainty(self):
        with psycopg.connect(self.dsn) as conn:
            self.arm(conn)
            conn.execute("UPDATE scheduler_control SET paused=true")
        self.assertEqual(self.tick(), ("blocked", None))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=false")
            conn.execute("UPDATE inference_runtime SET enabled=false")
        self.assertEqual(self.tick(), ("blocked", None))

    def test_restricted_caller_and_exact_prompt(self):
        with psycopg.connect(self.dsn) as conn:
            self.arm(conn)
            role = "discovery_"+uuid4().hex
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                sql.Identifier(self.schema), sql.Identifier(role)))
            self.assertFalse(conn.execute(
                "SELECT has_function_privilege(%s,'penny_discovery_plan()','EXECUTE')",
                (role,)).fetchone()[0])
            conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_discovery_plan() TO {}").format(
                sql.Identifier(role)))
            self.assertFalse(conn.execute(
                "SELECT has_table_privilege(%s,'discovery_planner_permit','UPDATE')",
                (role,)).fetchone()[0])
            self.assertFalse(conn.execute(
                "SELECT has_table_privilege(%s,'work_task','INSERT')",
                (role,)).fetchone()[0])
            conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            status, task = conn.execute("SELECT * FROM penny_discovery_plan()").fetchone()
            self.assertEqual(status, "accept")
            self.assertEqual(conn.execute("SELECT * FROM penny_discovery_plan()").fetchone(),
                             ("busy", None))
            conn.execute("RESET ROLE")
            row = conn.execute("SELECT payload,member_id FROM work_task WHERE id=%s",
                               (task,)).fetchone()
            self.assertEqual(row, (PROMPT+json.dumps(MICRO_BRIEF, ensure_ascii=False), None))
            self.assertEqual(conn.execute(
                "SELECT requested_by FROM business_draft_task WHERE task_id=%s",
                (task,)).fetchone(), (self.reviewer,))
            for table in ("business_opportunity", "business_memory", "business_draft_candidate"):
                self.assertEqual(conn.execute(sql.SQL("SELECT count(*) FROM {}").format(
                    sql.Identifier(table))).fetchone()[0], 0)
            conn.rollback()

    def test_concurrent_ticks_admit_one(self):
        with psycopg.connect(self.dsn) as conn:
            self.arm(conn)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _: self.tick(), range(3)))
        self.assertEqual(sorted(r[0] for r in results), ["accept", "busy", "busy"])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM business_draft_task").fetchone()[0], 1)

    def test_manual_discovery_uses_same_daily_key(self):
        receipt = plan_discovery(self.dsn, reviewer_id=self.reviewer, confirmed=True)
        self.assertEqual(receipt.status, "accept")
        with psycopg.connect(self.dsn) as conn:
            self.arm(conn)
            # Synthetic terminal state only; no generated result or review.
            conn.execute("UPDATE work_task SET state='failed' WHERE id=%s", (receipt.task_id,))
        self.assertEqual(self.tick(), ("day_already_requested", None))

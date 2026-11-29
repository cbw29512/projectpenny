"""Rehearse actual discovery provisioning without widening learning access."""
import time
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from database_fixture import DSN, migration_paths


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class DiscoveryProvisionTests(unittest.TestCase):
    def test_discovery_and_learning_roles_are_separate(self):
        names = ("penny_rehearsal", "penny_inference", "penny_kiosk",
                 "penny_learning_owner", "penny_learning_planner",
                 "penny_discovery_owner", "penny_discovery_planner")
        db = "penny_upgrade_" + time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        with psycopg.connect(DSN, autocommit=True) as admin:
            self.assertEqual(admin.info.dbname, "penny_test")
            self.assertIsNone(admin.execute(
                "SELECT 1 FROM pg_roles WHERE rolname=ANY(%s)", (list(names),)).fetchone())
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(db)))
            try:
                for name in names[:3]:
                    admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(name)))
                dsn = make_conninfo(DSN, dbname=db, options="-c search_path=public")
                with psycopg.connect(dsn, autocommit=True) as conn:
                    for path in migration_paths():
                        conn.execute(path.read_text())
                    conn.execute("UPDATE inference_runtime SET enabled=true")
                    conn.execute(Path("deployment/learning/provision.sql").read_text())
                    conn.execute(Path("deployment/discovery/provision.sql").read_text())
                    for role, own, other in (
                        ("penny_learning_planner", "penny_learning_plan()", "penny_discovery_plan()"),
                        ("penny_discovery_planner", "penny_discovery_plan()", "penny_learning_plan()"),
                    ):
                        self.assertTrue(conn.execute(
                            "SELECT has_function_privilege(%s,%s,'EXECUTE')",
                            (role, own)).fetchone()[0])
                        self.assertFalse(conn.execute(
                            "SELECT has_function_privilege(%s,%s,'EXECUTE')",
                            (role, other)).fetchone()[0])
                        self.assertFalse(conn.execute(
                            "SELECT has_database_privilege(%s,current_database(),'TEMP')",
                            (role,)).fetchone()[0])
                    self.assertFalse(conn.execute(
                        "SELECT rolcanlogin FROM pg_roles WHERE rolname='penny_discovery_planner'"
                    ).fetchone()[0])
                    self.assertFalse(conn.execute(
                        "SELECT has_column_privilege('penny_discovery_owner','task_outcome','result','SELECT')"
                    ).fetchone()[0])
                    self.assertTrue(conn.execute(
                        "SELECT has_table_privilege('penny_rehearsal','discovery_planner_permit','INSERT')"
                    ).fetchone()[0])
                    conn.execute("SET ROLE penny_discovery_planner")
                    try:
                        self.assertEqual(conn.execute("SELECT * FROM penny_discovery_plan()").fetchone(),
                                         ("permit_required", None))
                        for query in ("SELECT * FROM work_task",
                                      "SELECT * FROM discovery_planner_permit",
                                      "SELECT * FROM penny_learning_plan()"):
                            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                                conn.execute(query)
                    finally:
                        conn.execute("RESET ROLE")
                    now = int(time.time())
                    reviewer = uuid4()
                    conn.execute("INSERT INTO discovery_planner_permit VALUES(true,%s,%s,%s)",
                                 (reviewer, now-1, now+600))
                    conn.execute("SET ROLE penny_discovery_planner")
                    try:
                        outcome, task = conn.execute("SELECT * FROM penny_discovery_plan()").fetchone()
                        self.assertEqual(outcome, "accept")
                    finally:
                        conn.execute("RESET ROLE")
                    self.assertEqual(conn.execute(
                        "SELECT requested_by FROM business_draft_task WHERE task_id=%s",
                        (task,)).fetchone(), (reviewer,))
                    conn.execute("DELETE FROM discovery_planner_permit")
                    conn.execute("SET ROLE penny_discovery_planner")
                    try:
                        self.assertEqual(conn.execute("SELECT * FROM penny_discovery_plan()").fetchone(),
                                         ("permit_required", None))
                    finally:
                        conn.execute("RESET ROLE")
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
                for name in reversed(names):
                    admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(name)))

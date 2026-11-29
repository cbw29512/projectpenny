"""Run the actual provisioning script in a disposable database."""
import time
import unittest
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from database_fixture import DSN, migration_paths


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class LearningProvisionTests(unittest.TestCase):
    def test_provision_and_effective_permissions(self):
        with psycopg.connect(DSN,autocommit=True) as admin:
            self.assertEqual(admin.info.dbname,"penny_test")
            names=("penny_rehearsal","penny_inference","penny_kiosk",
                   "penny_learning_owner","penny_learning_planner")
            self.assertIsNone(admin.execute("SELECT 1 FROM pg_roles WHERE rolname=ANY(%s)",
                                            (list(names),)).fetchone())
            db="penny_upgrade_"+time.strftime("%Y%m%d_%H%M%S",time.gmtime())
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(db)))
            try:
                for name in names[:3]:
                    admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(name)))
                dsn=make_conninfo(DSN,dbname=db,options="-c search_path=public")
                with psycopg.connect(dsn,autocommit=True) as conn:
                    for path in migration_paths():
                        conn.execute(path.read_text())
                    conn.execute("UPDATE inference_runtime SET enabled=true")
                    conn.execute(Path("deployment/learning/provision.sql").read_text())
                    self.assertFalse(conn.execute("""SELECT rolcanlogin FROM pg_roles
                        WHERE rolname='penny_learning_planner'""").fetchone()[0])
                    for role,expected in (("penny_learning_planner",False),("penny_inference",True)):
                        self.assertEqual(conn.execute("""SELECT has_database_privilege(
                            %s,current_database(),'TEMP')""",(role,)).fetchone()[0],expected)
                    self.assertTrue(conn.execute("""SELECT has_table_privilege(
                        'penny_rehearsal','learning_planner_permit','INSERT')""").fetchone()[0])
                    self.assertFalse(conn.execute("""SELECT has_table_privilege(
                        'penny_learning_planner','learning_planner_permit','SELECT,INSERT,UPDATE,DELETE')""").fetchone()[0])
                    conn.execute("SET ROLE penny_learning_planner")
                    try:
                        self.assertEqual(conn.execute("SELECT * FROM public.penny_learning_plan()").fetchone(),
                                         ("permit_required",None))
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                            conn.execute("SELECT * FROM public.work_task")
                    finally:
                        conn.execute("RESET ROLE")
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
                for name in reversed(names):
                    admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(name)))

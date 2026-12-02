"""Exercise the actual new-table grants in a disposable protected database."""
import time
import unittest
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from database_fixture import DSN, migration_paths


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ShopProvisionTests(unittest.TestCase):
    def test_only_operator_receives_shop_grants(self):
        names = ("penny_rehearsal", "penny_inference", "penny_kiosk",
                 "penny_learning_planner", "penny_discovery_planner")
        db = "penny_upgrade_" + time.strftime("%Y%m%d_%H%M%S", time.gmtime())
        with psycopg.connect(DSN, autocommit=True) as admin:
            self.assertEqual(admin.info.dbname, "penny_test")
            self.assertIsNone(admin.execute(
                "SELECT 1 FROM pg_roles WHERE rolname=ANY(%s)", (list(names),)).fetchone())
            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(db)))
            try:
                for name in names:
                    admin.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(name)))
                dsn = make_conninfo(DSN, dbname=db, options="-c search_path=public")
                with psycopg.connect(dsn, autocommit=True) as conn:
                    for path in migration_paths():
                        conn.execute(path.read_text())
                    provision = Path("deployment/shop/provision.sql").read_text()
                    conn.execute(provision)
                    for table in ("sticker_listing_version", "shop_edit_task",
                                  "shop_edit_applied", "shop_edit_permit"):
                        for privilege in ("SELECT", "INSERT"):
                            self.assertTrue(conn.execute(
                                "SELECT has_table_privilege(%s,%s,%s)",
                                (names[0], table, privilege)).fetchone()[0])
                        for privilege in ("UPDATE", "DELETE"):
                            self.assertEqual(conn.execute(
                                "SELECT has_table_privilege(%s,%s,%s)",
                                (names[0], table, privilege)).fetchone()[0],
                                table == "shop_edit_permit")
                        for role in names[1:]:
                            self.assertFalse(conn.execute(
                                "SELECT has_table_privilege(%s,%s,'SELECT,INSERT,UPDATE,DELETE')",
                                (role, table)).fetchone()[0])
                    # Exercise the actual preview reads as the non-owner.
                    conn.execute("SET ROLE penny_rehearsal")
                    try:
                        conn.execute("""SELECT p.*,w.preview_id AS withdrawn
                            FROM workshop_preview p LEFT JOIN workshop_preview_withdrawal w
                            ON w.preview_id=p.id LIMIT 1""").fetchall()
                        conn.execute("""SELECT count(*),sum(f.usefulness),
                            count(*) FILTER (WHERE f.purchase_interest='yes')
                            FROM workshop_feedback f JOIN workshop_feedback_review r
                            ON r.feedback_id=f.id WHERE f.preview_id IS NOT NULL
                            AND r.preview_sha256=f.preview_sha256 AND r.verdict='eligible'
                            AND f.withdrawn_at IS NULL""").fetchone()
                        conn.execute("""SELECT task_id,format_version,content,
                            content_sha256,result_sha256 FROM workshop_artifact
                            LIMIT 1""").fetchall()
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                            conn.execute("SELECT member_id FROM workshop_feedback")
                    finally:
                        conn.execute("RESET ROLE")
                    # A stray default/inherited grant must block provisioning.
                    conn.execute("GRANT SELECT ON shop_edit_task TO penny_inference")
                    with self.assertRaises(psycopg.errors.RaiseException):
                        conn.execute(provision)
                    conn.execute("ROLLBACK")
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(db)))
                for name in reversed(names):
                    admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(name)))

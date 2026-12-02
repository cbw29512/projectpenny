"""Reproduce split view ownership without widening the kiosk reader grant."""
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from database_fixture import DSN, DatabaseFixture


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class KioskRankOwnershipTests(DatabaseFixture):
    def test_snapshot_owner_gets_dependency_not_reader(self):
        owner="snapshot_"+uuid4().hex
        reader="reader_"+uuid4().hex
        with psycopg.connect(self.dsn) as conn:
            try:
                for role in (owner,reader):
                    conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
                    conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                        sql.Identifier(self.schema),sql.Identifier(role)))
                conn.execute(sql.SQL("GRANT CREATE ON SCHEMA {} TO {}").format(
                    sql.Identifier(self.schema),sql.Identifier(owner)))
                # Fixture-only: model the existing projection owner's access
                # to its original dependencies, excluding the new nested view.
                conn.execute(sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {}").format(
                    sql.Identifier(self.schema),sql.Identifier(owner)))
                conn.execute(sql.SQL("ALTER VIEW kiosk_snapshot OWNER TO {}").format(sql.Identifier(owner)))
                conn.execute(sql.SQL("REVOKE SELECT ON business_performance_rank FROM {}").format(sql.Identifier(owner)))
                conn.execute(sql.SQL("GRANT SELECT ON kiosk_snapshot TO {}").format(sql.Identifier(reader)))
                body=Path("migrations/080_kiosk_rank_owner.sql").read_text()
                body=body.removeprefix("BEGIN;\n").removesuffix("COMMIT;\n")
                conn.execute(body)
                conn.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(reader)))
                self.assertTrue(conn.execute("SELECT snapshot ? 'business_rank' FROM kiosk_snapshot").fetchone()[0])
                self.assertFalse(conn.execute("SELECT has_table_privilege(current_user,'business_performance_rank','SELECT')").fetchone()[0])
                self.assertFalse(conn.execute("SELECT has_table_privilege(current_user,'business_rank_lineage','SELECT')").fetchone()[0])
            finally:
                # Roll back role creation and all fixture-specific grants.
                conn.rollback()

"""Split routine ownership repair never widens the inference caller ACL."""
import unittest
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg import sql
from database_fixture import DSN,DatabaseFixture


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class LearningOwnerTests(DatabaseFixture):
    def test_dependency_grants_only_to_existing_routine_owner(self):
        owner="routine_"+uuid4().hex
        worker="worker_"+uuid4().hex
        with psycopg.connect(self.dsn) as conn:
            try:
                for role in (owner,worker):
                    conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
                    conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                        sql.Identifier(self.schema),sql.Identifier(role)))
                conn.execute(sql.SQL("GRANT CREATE ON SCHEMA {} TO {}").format(
                    sql.Identifier(self.schema),sql.Identifier(owner)))
                for signature in ("penny_inference_complete_draft(uuid,uuid,uuid,text)",
                                  "penny_inference_claim(uuid)",
                                  "penny_inference_business_recall(uuid,uuid,uuid)"):
                    conn.execute(sql.SQL("ALTER FUNCTION "+signature+" OWNER TO {}").format(sql.Identifier(owner)))
                    conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION "+signature+" TO {}").format(sql.Identifier(worker)))
                body=Path("migrations/088_learning_routine_owners.sql").read_text()
                conn.execute(body.removeprefix("BEGIN;\n").removesuffix("COMMIT;\n"))
                for relation,privilege in (("workshop_sticker_candidate","INSERT"),
                    ("business_followup_source","SELECT"),("experiment_learning","SELECT"),
                    ("business_rank_lineage","SELECT")):
                    self.assertTrue(conn.execute("SELECT has_table_privilege(%s,%s,%s)",
                        (owner,relation,privilege)).fetchone()[0])
                    self.assertFalse(conn.execute("SELECT has_table_privilege(%s,%s,%s)",
                        (worker,relation,privilege)).fetchone()[0])
                self.assertFalse(conn.execute("SELECT has_table_privilege(%s,'business_memory','UPDATE')",
                    (owner,)).fetchone()[0])
            finally:
                conn.rollback()

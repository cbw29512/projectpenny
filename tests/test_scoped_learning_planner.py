"""Disposable database coverage for the restricted learning entrypoint."""
import time
import unittest
from hashlib import sha256
from uuid import uuid4

import psycopg
from psycopg import sql

from database_fixture import DSN, DatabaseFixture
from penny.business.review import advance
from penny.business.state import Action, Category, Metric
from penny.business.store import stage


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ScopedLearningPlannerTests(DatabaseFixture):
    def test_permit_and_single_admission(self):
        reviewer = uuid4()
        evidence = b"synthetic planner fixture"
        now = int(time.time())
        opportunity = stage(self.dsn, source_ref="planner-test", category=Category.DIGITAL_PRODUCT,
            title="Private trial", hypothesis="Not included in lesson prompt",
            metric=Metric.PROTOTYPE_CHECKS_PASSED, target=5, duration_seconds=600,
            additional_cash_cents=0, evidence_ref="private:test", evidence=evidence,
            reviewer_id=reviewer, review_until=now+3600).entry_id
        args = dict(expected_proposal_sha256=sha256(evidence).hexdigest(),
            evidence_ref="private:test", evidence=evidence, reviewer_id=reviewer, confirmed=True)
        for action in (Action.APPROVE, Action.START, Action.STOP):
            self.assertTrue(advance(self.dsn, opportunity, action=action, **args))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
            self.assertEqual(conn.execute("SELECT * FROM penny_learning_plan()").fetchone(),
                             ("permit_required", None))
            conn.execute("INSERT INTO learning_planner_permit VALUES(true,%s,%s,%s)",
                         (reviewer, now-1, now+600))
            role = "planner_"+uuid4().hex
            try:
                conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
                conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                    sql.Identifier(self.schema),sql.Identifier(role)))
                self.assertFalse(conn.execute("SELECT has_function_privilege(%s,'penny_learning_plan()','EXECUTE')",
                                             (role,)).fetchone()[0])
                conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_learning_plan() TO {}").format(
                    sql.Identifier(role)))
                self.assertFalse(conn.execute("SELECT has_table_privilege(%s,'work_task','INSERT')",
                                             (role,)).fetchone()[0])
                self.assertFalse(conn.execute("SELECT has_table_privilege(%s,'learning_planner_permit','UPDATE')",
                                             (role,)).fetchone()[0])
                conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
                status, task = conn.execute("SELECT * FROM penny_learning_plan()").fetchone()
                self.assertEqual(status,"accept")
                self.assertEqual(conn.execute("SELECT * FROM penny_learning_plan()").fetchone(),
                                 ("busy",None))
                conn.execute("RESET ROLE")
                row = conn.execute("SELECT payload FROM work_task WHERE id=%s",(task,)).fetchone()
                self.assertIn('"stopped"',row[0])
                self.assertNotIn("Not included in lesson prompt",row[0])
                self.assertEqual(conn.execute("SELECT reviewer_id FROM experiment_learning WHERE task_id=%s",
                                             (task,)).fetchone()[0],reviewer)
                self.assertEqual(conn.execute("SELECT count(*) FROM business_memory").fetchone()[0],0)
                conn.execute("DELETE FROM learning_planner_permit")
                self.assertEqual(conn.execute("SELECT * FROM penny_learning_plan()").fetchone(),
                                 ("permit_required",None))
            finally:
                conn.rollback()

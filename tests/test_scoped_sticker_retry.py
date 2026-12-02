"""The scoped executor can queue one verified correction, never arbitrary work."""
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.sticker_cycle_authority import arm, revoke
from penny.business.sticker_cycle import permitted_tick
from penny.business.sticker_retry_ticket import prepare_retry
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class ScopedRetryTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def test_scoped_retry_and_normal_renderer_interoperate(self):
        parent,brain,artifact = self.prepare()
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        permit = arm(self.dsn,parent,target,digest=artifact["content_sha256"],
                     reviewer=uuid4(),seconds=300,confirmed=True)
        self.assertIsNotNone(permit)
        self.assertFalse(prepare_retry(self.dsn,permit,confirmed=True))
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"redesign_queued")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertTrue(prepare_retry(self.dsn,permit,confirmed=True))
        self.assertTrue(prepare_retry(self.dsn,permit,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            role = "retry_executor_"+uuid4().hex
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                sql.Identifier(self.schema),sql.Identifier(role)))
            self.assertFalse(conn.execute("SELECT has_function_privilege(%s,'penny_sticker_cycle_request_retry()','EXECUTE')",
                                          (role,)).fetchone()[0])
            conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_sticker_cycle_request_retry() TO {}").format(
                sql.Identifier(role)))
            for table in ("work_task","sticker_cycle_permit","sticker_cycle_retry_ticket",
                          "workshop_sticker_artifact","vault_entry"):
                self.assertFalse(conn.execute("SELECT has_table_privilege(%s,%s,'SELECT,INSERT,UPDATE,DELETE')",
                                              (role,table)).fetchone()[0])
            conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            status,task = conn.execute("SELECT * FROM penny_sticker_cycle_request_retry()").fetchone()
            self.assertEqual(status,"accept")
            self.assertEqual(conn.execute("SELECT * FROM penny_sticker_cycle_request_retry()").fetchone(),
                             ("already_requested",task))
            conn.execute("RESET ROLE")
            conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        result = permitted_tick(self.dsn,permit)
        self.assertEqual(result["status"],"awaiting_quality_review")
        self.assertEqual(result["task_id"],str(task))
        self.assertTrue(revoke(self.dsn,permit.permit_id,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT * FROM penny_sticker_cycle_request_retry()").fetchone(),
                             ("permit_required",None))
            self.assertEqual(conn.execute("SELECT count(*) FROM sticker_cycle_retry_ticket").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_task").fetchone()[0],3)

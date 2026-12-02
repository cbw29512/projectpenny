"""Verify the restricted status boundary against real durable product state."""
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.sticker_cycle_authority import arm, revoke
from penny.business.sticker_cycle import permitted_tick
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class ScopedStickerStatusTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def status(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT * FROM penny_sticker_cycle_status()").fetchone()

    def test_permitted_phases_and_read_only_caller(self):
        parent,brain,artifact = self.prepare()
        self.assertEqual(self.status(),("permit_required",None))
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        permit = arm(self.dsn,parent,target,digest=artifact["content_sha256"],
                     reviewer=uuid4(),seconds=300,confirmed=True)
        self.assertIsNotNone(permit)
        self.assertEqual(self.status(),("redesign_not_requested",None))
        with psycopg.connect(self.dsn) as conn:
            role = "sticker_reader_"+uuid4().hex
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                sql.Identifier(self.schema),sql.Identifier(role)))
            self.assertFalse(conn.execute("SELECT has_function_privilege(%s,'penny_sticker_cycle_status()','EXECUTE')",
                                          (role,)).fetchone()[0])
            conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_sticker_cycle_status() TO {}").format(
                sql.Identifier(role)))
            for table, privilege in (("work_task","SELECT,INSERT"),
                    ("sticker_cycle_permit","SELECT,UPDATE,DELETE"),
                    ("workshop_sticker_artifact","SELECT,INSERT"),
                    ("vault_entry","SELECT,INSERT")):
                self.assertFalse(conn.execute("SELECT has_table_privilege(%s,%s,%s)",
                                              (role,table,privilege)).fetchone()[0])
            conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            self.assertEqual(conn.execute("SELECT * FROM penny_sticker_cycle_status()").fetchone(),
                             ("redesign_not_requested",None))
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                conn.execute("SELECT * FROM work_task")
            conn.rollback()
        first = permitted_tick(self.dsn,permit)
        self.assertEqual(first["status"],"redesign_queued")
        self.assertEqual(self.status()[0],"waiting")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(self.status()[0],"redesign_result_ready")
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"correction_queued")
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(self.status()[0],"correction_result_ready")
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"awaiting_quality_review")
        self.assertEqual(self.status()[0],"artifact_staged")
        self.assertTrue(revoke(self.dsn,permit.permit_id,confirmed=True))
        self.assertEqual(self.status(),("permit_required",None))

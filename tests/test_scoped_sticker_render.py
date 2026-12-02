"""Restricted staging consumes exact trusted bytes; never quality approval."""
import unittest
from uuid import uuid4

import psycopg
from psycopg import sql

from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.sticker_cycle_authority import arm, revoke
from penny.business.sticker_cycle import permitted_tick
from penny.business.sticker_render_ticket import prepare_render
from penny.business.sticker_sheet import render_sticker_sheet
from penny.business.sticker_quality import inspect_private
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class ScopedRenderTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def setup_cycle(self):
        parent,brain,artifact = self.prepare()
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        permit = arm(self.dsn,parent,target,digest=artifact["content_sha256"],
                     reviewer=uuid4(),seconds=300,confirmed=True)
        self.assertIsNotNone(permit)
        return brain,permit

    def stage(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT * FROM penny_sticker_cycle_stage_artwork()").fetchone()

    def test_restricted_staging_and_exact_replay(self):
        brain,permit = self.setup_cycle()
        self.assertEqual(self.stage(),("ticket_required",None))
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"redesign_queued")
        self.assertFalse(prepare_render(self.dsn,permit,confirmed=True))
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertFalse(prepare_render(self.dsn,permit))
        self.assertTrue(prepare_render(self.dsn,permit,confirmed=True))
        self.assertTrue(prepare_render(self.dsn,permit,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            role = "render_executor_"+uuid4().hex
            conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
                sql.Identifier(self.schema),sql.Identifier(role)))
            self.assertFalse(conn.execute("SELECT has_function_privilege(%s,'penny_sticker_cycle_stage_artwork()','EXECUTE')",
                                          (role,)).fetchone()[0])
            conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION penny_sticker_cycle_stage_artwork() TO {}").format(
                sql.Identifier(role)))
            for table in ("work_task","sticker_cycle_permit","sticker_cycle_render_ticket",
                          "workshop_sticker_artifact","sticker_quality_review","vault_entry"):
                self.assertFalse(conn.execute("SELECT has_table_privilege(%s,%s,'SELECT,INSERT,UPDATE,DELETE')",
                                              (role,table)).fetchone()[0])
            conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            status,task = conn.execute("SELECT * FROM penny_sticker_cycle_stage_artwork()").fetchone()
            self.assertEqual(status,"staged_private_artwork")
            self.assertEqual(conn.execute("SELECT * FROM penny_sticker_cycle_stage_artwork()").fetchone(),
                             ("already_staged",task))
            conn.execute("RESET ROLE")
            conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
        inspected = inspect_private(self.dsn,task)
        self.assertEqual(inspected["quality_status"],"unreviewed")
        self.assertEqual(inspected["artifact"]["content"],render_sticker_sheet(fixture.NEW))
        self.assertFalse(inspected["commercial_release_authorized"])
        self.assertTrue(revoke(self.dsn,permit.permit_id,confirmed=True))
        self.assertEqual(self.stage(),("permit_required",None))

    def test_rejected_or_revoked_work_cannot_stage(self):
        brain,permit = self.setup_cycle()
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"redesign_queued")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertFalse(prepare_render(self.dsn,permit,confirmed=True))
        self.assertEqual(self.stage(),("ticket_required",None))
        self.assertEqual(permitted_tick(self.dsn,permit)["status"],"correction_queued")
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertTrue(prepare_render(self.dsn,permit,confirmed=True))
        self.assertTrue(revoke(self.dsn,permit.permit_id,confirmed=True))
        self.assertEqual(self.stage(),("permit_required",None))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_sticker_artifact").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM sticker_cycle_render_ticket").fetchone()[0],0)

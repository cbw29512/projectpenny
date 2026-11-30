"""Controller recovery and bounded progression using the real durable queue."""
import unittest
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.sticker_cycle import tick
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class StickerCycleTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def setup_cycle(self):
        parent,brain,artifact = self.prepare()
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        args = dict(expected_sha256=artifact["content_sha256"], reviewer_id=uuid4(),
                    confirmed=True)
        def step(**overrides):
            return tick(self.dsn,parent,target,**(args|overrides))
        return brain,step

    def test_restart_resumes_correction_and_review(self):
        brain,step = self.setup_cycle()
        self.assertEqual(step(confirmed=False)["status"],"denied")
        self.assertEqual(step(expected_sha256="0"*64)["status"],"source_unavailable")
        first = step()
        self.assertEqual(first["status"],"redesign_queued")
        self.assertEqual(step()["task_id"],first["task_id"])
        self.assertEqual(step()["status"],"waiting")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        second = step()
        self.assertEqual(second["status"],"correction_queued")
        self.assertNotEqual(second["task_id"],first["task_id"])
        self.assertEqual(step()["status"],"waiting")
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        reviewed = step()
        self.assertEqual(reviewed["status"],"awaiting_quality_review")
        self.assertEqual(reviewed,step())
        self.assertFalse(reviewed["commercial_release_authorized"])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_task").fetchone()[0],3)
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_sticker_artifact").fetchone()[0],2)

    def test_rejected_correction_is_terminal(self):
        brain,step = self.setup_cycle()
        self.assertEqual(step()["status"],"redesign_queued")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(step()["status"],"correction_queued")
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(step()["status"],"correction_rejected")
        self.assertEqual(step()["status"],"correction_rejected")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_task").fetchone()[0],3)
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_sticker_artifact").fetchone()[0],1)

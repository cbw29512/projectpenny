"""A rejected redesign gets exactly one correction, never unlimited retries."""
import unittest
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.sticker_quality_revision import submit_quality_revision
from penny.business.sticker_quality_retry import submit_quality_retry, retry_candidate
from penny.business.sticker_workshop import render_private
from penny.runtime.inference import inference_tick


class RetryValidationTests(unittest.TestCase):
    def test_simplified_contract(self):
        self.assertTrue(retry_candidate(fixture.NEW, stickers.RAW))
        self.assertFalse(retry_candidate(fixture.BAD, stickers.RAW))
        self.assertFalse(retry_candidate(fixture.NEW.replace("Debug tomorrow", "Debug * now"),
                                         stickers.RAW))


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class RetryIntegrationTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def test_one_correction_for_rejected_outcome(self):
        parent, brain, artifact = self.prepare()
        reviewer = uuid4()
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        args = dict(expected_sha256=artifact["content_sha256"], reviewer_id=reviewer, confirmed=True)
        self.assertEqual(submit_quality_retry(self.dsn,parent,target,**args).status,
                         "retry_unavailable")
        first = submit_quality_revision(self.dsn,parent,**args)
        self.assertEqual(first.status, "accept")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertIsNone(render_private(self.dsn,first.task_id,confirmed=True))
        self.assertEqual(submit_quality_retry(self.dsn,parent,target,
            **(args|{"reviewer_id":uuid4()})).status,"retry_unavailable")
        retry = submit_quality_retry(self.dsn,parent,target,**args)
        self.assertEqual(retry.status,"accept")
        self.assertNotEqual(retry.task_id,first.task_id)
        self.assertTrue(submit_quality_retry(self.dsn,parent,target,**args).replayed)
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertIsNotNone(render_private(self.dsn,retry.task_id,confirmed=True))
        replay = submit_quality_retry(self.dsn,parent,target,**args)
        self.assertTrue(replay.replayed)
        self.assertEqual(replay.task_id,retry.task_id)
        with psycopg.connect(self.dsn) as conn:
            for table,n in (("workshop_task",3),("workshop_sticker_artifact",2),
                            ("workshop_feedback",0),("vault_entry",0)):
                self.assertEqual(conn.execute("SELECT count(*) FROM "+table).fetchone()[0],n)

    def test_valid_first_attempt_cannot_unlock_retry(self):
        parent, brain, artifact = self.prepare()
        args = dict(expected_sha256=artifact["content_sha256"], reviewer_id=uuid4(), confirmed=True)
        with psycopg.connect(self.dsn) as conn:
            target = conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                  (parent,)).fetchone()[0]
        first = submit_quality_revision(self.dsn,parent,**args)
        self.assertEqual(first.status,"accept")
        brain.generate.return_value = fixture.NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(submit_quality_retry(self.dsn,parent,target,**args).status,
                         "retry_unavailable")

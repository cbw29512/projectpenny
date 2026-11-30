"""Verify genuine private artwork redesign via the existing Workshop queue."""
import json
import unittest
from unittest.mock import Mock
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_workshop as fixture
from penny.business.sticker_quality_revision import submit_quality_revision, quality_candidate
from penny.business.sticker_workshop import render_private
from penny.scheduler.worker import run_once, WorkerResult
from penny.runtime.inference import inference_tick

NEW = json.dumps({"title":"Builder habits","stickers":[
    {"lines":[line],"palette":"ink"} for line in
    ("Ship the idea","Debug tomorrow","Make small bets",
     "Build with purpose","Test your assumptions","Tiny steps count")]})
BAD = NEW.replace("Ship the idea","JUST DO IT")


class QualityCandidateTests(unittest.TestCase):
    def test_reject_unsafe_or_cosmetic_copy(self):
        self.assertTrue(quality_candidate(NEW, fixture.RAW))
        self.assertFalse(quality_candidate(BAD, fixture.RAW))
        self.assertFalse(quality_candidate(NEW, NEW))
        self.assertFalse(quality_candidate(fixture.RAW, NEW))
        self.assertFalse(quality_candidate(NEW.replace("Debug tomorrow","Ship the idea"),
                                           fixture.RAW))


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class QualityRevisionTests(DatabaseFixture):
    start = fixture.StickerWorkshopTests.start

    def prepare(self):
        parent = self.start()
        brain = Mock()
        brain.generate.return_value = fixture.RAW
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        original = render_private(self.dsn,parent,confirmed=True)
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET rest_enabled=false")
            conn.execute("UPDATE inference_runtime SET enabled=true")
        return parent, brain, original

    def test_private_redesign_preserves_parent_and_does_not_fake_feedback(self):
        parent,brain,original = self.prepare()
        args = dict(expected_sha256=original["content_sha256"],
                    reviewer_id=uuid4(),confirmed=True)
        self.assertEqual(submit_quality_revision(self.dsn,parent,
            **(args|{"confirmed":False})).status,"denied")
        self.assertEqual(submit_quality_revision(self.dsn,parent,
            **(args|{"expected_sha256":"0"*64})).status,"source_unavailable")
        r = submit_quality_revision(self.dsn,parent,**args)
        self.assertEqual(r.status,"accept")
        self.assertTrue(submit_quality_revision(self.dsn,parent,**args).replayed)
        brain.generate.return_value = NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        child = render_private(self.dsn,r.task_id,confirmed=True)
        self.assertIsNotNone(child)
        self.assertNotEqual(child["content_sha256"],original["content_sha256"])
        self.assertFalse(child["commercial_release_authorized"])
        self.assertEqual(child["quality_status"],"unreviewed")
        self.assertEqual(render_private(self.dsn,parent,confirmed=True)["content_sha256"],
                         original["content_sha256"])
        with psycopg.connect(self.dsn) as conn:
            for table,n in (("workshop_sticker_artifact",2),("workshop_feedback",0),
                            ("vault_entry",0)):
                self.assertEqual(conn.execute("SELECT count(*) FROM "+table).fetchone()[0],n)

    def test_rejected_design_cannot_render_through_normal_entrypoint(self):
        parent,brain,original = self.prepare()
        r = submit_quality_revision(self.dsn,parent,
            expected_sha256=original["content_sha256"],reviewer_id=uuid4(),confirmed=True)
        self.assertEqual(r.status,"accept")
        brain.generate.return_value = BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertIsNone(render_private(self.dsn,r.task_id,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_sticker_artifact").fetchone()[0],1)

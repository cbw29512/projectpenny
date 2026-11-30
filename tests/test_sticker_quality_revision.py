"""Verify genuine private artwork redesign via the existing Workshop queue."""
import json
import unittest
import time
from hashlib import sha256
from unittest.mock import Mock
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_workshop as fixture
from penny.business.sticker_quality_revision import submit_quality_revision, quality_candidate, followup_ref
from penny.business.sticker_workshop import render_private
from penny.scheduler.worker import run_once, WorkerResult
from penny.runtime.inference import inference_tick
from penny.business.store import stage
from penny.business.review import advance
from penny.business.state import Action, Category, Metric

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

    def test_followup_after_closed_experiment(self):
        parent,brain,original = self.prepare()
        reviewer = uuid4()
        digest = original["content_sha256"]
        with psycopg.connect(self.dsn) as conn:
            source,proof = conn.execute("""SELECT o.id,o.evidence_sha256
                FROM business_opportunity o JOIN workshop_task w
                ON w.opportunity_id=o.id WHERE w.task_id=%s""",(parent,)).fetchone()
        self.assertTrue(advance(self.dsn,source,action=Action.STOP,
            expected_proposal_sha256=proof,evidence_ref="private:stop",
            evidence=b"synthetic closed experiment",reviewer_id=reviewer,confirmed=True))
        args = dict(expected_sha256=digest,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(submit_quality_revision(self.dsn,parent,**args).status,
                         "experiment_unavailable")
        evidence = b"synthetic followup review"
        followup = stage(self.dsn,source_ref=followup_ref(parent,digest),
            category=Category.DIGITAL_PRODUCT,title="Quality followup",
            hypothesis="Review actual new designs",metric=Metric.PROTOTYPE_CHECKS_PASSED,
            target=3,duration_seconds=600,additional_cash_cents=0,
            evidence_ref="private:followup",evidence=evidence,reviewer_id=reviewer,
            review_until=int(time.time())+3600).entry_id
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,followup,action=action,
                expected_proposal_sha256=sha256(evidence).hexdigest(),
                evidence_ref="private:followup-review",evidence=evidence,
                reviewer_id=reviewer,confirmed=True))
        self.assertEqual(submit_quality_revision(self.dsn,parent,
            **(args|{"reviewer_id":uuid4()}),followup_opportunity_id=followup).status,
            "followup_unavailable")
        r = submit_quality_revision(self.dsn,parent,**args,followup_opportunity_id=followup)
        self.assertEqual(r.status,"accept")
        brain.generate.return_value = NEW
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertIsNotNone(render_private(self.dsn,r.task_id,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT opportunity_id FROM workshop_task WHERE task_id=%s",
                                          (r.task_id,)).fetchone()[0],followup)
            self.assertEqual(conn.execute("SELECT action FROM business_experiment_event WHERE opportunity_id=%s ORDER BY sequence DESC LIMIT 1",
                                          (source,)).fetchone()[0],"stopped")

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

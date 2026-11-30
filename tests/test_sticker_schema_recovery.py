"""Reproduce the actual schema error and prove bounded evidence-based recovery."""
import json
import time
import unittest
from hashlib import sha256
from uuid import uuid4

import psycopg
from database_fixture import DSN, DatabaseFixture
import test_sticker_quality_revision as fixture
import test_sticker_workshop as stickers
from penny.business.state import Action, Category, Metric
from penny.business.store import stage
from penny.business.review import advance
from penny.business.sticker_quality_revision import followup_ref, submit_quality_revision
from penny.business.sticker_quality_retry import submit_quality_retry
from penny.business.sticker_schema_recovery import submit_schema_recovery, recovery_candidate
from penny.business.sticker_diagnostics import rejection_codes
from penny.business.sticker_lesson import report
from penny.business.mentor_proposal import propose, rehearse
from penny.business.sticker_workshop import render_private
from penny.runtime.inference import inference_tick

# Reproduce the shape and length errors in the real rejected response.
MALFORMED = json.dumps({"title":"Code and Coffee","stickers":[
    {"lines":line,"palette":"ink"} for line in
    ("Debugging is 90% coffee","Ship it then sleep","Code is art but paid",
     "No bugs just features","Write clean think lean","Done is better than perfect")]})
VALID = json.dumps({"title":"Maker habits","stickers":[
    {"lines":[line],"palette":"ink"} for line in
    ("Ship small","Test first","Make a sketch","Learn by making","Keep it simple","Build a habit")]})


class SchemaDiagnosticTests(unittest.TestCase):
    def test_real_failure_shape(self):
        self.assertEqual(rejection_codes(MALFORMED,stickers.RAW),
            ("lines_must_be_array","phrase_characters","phrase_length"))
        self.assertTrue(recovery_candidate(VALID,stickers.RAW))
        self.assertFalse(recovery_candidate(MALFORMED,stickers.RAW))
        self.assertFalse(recovery_candidate(VALID.replace("Ship small","Ship 123"),stickers.RAW))
        self.assertFalse(recovery_candidate(VALID.replace("Ship small","Just do it"),stickers.RAW))


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class SchemaRecoveryTests(DatabaseFixture):
    start = stickers.StickerWorkshopTests.start
    prepare = fixture.QualityRevisionTests.prepare

    def test_followup_has_one_explicit_recovery_with_same_quota(self):
        parent,brain,artifact = self.prepare()
        reviewer = uuid4()
        digest = artifact["content_sha256"]
        with psycopg.connect(self.dsn) as conn:
            source,proof = conn.execute("""SELECT o.id,o.evidence_sha256
                FROM business_opportunity o JOIN workshop_task w
                ON w.opportunity_id=o.id WHERE w.task_id=%s""",(parent,)).fetchone()
        self.assertTrue(advance(self.dsn,source,action=Action.STOP,
            expected_proposal_sha256=proof,evidence_ref="private:stop",
            evidence=b"synthetic closed experiment",reviewer_id=reviewer,confirmed=True))
        evidence = b"synthetic schema recovery review"
        target = stage(self.dsn,source_ref=followup_ref(parent,digest),
            category=Category.DIGITAL_PRODUCT,title="Schema recovery",
            hypothesis="Review actual new designs",metric=Metric.PROTOTYPE_CHECKS_PASSED,
            target=3,duration_seconds=600,additional_cash_cents=0,
            evidence_ref="private:followup",evidence=evidence,reviewer_id=reviewer,
            review_until=int(time.time())+3600).entry_id
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,target,action=action,
                expected_proposal_sha256=sha256(evidence).hexdigest(),
                evidence_ref="private:followup-review",evidence=evidence,
                reviewer_id=reviewer,confirmed=True))
        args = dict(expected_sha256=digest,reviewer_id=reviewer,confirmed=True)
        first = submit_quality_revision(self.dsn,parent,followup_opportunity_id=target,**args)
        self.assertEqual(first.status,"accept")
        brain.generate.return_value = fixture.BAD
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        retry = submit_quality_retry(self.dsn,parent,target,**args)
        self.assertEqual(retry.status,"accept")
        brain.generate.return_value = MALFORMED
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertIsNone(render_private(self.dsn,retry.task_id,confirmed=True))
        lesson = report(self.dsn,parent,target,reviewer_id=reviewer)
        self.assertEqual(lesson["observed_failure_codes"],
            ["lines_must_be_array","phrase_characters","phrase_length"])
        self.assertEqual(lesson["recovery"]["status"],"not_requested")
        self.assertFalse(lesson["memory_approved"])
        self.assertNotIn("Debugging",json.dumps(lesson))
        self.assertIsNone(report(self.dsn,parent,target,reviewer_id=uuid4()))
        proposal = propose(self.dsn,parent,target,reviewer_id=reviewer,available=True)
        self.assertEqual(proposal["status"],"mentor_proposed")
        self.assertEqual(proposal["assignment"]["failed_task_id"],str(retry.task_id))
        self.assertEqual(proposal["assignment"]["failed_result_sha256"],
                         sha256(MALFORMED.encode()).hexdigest())
        self.assertEqual(propose(self.dsn,parent,target,reviewer_id=reviewer,
            available=False)["status"],"mentor_unavailable")
        self.assertIsNone(propose(self.dsn,parent,target,reviewer_id=uuid4(),
            available=True)["assignment"])
        advice=rehearse(proposal,{"assignment_id":proposal["assignment"]["assignment_id"],
            "procedure":"Use a fixed array schema.","test_proposal":"Test unseen phrases."})
        self.assertFalse(advice["memory_approved"])
        # Existing rolling cap is three across all experiments, including parent.
        self.assertEqual(submit_schema_recovery(self.dsn,parent,target,
            failed_task=retry.task_id,**args).status,"workshop_quota")
        # Synthetic aging of the original admission only, not a production workaround.
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE work_task SET submitted_at=submitted_at-86401 WHERE id=%s",
                         (parent,))
        self.assertEqual(submit_schema_recovery(self.dsn,parent,target,
            failed_task=uuid4(),**args).status,"recovery_unavailable")
        recovery = submit_schema_recovery(self.dsn,parent,target,failed_task=retry.task_id,**args)
        self.assertEqual(recovery.status,"accept")
        self.assertTrue(submit_schema_recovery(self.dsn,parent,target,
            failed_task=retry.task_id,**args).replayed)
        self.assertEqual(report(self.dsn,parent,target,
            reviewer_id=reviewer)["recovery"]["status"],"queued")
        self.assertEqual(propose(self.dsn,parent,target,reviewer_id=reviewer,
            available=True)["status"],"local_recovery_exists")
        brain.generate.return_value = VALID
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(report(self.dsn,parent,target,
            reviewer_id=reviewer)["recovery"]["status"],"validation_passed")
        data = render_private(self.dsn,recovery.task_id,confirmed=True)
        self.assertIsNotNone(data)
        self.assertFalse(data["commercial_release_authorized"])
        lesson = report(self.dsn,parent,target,reviewer_id=reviewer)
        self.assertEqual(lesson["recovery"]["status"],"private_artwork_staged")
        self.assertEqual(lesson["recovery"]["artifact_sha256"],data["content_sha256"])
        self.assertFalse(lesson["memory_approved"])
        self.assertFalse(lesson["commercial_release_authorized"])
        self.assertEqual(lesson,report(self.dsn,parent,target,reviewer_id=reviewer))
        self.assertIsNone(render_private(self.dsn,retry.task_id,confirmed=True))
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM workshop_task WHERE opportunity_id=%s",
                                          (target,)).fetchone()[0],3)
            self.assertEqual(conn.execute("SELECT result FROM task_outcome WHERE task_id=%s",
                                          (retry.task_id,)).fetchone()[0],MALFORMED)

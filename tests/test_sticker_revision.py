"""A reviewed feedback sample can produce an immutable second edition."""
import json
import time
import unittest
from uuid import uuid4
from unittest.mock import Mock
import psycopg
from database_fixture import DSN
import test_sticker_workshop as fixture
from penny.business.sticker_workshop import render_private
from penny.business.preview import approve,read_preview
from penny.business.revision import revision_basis
from penny.business.sticker_revision import submit_revision
from penny.auth.session import issue_session
from penny.community.feedback import submit_feedback
from penny.community.feedback_review import review_feedback
from penny.scheduler.worker import run_once,WorkerResult


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class StickerRevisionTests(fixture.StickerWorkshopTests):
    def test_second_edition_from_reviewed_feedback(self):
        task=self.start()
        brain=Mock()
        brain.generate.return_value=fixture.RAW
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        original=render_private(self.dsn,task,confirmed=True)
        reviewer=uuid4()
        preview=approve(self.dsn,task,source_ref="cycle-preview",
            artifact_sha256=original["content_sha256"],title="Penny beta",
            preview_text="Reviewed sticker concept",reviewer_id=reviewer,
            evidence_ref="private:preview",evidence=b"synthetic",
            expires_at=int(time.time())+300,confirmed=True).entry_id
        digest=read_preview(self.dsn,preview)["preview_sha256"]
        args=dict(expected_basis_sha256="0"*64,brief="Improve legibility",
                  reviewer_id=reviewer,evidence_ref="private:cycle",
                  evidence=b"synthetic reviewed improvement",confirmed=True)
        self.assertEqual(submit_revision(self.dsn,preview,**args).status,"feedback_unavailable")
        for _ in range(5):
            token=issue_session(self.dsn,uuid4()).token
            vote=submit_feedback(self.dsn,token,preview_id=preview,
                preview_sha256=digest,key="vote",usefulness=4,purchase_interest="maybe")
            self.assertEqual(vote.status,"accepted")
            self.assertTrue(review_feedback(self.dsn,vote.feedback_id,
                expected_preview_sha256=digest,expected_usefulness=4,
                expected_interest="maybe",verdict="eligible",reason="valid_feedback",
                reviewer_id=reviewer))
        args["expected_basis_sha256"]=revision_basis(self.dsn,preview)["basis_sha256"]
        self.assertEqual(submit_revision(self.dsn,preview,**(args|{"confirmed":False})).status,"denied")
        receipt=submit_revision(self.dsn,preview,**args)
        self.assertEqual(receipt.status,"accept")
        self.assertTrue(submit_revision(self.dsn,preview,**args).replayed)
        self.assertEqual(submit_revision(self.dsn,preview,**(args|{"brief":"Different"})).status,"idempotency_conflict")
        brain.generate.return_value=json.dumps(dict(title="Tiny wins",
            stickers=[dict(lines=["BIG PLANS"],palette="copper")]))
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        revised=render_private(self.dsn,receipt.task_id,confirmed=True)
        self.assertNotEqual(revised["content_sha256"],original["content_sha256"])
        self.assertEqual(revised["quality_status"],"unreviewed")
        self.assertEqual(render_private(self.dsn,task,confirmed=True)["content_sha256"],original["content_sha256"])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT parent_task_id FROM sticker_revision").fetchone()[0],task)
            self.assertEqual(conn.execute("SELECT count(*) FROM vault_entry").fetchone()[0],0)

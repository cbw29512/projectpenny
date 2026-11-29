"""Sticker previews reuse the existing version-bound feedback pipeline."""
import time
import unittest
from uuid import uuid4
from unittest.mock import Mock
import psycopg
from database_fixture import DSN
import test_sticker_workshop as fixture
from penny.business.sticker_workshop import render_private
from penny.business.preview import approve,read_preview
from penny.business.sticker_quality import review
from penny.business.sticker_review_state import CRITERIA
from penny.auth.session import issue_session
from penny.community.feedback import submit_feedback
from penny.scheduler.worker import run_once,WorkerResult


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class StickerPreviewTests(fixture.StickerWorkshopTests):
    def test_version_bound_feedback_and_revocation(self):
        task=self.start()
        brain=Mock()
        brain.generate.return_value=fixture.RAW
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        artifact=render_private(self.dsn,task,confirmed=True)
        digest=artifact["content_sha256"]
        reviewer=uuid4()
        args=dict(source_ref="sticker-preview",artifact_sha256=digest,
            title="Penny sticker beta",preview_text="Reviewed text-only concept",
            reviewer_id=reviewer,evidence_ref="private:preview",
            evidence=b"synthetic disclosure review",expires_at=int(time.time())+300,
            confirmed=True)
        self.assertIsNone(approve(self.dsn,task,**(args|{"artifact_sha256":"0"*64})))
        preview_id=approve(self.dsn,task,**args).entry_id
        self.assertTrue(approve(self.dsn,task,**args).replayed)
        p=read_preview(self.dsn,preview_id)
        self.assertNotIn("<svg",str(p))
        self.assertFalse(p["commercial_release_authorized"])
        token=issue_session(self.dsn,uuid4()).token
        vote=dict(preview_id=preview_id,preview_sha256=p["preview_sha256"],
            key="vote",usefulness=5,purchase_interest="maybe")
        self.assertEqual(submit_feedback(self.dsn,token,**vote).status,"accepted")
        self.assertEqual(submit_feedback(self.dsn,token,**(vote|{"key":"new"})).status,"already_rated")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT source_format FROM workshop_preview").fetchone()[0],"sticker-svg-v1")
            self.assertEqual(conn.execute("SELECT count(*) FROM work_task").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM vault_entry").fetchone()[0],0)
        q=dict(expected_content_sha256=digest,reviewer_id=reviewer,
            evidence_ref="private:quality",evidence=b"synthetic",confirmed=True)
        self.assertIsNotNone(review(self.dsn,task,source_ref="quality",checks=dict.fromkeys(CRITERIA,True),revoked=False,**q))
        self.assertIsNotNone(review(self.dsn,task,source_ref="revoke",checks=dict.fromkeys(CRITERIA,False),revoked=True,**q))
        self.assertIsNone(read_preview(self.dsn,preview_id))
        other=issue_session(self.dsn,uuid4()).token
        self.assertEqual(submit_feedback(self.dsn,other,**vote).status,"unavailable")

"""Evidence-bound sticker reviews never grant publication or sales."""
import unittest
from uuid import uuid4
from unittest.mock import Mock
from test_sticker_workshop import StickerWorkshopTests, RAW
from database_fixture import DSN
from penny.business.sticker_workshop import render_private
from penny.business.sticker_quality import review,inspect_private,export_private
from penny.business.sticker_review_state import CRITERIA
from penny.scheduler.worker import run_once,WorkerResult


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class StickerQualityTests(StickerWorkshopTests):
    def test_review_and_terminal_revocation(self):
        task=self.start()
        brain=Mock()
        brain.generate.return_value=RAW
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        artifact=render_private(self.dsn,task,confirmed=True)
        digest=artifact["content_sha256"]
        self.assertEqual(inspect_private(self.dsn,task)["quality_status"],"unreviewed")
        self.assertIsNone(export_private(self.dsn,task,expected_review_id=uuid4(),
                                         expected_content_sha256=digest))
        args=dict(source_ref="sticker-review",expected_content_sha256=digest,
                  checks=dict.fromkeys(CRITERIA,True),revoked=False,
                  reviewer_id=uuid4(),evidence_ref="private:review",
                  evidence=b"synthetic review only",confirmed=True)
        self.assertIsNone(review(self.dsn,task,**(args|{"expected_content_sha256":"0"*64})))
        result=review(self.dsn,task,**args)
        self.assertTrue(review(self.dsn,task,**args).replayed)
        self.assertFalse(inspect_private(self.dsn,task)["commercial_release_authorized"])
        product=export_private(self.dsn,task,expected_review_id=result.entry_id,
                               expected_content_sha256=digest)
        self.assertEqual(product.media_type,"image/svg+xml")
        self.assertTrue(product.filename.endswith(".svg"))
        self.assertEqual(product.content,artifact["content"].encode())
        self.assertIsNotNone(review(self.dsn,task,**(args|{
            "source_ref":"sticker-revoke","revoked":True,"checks":dict.fromkeys(CRITERIA,False)})))
        self.assertEqual(inspect_private(self.dsn,task)["quality_status"],"revoked")
        self.assertIsNone(export_private(self.dsn,task,expected_review_id=result.entry_id,
                                         expected_content_sha256=digest))

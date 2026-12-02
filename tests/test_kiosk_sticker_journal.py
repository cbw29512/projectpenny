"""Sticker development milestones reach the safe local journal, not sales."""
import json
import unittest
from uuid import uuid4
from unittest.mock import Mock
import psycopg
from database_fixture import DSN
from test_sticker_workshop import StickerWorkshopTests, RAW
from penny.business.sticker_workshop import render_private
from penny.business.sticker_quality import review
from penny.business.sticker_review_state import CRITERIA
from penny.scheduler.worker import run_once, WorkerResult


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class StickerJournalTests(StickerWorkshopTests):
    def test_lifecycle_projection(self):
        task=self.start()
        brain=Mock()
        brain.generate.return_value=RAW
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        artifact=render_private(self.dsn,task,confirmed=True)
        args=dict(expected_content_sha256=artifact["content_sha256"],
            reviewer_id=uuid4(),evidence_ref="private:journal",
            evidence=b"PRIVATE_STICKER_REVIEW",confirmed=True)
        for source,checks,revoked in (
            ("failed",dict.fromkeys(CRITERIA,False),False),
            ("passed",dict.fromkeys(CRITERIA,True),False),
            ("revoked",dict.fromkeys(CRITERIA,False),True)):
            self.assertIsNotNone(review(self.dsn,task,source_ref=source,
                checks=checks,revoked=revoked,**args))
        with psycopg.connect(self.dsn) as conn:
            snapshot=conn.execute("SELECT snapshot FROM kiosk_snapshot").fetchone()[0]
        events=snapshot["think_events"]
        statuses={e["status"] for e in events}
        for status in ("sticker_specification_recorded","sticker_prototype_rendered",
                       "sticker_review_failed","sticker_review_passed","sticker_review_revoked"):
            self.assertIn(status,statuses)
        for e in events:
            self.assertEqual(set(e),{"event_id","at","kind","status","title"})
        self.assertNotIn("PRIVATE_STICKER_REVIEW",json.dumps(snapshot))
        self.assertNotIn("<svg",json.dumps(snapshot))
        self.assertIsNone(snapshot["finance"])
        self.assertEqual(snapshot["business_rank"][0]["score"],0)

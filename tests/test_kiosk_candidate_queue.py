"""Command center shows unresolved candidates, not reviewed or promoted ones."""
import json
import unittest
from uuid import uuid4
from unittest.mock import Mock
import psycopg
from database_fixture import DSN, DatabaseFixture
from penny.business.draft_admission import submit_draft
from penny.business.draft_intake import draft_status
from penny.business.draft_disposition import dispose
from penny.scheduler.worker import run_once, WorkerResult


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class KioskCandidateTests(DatabaseFixture):
    def queue(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT snapshot->'candidate_queue' FROM kiosk_snapshot").fetchone()[0]

    def test_pending_and_resolved(self):
        self.assertEqual(self.queue(),{"pending_count":0,"latest_title":None})
        reviewer=uuid4()
        receipt=submit_draft(self.dsn,key="sticker",brief="Explore stickers",reviewer_id=reviewer)
        self.assertEqual(receipt.status,"accept")
        brain=Mock()
        brain.generate.return_value=json.dumps(dict(category="digital_product",title="Sticker idea",
            hypothesis="PRIVATE_TEST",metric="qualified_interest",target=5,
            duration_seconds=600,additional_cash_cents=0))
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        self.assertEqual(self.queue(),{"pending_count":1,"latest_title":"Sticker idea"})
        digest=draft_status(self.dsn,receipt.task_id)["candidate"]["result_sha256"]
        self.assertTrue(dispose(self.dsn,receipt.task_id,digest=digest,disposition="revise",
            reason="Needs evidence",reviewer_id=reviewer,confirmed=True))
        self.assertEqual(self.queue(),{"pending_count":0,"latest_title":None})

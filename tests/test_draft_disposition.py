"""Real queue regression for terminal candidate disposition."""
import json
import unittest
from unittest.mock import Mock
from uuid import uuid4
import psycopg
from database_fixture import DSN, DatabaseFixture
from penny.business.draft_admission import submit_draft
from penny.business.draft_intake import draft_status
from penny.business.draft_disposition import dispose
from penny.business.discovery import plan_discovery
from penny.scheduler.worker import run_once, WorkerResult


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class DispositionTests(DatabaseFixture):
    def test_resolved_candidate_no_longer_blocks(self):
        reviewer=uuid4()
        receipt=submit_draft(self.dsn,key="old",brief="Explore a tool",reviewer_id=reviewer)
        self.assertEqual(receipt.status,"accept")
        brain=Mock()
        brain.generate.return_value=json.dumps(dict(category="software_utility",
            title="Tool",hypothesis="Test a tool",metric="prototype_checks_passed",
            target=5,duration_seconds=600,additional_cash_cents=0))
        self.assertEqual(run_once(self.store,brain),WorkerResult.COMPLETED)
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
        self.assertEqual(plan_discovery(self.dsn,reviewer_id=reviewer,confirmed=True).status,
                         "candidate_review_required")
        digest=draft_status(self.dsn,receipt.task_id)["candidate"]["result_sha256"]
        args=dict(digest=digest,disposition="revise",reason="Revenue model missing",
                  reviewer_id=reviewer,confirmed=True)
        self.assertFalse(dispose(self.dsn,receipt.task_id,**(args|{"digest":"0"*64})))
        self.assertTrue(dispose(self.dsn,receipt.task_id,**args))
        self.assertTrue(dispose(self.dsn,receipt.task_id,**args))
        self.assertFalse(dispose(self.dsn,receipt.task_id,**(args|{"disposition":"rejected"})))
        self.assertEqual(draft_status(self.dsn,receipt.task_id)["status"],"revise")
        self.assertEqual(plan_discovery(self.dsn,reviewer_id=reviewer,confirmed=True).status,"accept")

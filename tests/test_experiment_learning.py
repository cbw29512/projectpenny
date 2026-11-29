"""Actual experiment facts enter quarantine, not automatically trusted memory."""
import json
import time
import unittest
from hashlib import sha256
from uuid import uuid4
from unittest.mock import Mock
import psycopg
from database_fixture import DSN,DatabaseFixture
from penny.business.store import stage
from penny.business.state import Action,Category,Metric
from penny.business.review import advance
from penny.business.experiment_learning import request_lesson
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class ExperimentLearningTests(DatabaseFixture):
    def test_measured_trial_produces_quarantined_lesson(self):
        reviewer=uuid4()
        evidence=b"synthetic trial"
        q=stage(self.dsn,source_ref="learning-trial",category=Category.DIGITAL_PRODUCT,
            title="Sticker experiment",hypothesis="PRIVATE_UNVERIFIED_HYPOTHESIS",
            metric=Metric.PROTOTYPE_CHECKS_PASSED,target=5,duration_seconds=600,
            additional_cash_cents=0,evidence_ref="private:trial",evidence=evidence,
            reviewer_id=reviewer,review_until=int(time.time())+3600).entry_id
        args=dict(expected_proposal_sha256=sha256(evidence).hexdigest(),
            evidence_ref="private:result",evidence=evidence,reviewer_id=reviewer,confirmed=True)
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,q,action=action,**args))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
            active=conn.execute("SELECT id FROM business_experiment_event WHERE action='started'").fetchone()[0]
        self.assertEqual(request_lesson(self.dsn,active,reviewer_id=reviewer,confirmed=True).status,"no_terminal_event")
        self.assertTrue(advance(self.dsn,q,action=Action.MEASURE,
            observed_at=int(time.time()),measured_count=3,**args))
        with psycopg.connect(self.dsn) as conn:
            event=conn.execute("SELECT id FROM business_experiment_event WHERE action='measured'").fetchone()[0]
        self.assertEqual(request_lesson(self.dsn,event,reviewer_id=reviewer).status,"denied")
        result=request_lesson(self.dsn,event,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(result.status,"accept")
        self.assertTrue(request_lesson(self.dsn,event,reviewer_id=reviewer,confirmed=True).replayed)
        self.assertEqual(request_lesson(self.dsn,event,reviewer_id=uuid4(),confirmed=True).status,"idempotency_conflict")
        with psycopg.connect(self.dsn) as conn:
            prompt=conn.execute("SELECT payload FROM work_task WHERE id=%s",(result.task_id,)).fetchone()[0]
            self.assertIn('"measured_count":3',prompt)
            self.assertIn('"target":5',prompt)
            self.assertNotIn("PRIVATE_UNVERIFIED_HYPOTHESIS",prompt)
        brain=Mock()
        brain.generate.return_value=json.dumps(dict(kind="lesson",content="Investigate the two unmet checks."))
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM memory_candidate WHERE source_task_id=%s",(result.task_id,)).fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM business_memory").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT count(*) FROM vault_entry").fetchone()[0],0)

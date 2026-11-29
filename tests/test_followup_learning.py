"""Claim-time lineage recall excludes revoked or unrelated lessons."""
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
from penny.business.followup import plan_followup
from penny.memory.review import approve
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class FollowupLearningTests(DatabaseFixture):
    def test_reviewed_lesson_used_by_followup(self):
        reviewer=uuid4()
        evidence=b"synthetic trial"
        q=stage(self.dsn,source_ref="followup-trial",category=Category.DIGITAL_PRODUCT,
            title="Sticker experiment",hypothesis="Test legibility",
            metric=Metric.PROTOTYPE_CHECKS_PASSED,target=5,duration_seconds=600,
            additional_cash_cents=0,evidence_ref="private:trial",evidence=evidence,
            reviewer_id=reviewer,review_until=int(time.time())+3600).entry_id
        args=dict(expected_proposal_sha256=sha256(evidence).hexdigest(),
            evidence_ref="private:result",evidence=evidence,reviewer_id=reviewer,confirmed=True)
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,q,action=action,**args))
        self.assertTrue(advance(self.dsn,q,action=Action.MEASURE,
            observed_at=int(time.time()),measured_count=3,**args))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
            event=conn.execute("SELECT id FROM business_experiment_event WHERE action='measured'").fetchone()[0]
        lesson=request_lesson(self.dsn,event,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(lesson.status,"accept")
        content="Investigate the unmet checks before another test."
        brain=Mock()
        brain.generate.return_value=json.dumps(dict(kind="lesson",content=content))
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertTrue(approve(self.dsn,lesson.task_id,reviewer_id=reviewer,
            review_ref="private:lesson",evidence=evidence,expected_content=content,
            retention_seconds=600))
        follow=plan_followup(self.dsn,q,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(follow.status,"accept")
        with psycopg.connect(self.dsn) as conn:
            self.assertNotIn(content,conn.execute("SELECT payload FROM work_task WHERE id=%s",
                (follow.task_id,)).fetchone()[0])
        brain.generate_with_memory.return_value="{}"
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual([m.source_task_id for m in brain.generate_with_memory.call_args.args[2]],
                         [lesson.task_id])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT source_task_id FROM memory_recall_source").fetchone()[0],
                             lesson.task_id)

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
from penny.business.promote import promote
from penny.business.performance_rank import ranked
from penny.business.measurement_compare import compare_measurements
from penny.business.learning_worklist import learning_worklist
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
        with psycopg.connect(self.dsn) as conn:
            started=conn.execute("SELECT recorded_at FROM business_experiment_event WHERE opportunity_id=%s AND action='started'",(q,)).fetchone()[0]
        self.assertTrue(advance(self.dsn,q,action=Action.MEASURE,
            observed_at=started,measured_count=3,**args))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE inference_runtime SET enabled=true")
            event=conn.execute("SELECT id FROM business_experiment_event WHERE action='measured'").fetchone()[0]
        self.assertEqual(learning_worklist(self.dsn)[0]["learning_state"],"lesson_not_requested")
        lesson=request_lesson(self.dsn,event,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(lesson.status,"accept")
        self.assertEqual(learning_worklist(self.dsn)[0]["learning_state"],"queued")
        content="Investigate the unmet checks before another test."
        brain=Mock()
        brain.generate.return_value=json.dumps(dict(kind="lesson",content=content))
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual(learning_worklist(self.dsn)[0]["learning_state"],"candidate_review_required")
        self.assertTrue(approve(self.dsn,lesson.task_id,reviewer_id=reviewer,
            review_ref="private:lesson",evidence=evidence,expected_content=content,
            retention_seconds=600))
        self.assertEqual(learning_worklist(self.dsn)[0]["learning_state"],"lesson_approved")
        follow=plan_followup(self.dsn,q,reviewer_id=reviewer,confirmed=True)
        self.assertEqual(follow.status,"accept")
        with psycopg.connect(self.dsn) as conn:
            self.assertNotIn(content,conn.execute("SELECT payload FROM work_task WHERE id=%s",
                (follow.task_id,)).fetchone()[0])
        raw=json.dumps(dict(category="digital_product",title="Revised sticker experiment",
            hypothesis="Improve the two unmet checks",metric="prototype_checks_passed",
            target=5,duration_seconds=600,additional_cash_cents=0))
        brain.generate_with_memory.return_value=raw
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        self.assertEqual([m.source_task_id for m in brain.generate_with_memory.call_args.args[2]],
                         [lesson.task_id])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT source_task_id FROM memory_recall_source").fetchone()[0],
                             lesson.task_id)

        # Reviewed promotion preserves lineage without starting the experiment.
        promotion=dict(expected_result_sha256=sha256(raw.encode()).hexdigest(),
            evidence_ref="private:followup",evidence=evidence,
            reviewer_id=reviewer,review_until=int(time.time())+3600,confirmed=True)
        child=promote(self.dsn,follow.task_id,**promotion).entry_id
        self.assertTrue(promote(self.dsn,follow.task_id,**promotion).replayed)
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT root_id FROM business_rank_lineage WHERE opportunity_id=%s",
                (child,)).fetchone()[0],q)
            self.assertEqual(conn.execute("SELECT count(*) FROM business_experiment_event WHERE opportunity_id=%s",
                (child,)).fetchone()[0],0)
        for action in (Action.APPROVE,Action.START):
            self.assertTrue(advance(self.dsn,child,action=action,**args))
        with psycopg.connect(self.dsn) as conn:
            started=conn.execute("SELECT recorded_at FROM business_experiment_event WHERE opportunity_id=%s AND action='started'",(child,)).fetchone()[0]
        self.assertTrue(advance(self.dsn,child,action=Action.MEASURE,
            observed_at=started,measured_count=5,**args))
        rows=ranked(self.dsn)
        self.assertEqual(len(rows),1)
        self.assertEqual((rows[0]["root_id"],rows[0]["trials"],rows[0]["score"],rows[0]["missed"]),
                         (q,2,1,1))

        result=compare_measurements(self.dsn,q,child)
        self.assertEqual(result["count_delta"],2)
        self.assertEqual(result["status"],"comparable_recorded_counts")
        self.assertFalse(result["causal_improvement_verified"])

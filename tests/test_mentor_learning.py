"""Failure learning uses the existing quarantine, approval, recall and revocation."""
import json
import unittest
from unittest.mock import Mock
from uuid import UUID,uuid4
import psycopg

from database_fixture import DSN,DatabaseFixture
import test_mentor_queue as queue_fixture
import test_mentor_lesson_trial as trial
from test_sticker_schema_recovery import MALFORMED
from penny.business.mentor_lesson_trial import register,observe
from penny.business.mentor_learning import request
from penny.memory.review import approve,revoke
from penny.memory.task import submit_informed
from penny.runtime.inference import inference_tick

CONTENT="Sticker schema recovery failed validation in this trial. Check array shape and length before retesting."


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class MentorLearningTests(DatabaseFixture):
    start=queue_fixture.MentorQueueTests.start
    prepare=queue_fixture.MentorQueueTests.prepare
    failed_retry=queue_fixture.MentorQueueTests.failed_retry
    admitted=queue_fixture.MentorQueueTests.admitted
    setup_trial=trial.MentorTrialTests.setup_trial
    recover=trial.MentorTrialTests.recover

    def failed(self):
        parent,target,key,args,proof=self.setup_trial()
        self.assertEqual(register(self.dsn,key,**args,**proof)["status"],"registered")
        self.assertEqual(request(self.dsn,key,"failed_recovery",**args)["status"],
                         "evidence_unavailable")
        self.recover(parent,target,args,MALFORMED)
        self.assertFalse(observe(self.dsn,key,**args)["schema_passed"])
        return key,args

    def candidate(self,kind):
        key,args=self.failed()
        self.assertEqual(request(self.dsn,key,"failed_recovery",
            reviewer_id=args["reviewer_id"])["status"],"denied")
        first=request(self.dsn,key,"failed_recovery",**args)
        self.assertEqual(first["status"],"queued")
        self.assertTrue(request(self.dsn,key,"failed_recovery",**args)["replayed"])
        self.assertEqual(request(self.dsn,key,"failed_recovery",reviewer_id=uuid4(),
            confirmed=True)["status"],"denied")
        self.assertFalse(first["memory_approved"])
        task=UUID(first["task_id"])
        brain=Mock()
        brain.generate.return_value=json.dumps({"kind":kind,"content":CONTENT})
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        prompt=brain.generate.call_args.args[0]
        self.assertIn('"recovery_passed":false',prompt)
        self.assertIn('"failure"',prompt)
        self.assertNotIn("Debugging is 90%",prompt)
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM business_memory").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT kind FROM memory_candidate WHERE source_task_id=%s",
                (task,)).fetchone()[0],kind)
        return task,args["reviewer_id"]

    def test_failed_procedure_can_be_reviewed_recalled_and_revoked(self):
        task,reviewer=self.candidate("failure")
        proof=dict(review_ref="review/mentor-failure",evidence=b"synthetic inspected evidence",
                   expected_content=CONTENT,retention_seconds=3600)
        self.assertFalse(approve(self.dsn,task,reviewer_id=uuid4(),**proof))
        self.assertTrue(approve(self.dsn,task,reviewer_id=reviewer,**proof))
        submit_informed(self.store,"failure-review","Sticker schema recovery validation")
        brain=Mock()
        brain.generate_with_memory.return_value="Private draft"
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        recalled=brain.generate_with_memory.call_args.args[2]
        self.assertEqual([(m.source_task_id,m.kind,m.content) for m in recalled],
                         [(task,"failure",CONTENT)])
        self.assertTrue(revoke(self.dsn,task,reviewer_id=reviewer,review_ref="review/revoke"))
        submit_informed(self.store,"failure-revoked","Sticker schema recovery validation")
        brain=Mock()
        brain.generate.return_value="Private draft"
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        brain.generate_with_memory.assert_not_called()

    def test_model_cannot_reclassify_failure_as_success(self):
        task,reviewer=self.candidate("lesson")
        self.assertFalse(approve(self.dsn,task,reviewer_id=reviewer,
            review_ref="review/mentor-failure",evidence=b"synthetic evidence",
            expected_content=CONTENT,retention_seconds=3600))

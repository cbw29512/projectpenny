"""Independent mentor trial tests. All model outputs and review bytes are fixtures."""
import unittest
from unittest.mock import Mock
from uuid import UUID, uuid4
import psycopg

from database_fixture import DSN, DatabaseFixture
import test_mentor_queue as fixture
from test_sticker_schema_recovery import VALID, MALFORMED
from penny.business.mentor_dispatch import dispatch
from penny.business.mentor_lesson_trial import preview, register, observe, PROCEDURE
from penny.business.sticker_schema_recovery import submit_schema_recovery
from penny.business.sticker_lesson import report
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class MentorTrialTests(DatabaseFixture):
    start=fixture.MentorQueueTests.start
    prepare=fixture.MentorQueueTests.prepare
    failed_retry=fixture.MentorQueueTests.failed_retry
    admitted=fixture.MentorQueueTests.admitted

    def setup_trial(self):
        parent,target,key,args=self.admitted()
        reviewer=args["reviewer_id"]
        self.assertIsNone(preview(self.dsn,key,reviewer_id=reviewer))
        def reply(assignment,nonce,deadline):
            return {"assignment_id":key,"procedure":"Use a fixed array schema.",
                    "test_proposal":"Test the next recovery output."}
        self.assertEqual(dispatch(self.dsn,key,reply,**args)["status"],"completed")
        source=preview(self.dsn,key,reviewer_id=reviewer)
        self.assertFalse(source["memory_approved"])
        self.assertIsNone(preview(self.dsn,key,reviewer_id=uuid4()))
        review=dict(expected_advice_sha256=source["advice_sha256"],
                    procedure_id=PROCEDURE,evidence=b"synthetic independent review")
        return parent,target,key,args,review

    def recover(self,parent,target,args,raw):
        reviewer=args["reviewer_id"]
        lesson=report(self.dsn,parent,target,reviewer_id=reviewer)
        # Fixture only: free the rolling quota without altering production policy.
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE work_task SET submitted_at=submitted_at-86401 WHERE id=%s",
                         (parent,))
        task=submit_schema_recovery(self.dsn,parent,target,
            failed_task=UUID(lesson["failed_task_id"]),
            expected_sha256=lesson["parent_sha256"],**args)
        self.assertEqual(task.status,"accept")
        brain=Mock()
        brain.generate.return_value=raw
        self.assertEqual(inference_tick(self.dsn,brain),"completed")
        return task.task_id

    def test_exact_review_before_recovery_and_immutable_pass(self):
        parent,target,key,args,review=self.setup_trial()
        self.assertEqual(register(self.dsn,key,reviewer_id=args["reviewer_id"],
            **review)["status"],"denied")
        self.assertEqual(register(self.dsn,key,**args,**(review|{
            "expected_advice_sha256":"0"*64}))["status"],"evidence_unavailable")
        self.assertEqual(register(self.dsn,key,**args,**(review|{
            "procedure_id":"execute arbitrary advice"}))["status"],"denied")
        self.assertEqual(register(self.dsn,key,**args,**review)["status"],"registered")
        self.assertTrue(register(self.dsn,key,**args,**review)["replayed"])
        self.assertEqual(register(self.dsn,key,**args,**(review|{
            "evidence":b"changed review"}))["status"],"review_conflict")
        self.assertEqual(observe(self.dsn,key,**args)["status"],"observation_pending")
        task=self.recover(parent,target,args,VALID)
        result=observe(self.dsn,key,**args)
        self.assertTrue(result["schema_passed"])
        self.assertFalse(result["memory_approved"])
        self.assertTrue(observe(self.dsn,key,**args)["replayed"])
        with psycopg.connect(self.dsn) as conn:
            row=conn.execute("""SELECT recovery_task_id,result_sha256,schema_passed
                FROM mentor_lesson_observation WHERE assignment_id=%s""",(key,)).fetchone()
            self.assertEqual(row[0],task)
            self.assertTrue(row[2])
            self.assertEqual(conn.execute("SELECT count(*) FROM business_memory").fetchone()[0],0)
        with self.assertRaises(psycopg.Error), psycopg.connect(self.dsn) as conn:
            conn.execute("DELETE FROM mentor_lesson_observation WHERE assignment_id=%s",(key,))

    def test_failed_recovery_is_retained(self):
        parent,target,key,args,review=self.setup_trial()
        self.assertEqual(register(self.dsn,key,**args,**review)["status"],"registered")
        self.recover(parent,target,args,MALFORMED)
        result=observe(self.dsn,key,**args)
        self.assertEqual(result["status"],"observed")
        self.assertFalse(result["schema_passed"])
        self.assertFalse(result["memory_approved"])

    def test_cannot_register_after_outcome_known(self):
        parent,target,key,args,review=self.setup_trial()
        self.recover(parent,target,args,VALID)
        self.assertEqual(register(self.dsn,key,**args,**review)["status"],"trial_unavailable")
        self.assertEqual(observe(self.dsn,key,**args)["status"],"trial_unavailable")

"""Independent benchmark review regressions; all inference/evidence is synthetic."""
import unittest
from unittest.mock import Mock
from uuid import uuid4
import psycopg

from database_fixture import DSN, DatabaseFixture
import test_mentor_competency_runner as runner
import test_mentor_lesson_trial as trial
from test_mentor_competency import records
from test_sticker_schema_recovery import VALID,MALFORMED
from penny.business.mentor_lesson_trial import observe,register as register_trial
from penny.progress.mentor_competency import PHASES,cases
from penny.progress.mentor_competency_runner import request_case,collect
from penny.progress import mentor_competency_store as store
from penny.progress.mentor_competency_review import preview,review
from penny.runtime.inference import inference_tick
from penny.business.mentor_learning import request as request_learning


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class CompetencyReviewTests(DatabaseFixture):
    start=runner.CompetencyRunnerTests.start
    prepare=runner.CompetencyRunnerTests.prepare
    failed_retry=runner.CompetencyRunnerTests.failed_retry
    admitted=runner.CompetencyRunnerTests.admitted
    setup_trial=runner.CompetencyRunnerTests.setup_trial
    recover=trial.MentorTrialTests.recover

    def setup_plan(self):
        parent,target,key,args,proof=self.setup_trial()
        self.assertEqual(register_trial(self.dsn,key,**args,**proof)["status"],"registered")
        options=dict(**args,configuration_sha256="a"*64)
        self.assertEqual(store.register(self.dsn,key,manifest=b"synthetic configuration",
            **options)["status"],"registered")
        self.assertIsNone(preview(self.dsn,key,reviewer_id=args["reviewer_id"]))
        self.recover(parent,target,args,VALID)
        self.assertTrue(observe(self.dsn,key,**args)["schema_passed"])
        return key,args,options

    def test_exact_review_of_scheduled_evidence_never_approves_memory(self):
        key,args,options=self.setup_plan()
        brain=Mock()
        for phase in PHASES:
            for case in cases(phase):
                self.assertEqual(request_case(self.dsn,key,phase,case,**options)["status"],"queued")
                brain.generate.return_value=MALFORMED if phase=="baseline" else VALID
                self.assertEqual(inference_tick(self.dsn,brain),"completed")
            self.assertEqual(collect(self.dsn,key,phase,**options)["status"],"recorded")
        view=preview(self.dsn,key,reviewer_id=args["reviewer_id"])
        self.assertTrue(view["candidate_criteria_met"])
        self.assertIsNone(preview(self.dsn,key,reviewer_id=uuid4()))
        proof=dict(expected_report_sha256=view["report_sha256"],
                   evidence=b"synthetic independent model and log review",verdict="candidate_eligible")
        self.assertEqual(review(self.dsn,key,reviewer_id=args["reviewer_id"],
            **proof)["status"],"denied")
        self.assertEqual(review(self.dsn,key,**args,**(proof|{
            "expected_report_sha256":"0"*64}))["status"],"report_changed")
        result=review(self.dsn,key,**args,**proof)
        self.assertEqual(result["status"],"candidate_eligible")
        self.assertFalse(result["memory_approved"])
        self.assertTrue(review(self.dsn,key,**args,**proof)["replayed"])
        self.assertEqual(review(self.dsn,key,**args,**(proof|{
            "evidence":b"different"}))["status"],"review_conflict")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM business_memory").fetchone()[0],0)
        with self.assertRaises(psycopg.Error), psycopg.connect(self.dsn) as conn:
            conn.execute("DELETE FROM mentor_competency_review WHERE assignment_id=%s",(key,))
        candidate=request_learning(self.dsn,key,"competency_review",**args)
        self.assertEqual(candidate["status"],"queued")
        self.assertFalse(candidate["memory_approved"])
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT expected_kind FROM mentor_learning_request WHERE assignment_id=%s",(key,)).fetchone()[0],"lesson")

    def test_imported_scores_cannot_unlock_candidate(self):
        key,args,options=self.setup_plan()
        for phase in PHASES:
            self.assertEqual(store.record(self.dsn,key,phase,
                records(phase,MALFORMED if phase=="baseline" else VALID),**options)["status"],"recorded")
        view=preview(self.dsn,key,reviewer_id=args["reviewer_id"])
        self.assertFalse(view["candidate_criteria_met"])
        proof=dict(expected_report_sha256=view["report_sha256"],evidence=b"synthetic review")
        self.assertEqual(review(self.dsn,key,**args,**proof,
            verdict="candidate_eligible")["status"],"criteria_not_met")
        self.assertEqual(review(self.dsn,key,**args,**proof,verdict="rejected")["status"],"rejected")
        self.assertEqual(request_learning(self.dsn,key,"competency_review",**args)["status"],"evidence_unavailable")

"""Scoring and evidence persistence regressions; no actual model measurements."""
import unittest
from uuid import uuid4
import psycopg

from database_fixture import DSN, DatabaseFixture
import test_mentor_lesson_trial as fixture
import test_mentor_queue as queue_fixture
from test_sticker_schema_recovery import VALID, MALFORMED
from penny.progress.mentor_competency import (cases,prompt,score,compare,
    suite_digest,PRACTICE,HOLDOUT,LESSON)
from penny.progress import mentor_competency_store as store
from penny.business.mentor_lesson_trial import register as register_trial


def records(phase,raw=VALID):
    return {case:{"output":raw,"elapsed_ms":100,"status":"returned"}
            for case in cases(phase)}


class CompetencyScoringTests(unittest.TestCase):
    def test_matched_requirements_and_separate_retention_cases(self):
        self.assertFalse(set(PRACTICE)&set(HOLDOUT))
        self.assertEqual(len(suite_digest()),64)
        for phase in ("assisted","retention"):
            for case in cases(phase):
                self.assertEqual(prompt(case,phase),prompt(case,"baseline")+
                                 " Reviewed procedure: "+LESSON)
        self.assertRaises(ValueError,prompt,HOLDOUT[0],"assisted")

    def test_counts_derived_from_outputs_including_failures(self):
        baseline=score("baseline",records("baseline",MALFORMED))
        assisted=score("assisted",records("assisted"))
        raw=records("retention")
        raw[HOLDOUT[0]]={"output":None,"elapsed_ms":120000,"status":"timeout"}
        result=compare(baseline,assisted,score("retention",raw))
        self.assertEqual(result["practice"]["baseline_correct"],0)
        self.assertEqual(result["practice"]["treatment_correct"],3)
        self.assertEqual(result["retention"]["treatment_correct"],2)
        self.assertEqual(result["retention"]["treatment_failures"],1)
        self.assertFalse(result["causality_verified"])
        self.assertFalse(result["memory_approved"])
        self.assertFalse(result["general_intelligence_verified"])

    def test_reject_missing_cases_and_invented_scores(self):
        raw=records("retention")
        del raw[HOLDOUT[0]]
        self.assertRaises(ValueError,score,"retention",raw)
        raw=records("retention")
        raw[HOLDOUT[0]]["passed"]=True
        self.assertRaises(ValueError,score,"retention",raw)
        raw=records("retention")
        raw[HOLDOUT[0]]["elapsed_ms"]=True
        self.assertRaises(ValueError,score,"retention",raw)


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class CompetencyStoreTests(DatabaseFixture):
    start=queue_fixture.MentorQueueTests.start
    prepare=queue_fixture.MentorQueueTests.prepare
    failed_retry=queue_fixture.MentorQueueTests.failed_retry
    admitted=queue_fixture.MentorQueueTests.admitted
    setup_trial=fixture.MentorTrialTests.setup_trial

    def test_ordered_registration_and_immutable_results(self):
        _,_,key,args,review=self.setup_trial()
        config="a"*64
        plan=dict(configuration_sha256=config,manifest=b"synthetic reviewed configuration")
        self.assertEqual(store.register(self.dsn,key,**args,**plan)["status"],
                         "trial_unavailable")
        self.assertEqual(register_trial(self.dsn,key,**args,**review)["status"],"registered")
        self.assertEqual(store.register(self.dsn,key,**args,**plan)["status"],"registered")
        self.assertTrue(store.register(self.dsn,key,**args,**plan)["replayed"])
        self.assertEqual(store.register(self.dsn,key,**args,**(plan|{
            "manifest":b"changed"}))["status"],"plan_conflict")
        self.assertEqual(store.report(self.dsn,key,reviewer_id=args["reviewer_id"])["status"],
                         "incomplete")
        kwargs=dict(**args,configuration_sha256=config)
        self.assertEqual(store.record(self.dsn,key,"retention",records("retention"),
            **kwargs)["status"],"phase_out_of_order")
        self.assertEqual(store.record(self.dsn,key,"baseline",records("baseline"),
            **(kwargs|{"configuration_sha256":"b"*64}))["status"],"plan_unavailable")
        for phase in ("baseline","assisted","retention"):
            raw=records(phase,MALFORMED if phase=="baseline" else VALID)
            self.assertEqual(store.record(self.dsn,key,phase,raw,**kwargs)["status"],"recorded")
            self.assertTrue(store.record(self.dsn,key,phase,raw,**kwargs)["replayed"])
        self.assertEqual(store.record(self.dsn,key,"baseline",records("baseline"),
            **kwargs)["status"],"evidence_conflict")
        result=store.report(self.dsn,key,reviewer_id=args["reviewer_id"])
        self.assertEqual(result["status"],"scored")
        self.assertEqual(result["retention"]["treatment_correct"],3)
        self.assertFalse(result["execution_independently_verified"])
        self.assertIsNone(store.report(self.dsn,key,reviewer_id=uuid4()))
        with self.assertRaises(psycopg.Error), psycopg.connect(self.dsn) as conn:
            conn.execute("DELETE FROM mentor_competency_phase WHERE assignment_id=%s",(key,))

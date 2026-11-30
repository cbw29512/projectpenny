"""Schedule benchmark cases through real durable inference path using fixture outputs."""
import unittest
from unittest.mock import Mock
from uuid import uuid4
import psycopg

from database_fixture import DSN, DatabaseFixture
import test_mentor_queue as queue_fixture
import test_mentor_lesson_trial as trial_fixture
from test_sticker_schema_recovery import VALID, MALFORMED
from penny.business.mentor_lesson_trial import register as register_trial
from penny.progress.mentor_competency import PHASES,cases,prompt
from penny.progress.mentor_competency_runner import request_case,collect
from penny.progress import mentor_competency_store as store
from penny.runtime.inference import inference_tick


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class CompetencyRunnerTests(DatabaseFixture):
    start=queue_fixture.MentorQueueTests.start
    prepare=queue_fixture.MentorQueueTests.prepare
    failed_retry=queue_fixture.MentorQueueTests.failed_retry
    admitted=queue_fixture.MentorQueueTests.admitted
    setup_trial=trial_fixture.MentorTrialTests.setup_trial

    def plan(self):
        _,_,key,args,review=self.setup_trial()
        self.assertEqual(register_trial(self.dsn,key,**args,**review)["status"],"registered")
        args=dict(**args,configuration_sha256="a"*64)
        self.assertEqual(store.register(self.dsn,key,manifest=b"synthetic configuration",
            **args)["status"],"registered")
        return key,args

    def test_full_scheduler_run_uses_exact_case_outputs(self):
        key,args=self.plan()
        brain=Mock()
        self.assertEqual(request_case(self.dsn,key,"retention",cases("retention")[0],
            **args)["status"],"phase_out_of_order")
        for phase in PHASES:
            self.assertEqual(collect(self.dsn,key,phase,**args)["status"],"phase_incomplete")
            for case in cases(phase):
                first=request_case(self.dsn,key,phase,case,**args)
                self.assertEqual(first["status"],"queued")
                self.assertEqual(request_case(self.dsn,key,phase,case,**args)["task_id"],
                                 first["task_id"])
                self.assertTrue(request_case(self.dsn,key,phase,case,**args)["replayed"])
                if case==cases(phase)[0]:
                    self.assertEqual(request_case(self.dsn,key,phase,cases(phase)[1],
                        **args)["status"],"benchmark_busy")
                    self.assertEqual(store.record(self.dsn,key,phase,{},**args)["status"],
                                     "scheduled_evidence_required")
                brain.generate.return_value=MALFORMED if phase=="baseline" else VALID
                self.assertEqual(inference_tick(self.dsn,brain),"completed")
                self.assertEqual(brain.generate.call_args.args[0],prompt(case,phase))
            self.assertEqual(collect(self.dsn,key,phase,**args)["status"],"recorded")
            self.assertTrue(collect(self.dsn,key,phase,**args)["replayed"])
        result=store.report(self.dsn,key,reviewer_id=args["reviewer_id"])
        self.assertEqual(result["practice"]["baseline_correct"],0)
        self.assertEqual(result["practice"]["treatment_correct"],3)
        self.assertEqual(result["retention"]["treatment_correct"],3)
        self.assertFalse(result["execution_independently_verified"])
        self.assertEqual(brain.generate.call_count,12)
        brain.generate_with_memory.assert_not_called()
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM mentor_competency_task").fetchone()[0],12)
            self.assertEqual(conn.execute("SELECT count(*) FROM business_memory").fetchone()[0],0)

    def test_pause_wrong_reviewer_and_configuration_refuse_work(self):
        key,args=self.plan()
        case=cases("baseline")[0]
        for change in ({"confirmed":False},{"reviewer_id":uuid4()},
                       {"configuration_sha256":"b"*64}):
            self.assertIn(request_case(self.dsn,key,"baseline",case,
                **(args|change))["status"],("denied","plan_unavailable"))
        with psycopg.connect(self.dsn) as conn:
            conn.execute("UPDATE scheduler_control SET paused=true WHERE singleton")
        self.assertEqual(request_case(self.dsn,key,"baseline",case,**args)["status"],"blocked")
        with psycopg.connect(self.dsn) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM mentor_competency_task").fetchone()[0],0)


    def test_expired_queued_case_does_not_block_next_case(self):
        key,args=self.plan()
        first,second,*_=cases("baseline")
        queued=request_case(self.dsn,key,"baseline",first,**args)
        self.assertEqual(queued["status"],"queued")
        # Fixture only: simulate deadline passage without sleeping or a model call.
        with psycopg.connect(self.dsn) as conn:
            conn.execute("""UPDATE work_task SET submitted_at=submitted_at-7200,
                deadline=deadline-7200 WHERE id=%s""",(queued["task_id"],))
        self.assertEqual(request_case(self.dsn,key,"baseline",second,**args)["status"],
                         "queued")
        with psycopg.connect(self.dsn) as conn:
            row=conn.execute("SELECT status,compute_seconds FROM task_outcome WHERE task_id=%s",
                             (queued["task_id"],)).fetchone()
            self.assertEqual(row,("expired",0))
        self.assertTrue(request_case(self.dsn,key,"baseline",first,**args)["replayed"])

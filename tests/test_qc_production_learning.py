"""Production learning requires reconciled defect and later acceptance."""
from types import SimpleNamespace as Row
from unittest.mock import patch
import unittest

from penny.qc.production_learning_scope import parse_production_scope
from penny.qc.production_learning import prior_production_lessons, _verified_result
from penny.qc.common import canonical_bytes, canonical_sha256
from penny.qc.review_receipt import intent_key


class ProductionLearningTests(unittest.TestCase):
    def setUp(self):
        self.scope=parse_production_scope({"predecessors":[{"task_id":"prior",
            "contract_id":"story","contract_version":"2"}],"max_context_bytes":4000},"next")
        self.policy=Row(db="/db",submission=Row(board="penny-business"),
                        production_learning_scope=self.scope)
        self.previous=Row(db="/db",submission=Row(board="penny-business",
            contract_id="story",contract_version="2",criteria=(("continuity","Names remain consistent"),)),
            review=Row(reviewer_profile="qc"))
        self.events=[Row(kind="changes_requested",id=1,run_id=2),
                     Row(kind="completed",id=2,run_id=4)]
        self.runs=[Row(id=2,profile="qc",ended_at=20,started_at=10),
                   Row(id=4,profile="qc",ended_at=40,started_at=30)]
        self.failure={"verdict":"fail","revision":"a"*64,
            "findings":[{"id":"f","severity":"high","criterion_id":"continuity",
                         "summary":"Character name changed","evidence_ref":"private-evidence"}],
            "deterministic_checks":[{"check_id":"structure","status":"failed"}]}
        self.accepted={"verdict":"pass","revision":"b"*64}

    def retrieve(self,*,before=50):
        with patch("penny.qc.production_learning.load_policy",return_value=self.previous), \
             patch("penny.qc.production_learning.hermes_review._kernel") as kernel, \
             patch("penny.qc.production_learning._verified_result",
                   side_effect=[(self.accepted,"c"*64),(self.failure,"d"*64)]) as verify:
            kernel.return_value.list_events.return_value=self.events
            kernel.return_value.list_runs.return_value=self.runs
            result=prior_production_lessons(None,self.policy,before=before)
            self.assertEqual(verify.call_count,2)
            return result

    def test_project_exact_historical_defect_and_acceptance(self):
        row=self.retrieve()[0]
        self.assertEqual(row["failed_checks"],["structure"])
        self.assertEqual((row["prior_outcome_rank"],row["outcome_rank"]),(-1,1))
        self.assertEqual(row["findings"][0]["summary"],"Character name changed")
        self.assertNotIn("evidence_ref",row["findings"][0])
        self.assertIn("repair method not established",row["scope"])
        self.assertEqual(row["accepted_revision"],"b"*64)
        self.assertEqual(row["historical_criteria"],[{"id":"continuity","text":"Names remain consistent"}])

    def test_wrong_contract_future_or_same_revision_refused(self):
        with self.assertRaises(ValueError):
            self.retrieve(before=35)
        self.previous.submission.contract_version="3"
        with self.assertRaises(ValueError):
            self.retrieve()
        self.previous.submission.contract_version="2"
        self.accepted["revision"]="a"*64
        with self.assertRaises(ValueError):
            self.retrieve()

    def test_acceptance_without_rework_is_positive_evidence(self):
        self.events=self.events[1:]
        with patch("penny.qc.production_learning.load_policy",return_value=self.previous), \
             patch("penny.qc.production_learning.hermes_review._kernel") as kernel, \
             patch("penny.qc.production_learning._verified_result",
                   return_value=(self.accepted,"c"*64)) as verify:
            kernel.return_value.list_events.return_value=self.events
            kernel.return_value.list_runs.return_value=self.runs
            row=prior_production_lessons(None,self.policy,before=50)[0]
            self.assertEqual(row["outcome"],"accepted_without_recorded_rework")
            self.assertEqual(row["outcome_rank"],1)
            self.assertEqual(row["accepted_review_receipt"],"c"*64)
            self.assertIsNone(row["failed_review_receipt"])
            self.assertEqual(row["findings"],[])
            self.assertIn("reviewer accuracy not established",row["scope"])
            verify.assert_called_once()
            self.accepted["verdict"]="fail"
            with self.assertRaises(ValueError):
                prior_production_lessons(None,self.policy,before=50)

    def test_no_self_or_unqualified_p01_scope(self):
        for task in ("next","t_15b3dc44"):
            with self.assertRaises(ValueError):
                parse_production_scope({"predecessors":[{"task_id":task,"contract_id":"story",
                    "contract_version":"2"}],"max_context_bytes":4000},"next")
        row={"predecessors":[{"task_id":"t_15b3dc44","contract_id":"p01-web-source-baseline",
            "contract_version":"1"}],"max_context_bytes":4000}
        with self.assertRaises(ValueError):
            parse_production_scope(row,"next")
        row["predecessors"][0]["contract_version"]="2"
        self.policy.production_learning_scope=parse_production_scope(row,"next")
        self.previous.submission.contract_id="p01-web-source-baseline"
        self.previous.submission.contract_version="2"
        self.events=self.events[1:]
        with patch("penny.qc.production_learning.load_policy",return_value=self.previous), \
             patch("penny.qc.production_learning.hermes_review._kernel") as kernel, \
             patch("penny.qc.production_learning._verified_result",
                   return_value=(self.accepted,"c"*64)) as verify:
            kernel.return_value.list_events.return_value=self.events
            kernel.return_value.list_runs.return_value=self.runs
            lesson=prior_production_lessons(None,self.policy,before=50)[0]
            self.assertEqual(lesson["task_id"],"t_15b3dc44")
            self.assertEqual(lesson["outcome_rank"],1)
            self.assertEqual(lesson["accepted_review_receipt"],"c"*64)
            verify.assert_called_once()
            self.previous.submission.contract_version="1"
            with self.assertRaises(ValueError):
                prior_production_lessons(None,self.policy,before=50)

    def test_learning_reconciliation_is_read_only(self):
        policy=Row(submission=Row(board="penny-business"),review=object(),
            receipt_root="/receipt",good_root="/good",limits=Row(max_payload_bytes=1024,
                max_criteria=2,max_artifacts=2,max_checks=2))
        event=Row(run_id=21)
        key=intent_key("penny-business","prior",21)
        result={"task_id":"prior","result_sha256":"a"*64}
        intent={"intent_id":key,"reviewer_run_id":21,"result":result}
        native={"task_id":"prior","reviewer_run_id":21,"action":"prepare_promotion","result_sha256":"a"*64}
        receipt={"schema":"penny.review-applied/v1","intent_id":key,
                 "intent_sha256":canonical_sha256(intent),"native":native}
        proof={**native,"status":"reconciled","native_mutation":False,
               "receipt_sha256":canonical_sha256(receipt)}
        with patch("penny.qc.production_learning.reconcile_review",return_value=proof) as verify, \
             patch("penny.qc.production_learning.read_private_record",return_value=canonical_bytes(intent)), \
             patch("penny.qc.production_learning.result_sha256",return_value="a"*64):
            self.assertEqual(_verified_result(None,"prior",policy,event,now=50,
                action="prepare_promotion"),(result,proof["receipt_sha256"]))
            self.assertIs(verify.call_args.kwargs["read_only"],True)
            verify.side_effect=FileNotFoundError("applied receipt missing")
            with self.assertRaises(FileNotFoundError):
                _verified_result(None,"prior",policy,event,now=50,action="prepare_promotion")

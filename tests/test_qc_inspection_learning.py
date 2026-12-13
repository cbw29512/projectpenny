"""Inspection learning only reprioritizes complete current review coverage."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_sha256
from penny.qc.inspection_learning import InspectionPriority, derive_priority, ordered_ids
from penny.qc.product_review_worker import execute_product_review
from penny.qc.semantic_adapter import SemanticAdapter


class InspectionLearningTests(unittest.TestCase):
    def setUp(self):
        self.criteria={"a":"Check A","z":"Check Z"}
        self.cfg=AdapterConfig("synthetic","c"*64,8192,True,20000,2048,20000,30)
        self.review=Row(required_check_ids=frozenset({"a-check","z-check"}),
            semantic_map={"a":["a.md"],"z":["z.md"]},execution_map={},model=self.cfg,
            principal="synthetic-independent")
        self.lane=Row(contract_id="story",contract_version="2",criteria=tuple(self.criteria.items()))
        self.policy=Row(submission=self.lane,review_policy=self.review)
        self.lesson={"contract_id":"story","contract_version":"2",
            "failed_checks":["z-check","unapproved"],
            "findings":[{"criterion_id":"z","summary":"Untrusted historical prose"},
                        {"criterion_id":"a","summary":"Other finding"}],
            "criteria_sha256":{"z":canonical_sha256("Check Z"),"a":canonical_sha256("Old A")}}

    def test_match_exact_contract_and_criterion(self):
        priority=derive_priority(self.policy,[self.lesson])
        self.assertEqual(priority,InspectionPriority(frozenset({"z-check"}),frozenset({"z"})))
        self.lesson["contract_version"]="1"
        self.assertEqual(derive_priority(self.policy,[self.lesson]),InspectionPriority())

    def test_positive_history_cannot_remove_or_deprioritize_required_checks(self):
        positive=dict(self.lesson, outcome_rank=1, findings=[], failed_checks=[])
        self.assertEqual(derive_priority(self.policy,[positive]),InspectionPriority())
        self.assertEqual(derive_priority(self.policy,[positive,self.lesson]),
                         derive_priority(self.policy,[self.lesson]))

    def test_invalid_priority_cannot_add_check(self):
        with self.assertRaises(ValueError):
            ordered_ids(("a","z"),frozenset({"foreign"}))
        self.assertEqual(ordered_ids(("a","z"),frozenset({"z"})),["z","a"])

    def test_actual_worker_preserves_all_checks_and_exact_criteria(self):
        priority=derive_priority(self.policy,[self.lesson])
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            paths=[root/name for name in ("work","archive","logs","receipt","good")]
            for path in paths:
                path.mkdir()
            self.lane.workspace,self.lane.archive_root=map(str,paths[:2])
            calls=[]
            def check(check_id):
                calls.append(check_id)
                return {"check_id":check_id,"status":"passed"},{},None
            def inspect(*args,**kwargs):
                calls.append(kwargs["criterion_id"])
                self.assertEqual(kwargs["approved_criteria"],self.criteria)
                return {"criterion_id":kwargs["criterion_id"]}
            with patch("penny.qc.product_review_worker.load_native_review",return_value=({},{})), \
                 patch("penny.qc.product_review_worker.inspect_submission",side_effect=inspect), \
                 patch("penny.qc.product_review_worker.run_review_cycle",return_value={"action":"fixture"}) as cycle:
                execute_product_review(None,"next",submission_lane=self.lane,review_lane=Row(),
                    reviewer_run_id=2,policy=self.review,approved=self.criteria,limits=Row(),
                    log_root=paths[2],receipt_root=paths[3],good_root=paths[4],
                    adapter=SemanticAdapter(self.cfg),execute_check=check,
                    verify_log=lambda *a:True,clock=lambda:100,inspection_priority=priority)
                self.assertEqual(calls,["z-check","a-check","z","a"])
                evidence=cycle.call_args.kwargs["evidence"]
                self.assertEqual(evidence["approved_criteria"],self.criteria)
                self.assertEqual(evidence["required_check_ids"],self.review.required_check_ids)
                self.assertEqual(len(evidence["observations"]),2)

"""Exercise the real QC gate through a simulated native kernel boundary.

No live Hermes database, real inference, or production acceptance in CI.
"""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, patch

from penny.qc.common import canonical_sha256
from penny.qc.hermes_review import NativeReviewLane, apply_review
from penny.qc.result import result_sha256
from penny.qc.semantic_evidence import criteria_reference, observation_reference
import test_qc_handoff as fixtures


class NativeReviewTests(unittest.TestCase):
    def setup_case(self, fail=False):
        case = fixtures.HandoffTests()
        case.setup_case(fail=fail)
        self.f, self.evidence = case.f, case.evidence
        self.f.request["task"].update(board="penny-business", producer_run_id="1")
        self.f.observation["request_sha256"] = canonical_sha256(self.f.request)
        self.f.result["criteria_results"][0]["evidence_ref"] = criteria_reference(
            [self.f.observation])
        for finding in self.f.result["findings"]:
            finding["evidence_ref"] = observation_reference(self.f.observation)
        self.f.result["result_sha256"] = result_sha256(self.f.result)
        self.lane = NativeReviewLane("penny-business", "qc", "qc", 2)
        self.conn = object()
        self.kb = Mock()
        self.kb.get_task.return_value = Row(status="running", current_run_id=2,
                                            assignee="qc", claim_lock="review-lease")
        self.producer = Row(id=1, profile="penny", outcome="review_requested",
                            metadata={"penny_review_request_sha256":
                                      canonical_sha256(self.f.request)})
        self.reviewer = Row(id=2, profile="qc", outcome=None, ended_at=None,
                            started_at=910)
        self.kb.list_runs.return_value = [self.producer, self.reviewer]
        self.kb.list_events.return_value = [
            Row(id=10, kind="review_requested", run_id=1,
                payload={"implementer": "penny", "reviewer": "qc"}),
            Row(id=11, kind="claimed", run_id=2, payload={"source_status": "review"}),
        ]
        self.kb.request_changes.return_value = (True, "penny")
        self.kb.block_task.return_value = True
        self.kb.complete_task.return_value = True
        mocked = patch("penny.qc.hermes_review._kernel", return_value=self.kb)
        mocked.start()
        self.addCleanup(mocked.stop)

    def apply(self, run=2):
        return apply_review(self.conn, self.f.request, self.f.result,
                            lane=self.lane, reviewer_run_id=run, evidence=self.evidence)

    def assert_no_transition(self):
        for name in ("complete_task", "request_changes", "block_task"):
            getattr(self.kb, name).assert_not_called()

    def test_verified_defect_returns_to_producer_with_native_fence(self):
        self.setup_case(fail=True)
        receipt = self.apply()
        self.assertEqual(receipt["action"], "request_changes")
        args = self.kb.request_changes.call_args
        self.assertEqual(args.args, (self.conn, "task-1"))
        self.assertEqual(args.kwargs["expected_run_id"], 2)
        self.assertIn("finding-1", args.kwargs["reason"])
        self.assertIn(self.f.result["result_sha256"], args.kwargs["reason"])
        self.kb.complete_task.assert_not_called()

    def test_budget_exhausted_blocks_instead_of_repeating(self):
        self.setup_case(fail=True)
        self.lane = replace(self.lane, correction_limit=0)
        self.assertEqual(self.apply()["action"], "block")
        self.assertEqual(self.kb.block_task.call_args.kwargs["expected_run_id"], 2)
        self.kb.request_changes.assert_not_called()

    def test_pass_requires_actual_good_bytes(self):
        self.setup_case()
        with self.assertRaisesRegex(ValueError, "Good promotion"):
            self.apply()
        self.assert_no_transition()
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            self.lane = replace(self.lane, good_workspace=str(root))
            target = root / self.f.path
            target.parent.mkdir(parents=True)
            target.write_bytes(b"return a - b")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                self.apply()
            self.assert_no_transition()
            target.write_bytes(self.f.raw)
            self.assertEqual(self.apply()["action"], "prepare_promotion")
        self.assertEqual(self.kb.complete_task.call_args.kwargs["expected_run_id"], 2)
        self.assertEqual(self.kb.complete_task.call_args.kwargs["metadata"]
                         ["penny_qc_result_sha256"], self.f.result["result_sha256"])

    def test_stale_run_and_unbound_submission_refused(self):
        self.setup_case(fail=True)
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.apply(run=3)
        self.producer.metadata = {}
        with self.assertRaisesRegex(ValueError, "immutable request"):
            self.apply()
        self.assert_no_transition()

    def test_self_review_refused_before_mutation(self):
        self.setup_case(fail=True)
        self.lane = replace(self.lane, reviewer_profile="penny")
        self.kb.get_task.return_value.assignee = "penny"
        with self.assertRaisesRegex(ValueError, "Producer cannot"):
            self.apply()
        self.assert_no_transition()

    def test_native_refusal_is_not_success(self):
        self.setup_case(fail=True)
        self.kb.request_changes.return_value = (False, "run_id mismatch")
        with self.assertRaisesRegex(RuntimeError, "reconciliation"):
            self.apply()
        self.kb.complete_task.assert_not_called()

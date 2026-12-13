"""Actual checker -> durable log -> verdict -> native transition, synthetic board."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from penny.qc.adapter_config import AdapterConfig
from penny.qc.p01_native_check import CHECK_ID
from penny.qc.p01_edition import EDITION_CHECK_ID, LIVE_P01_TASK
from test_qc_p01_edition import owner_key
from penny.qc.p01_review_worker import (P01ReviewPolicy, execute_p01_review,
                                        validate_p01_review_policy)
import test_qc_p01_native_check as fixtures


class P01ReviewWorkerTests(unittest.TestCase):
    def setup_case(self, defect=False):
        self.fixture = fixtures.NativeP01Tests()
        self.fixture.setup_case(defect=defect)
        self.addCleanup(self.fixture.doCleanups)
        c = self.fixture.case
        self.receipts = c.archive.parent / "receipts"
        self.good = c.archive.parent / "good"
        for path in (self.receipts, self.good):
            path.mkdir(mode=0o700)
        model = AdapterConfig("synthetic", "c"*64, 8192, True, 20000, 2048, 20000, 30)
        self.policy = P01ReviewPolicy(frozenset({CHECK_ID}), {},
                                      {"tests":[CHECK_ID]}, model, "independent-test")
        c.kb.complete_task.return_value = True
        c.kb.request_changes.return_value = (True, "penny")

    def execute(self):
        f, c = self.fixture, self.fixture.case
        with patch("penny.qc.p01_review_worker.time", return_value=1000), \
             patch("penny.qc.p01_native_check.time", return_value=1000):
            return execute_p01_review(c.conn, "task-1", submission_lane=c.lane,
                review_lane=c.review, reviewer_run_id=2, policy=self.policy,
                reference=f.reference, limits=fixtures.intake_fixtures.LIMITS,
                log_root=f.root, receipt_root=self.receipts, good_root=self.good)

    def test_actual_checker_pass_prepares_good_and_completes(self):
        self.setup_case()
        result = self.execute()
        self.assertEqual(result["action"], "prepare_promotion")
        self.fixture.case.kb.complete_task.assert_called_once()
        self.assertEqual(len(list(self.fixture.root.glob("*.json"))), 1)
        self.assertEqual(len(list(self.receipts.glob("*.json"))), 2)

    def test_actual_changed_verse_requests_correction(self):
        self.setup_case(defect=True)
        result = self.execute()
        self.assertEqual(result["action"], "request_changes")
        kb = self.fixture.case.kb
        self.assertIn("verse_text:3", kb.request_changes.call_args.kwargs["reason"])
        kb.complete_task.assert_not_called()
        self.assertEqual(list(self.good.iterdir()), [])

    def test_missing_executor_is_not_a_pass(self):
        self.setup_case()
        self.policy = replace(self.policy,
            required_check_ids=frozenset({CHECK_ID, "edition-reconciliation"}))
        with self.assertRaisesRegex(ValueError, "not implemented"):
            self.execute()
        self.fixture.case.kb.complete_task.assert_not_called()
        self.assertEqual(list(self.fixture.root.iterdir()), [])
 
    def test_preflight_rejects_unimplemented_checks(self):
        self.setup_case()
        policy = replace(self.policy,
            required_check_ids=frozenset({CHECK_ID, "edition-reconciliation"}))
        with self.assertRaisesRegex(ValueError, "not implemented"):
            validate_p01_review_policy(policy, self.fixture.case.lane,
                limits=fixtures.intake_fixtures.LIMITS)
        self.fixture.case.kb.complete_task.assert_not_called()

    def test_preflight_rejects_missing_candidate_and_invalid_semantic_maps(self):
        self.setup_case()
        lane = self.fixture.case.lane
        limits = fixtures.intake_fixtures.LIMITS
        with self.assertRaisesRegex(ValueError, "candidate"):
            validate_p01_review_policy(self.policy,
                replace(lane, approved_paths=frozenset({"other.txt"})), limits=limits)
        lane = replace(lane, criteria=lane.criteria + (("semantic", "Independent inspection"),))
        for artifacts in ([], ["unapproved.txt"], ["scripture/genesis-01.json"] * 2):
            with self.subTest(artifacts=artifacts), self.assertRaises(ValueError):
                validate_p01_review_policy(replace(self.policy,
                    semantic_map={"semantic": artifacts}), lane, limits=limits)
        valid = replace(self.policy,
            semantic_map={"semantic": ["scripture/genesis-01.json"]})
        self.assertEqual(validate_p01_review_policy(valid, lane, limits=limits),
                         dict(lane.criteria))

    def test_two_independent_checks_gate_native_completion(self):
        self.setup_case()
        import hashlib
        key = owner_key(self.fixture.reference.comparison)
        self.fixture.reference = replace(self.fixture.reference, owner_key=key,
            owner_key_sha256=hashlib.sha256(key).hexdigest())
        self.policy = replace(self.policy,
            required_check_ids=frozenset({CHECK_ID, EDITION_CHECK_ID}),
            execution_map={"tests":[CHECK_ID, EDITION_CHECK_ID]})
        result = self.execute()
        self.assertEqual(result["action"], "prepare_promotion")
        self.assertEqual(len(list(self.fixture.root.glob("*.json"))), 2)
        self.fixture.case.kb.complete_task.assert_called_once()

    def test_live_p01_cannot_use_narrow_synthetic_contract(self):
        self.setup_case()
        with self.assertRaisesRegex(ValueError, "all original deliverables"):
            validate_p01_review_policy(self.policy, self.fixture.case.lane,
                limits=fixtures.intake_fixtures.LIMITS, task_id=LIVE_P01_TASK)
        self.fixture.case.kb.complete_task.assert_not_called()

    def test_edition_check_without_owner_key_never_completes(self):
        self.setup_case()
        self.policy = replace(self.policy,
            required_check_ids=frozenset({CHECK_ID, EDITION_CHECK_ID}))
        with self.assertRaises(ValueError):
            self.execute()
        self.fixture.case.kb.complete_task.assert_not_called()

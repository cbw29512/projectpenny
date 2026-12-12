"""Actual review verifier and private filesystem; simulated native scheduler."""
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from penny.qc.review_history_metrics import project_review_history
import test_qc_review_recovery as fixtures


class HistoryMetricsTests(unittest.TestCase):
    def test_verified_then_missing_receipt_does_not_claim_zero(self):
        case = fixtures.RecoveryTests()
        case.setup_case()
        self.addCleanup(case.doCleanups)
        case.case.finish()
        case.terminal("pass")
        c = case.case
        policy = Row(db="native", submission=c.lane, review=c.case.lane,
                     receipt_root=c.receipts, good_root=c.good, limits=c.evidence["limits"])
        result = project_review_history(c.case.conn, {"task-1": policy}, now=1000, include_attempts=True)
        self.assertEqual(len(result["attempts"]),1)
        self.assertEqual(result["attempts"][0]["verdict"],"pass")
        self.assertEqual(result["attempts"][0]["action"],"prepare_promotion")
        self.assertEqual(result["verdicts"], {"pass":1,"fail":0,"blocked":0})
        self.assertEqual(result["verified_attempts"], 1)
        self.assertEqual(result["unverified_attempts"], 0)
        case.remove_applied()
        result = project_review_history(c.case.conn, {"task-1": policy}, now=1000, include_attempts=True)
        self.assertIsNone(result["attempts"][0]["verdict"])
        self.assertIsNone(result["verdicts"])
        self.assertEqual(result["unverified_attempts"], 1)
        self.assertEqual(len(c.records()), 1)

    def test_distinct_attempts_preserve_fail_after_pass(self):
        events = [Row(kind="claimed", run_id=i, payload={"source_status":"review"})
                  for i in (1,2,3)]
        runs = [Row(id=i, ended_at=50) for i in (1,2,3)]
        kb = Row(list_events=lambda *_:events, list_runs=lambda *_:runs)
        policy = Row(db="native", submission=Row(board="penny-business"),
                     review=Row(board="penny-business"), receipt_root="unused",
                     good_root="unused", limits=None)
        proofs = [{"status":"reconciled","native_mutation":False,"receipt_sha256":str(i),
                   "verdict":verdict,"worker":"nucbox-qc","observations":1,
                   "input_tokens":10,"output_tokens":2,"reviewed_at":50,
                   "revision":str(i),"action":"request_changes" if verdict=="fail" else "prepare_promotion"}
                  for i,verdict in ((1,"fail"),(2,"pass"))]
        with patch("penny.qc.review_history_metrics.hermes_review._kernel",return_value=kb), \
             patch("penny.qc.review_history_metrics.reconcile_review",
                   side_effect=[*proofs, ValueError("missing")]) as verify:
            result = project_review_history(None, {"task-1":policy}, now=100, include_attempts=True)
        self.assertEqual([a["verdict"] for a in result["attempts"]],["fail","pass",None])
        self.assertEqual(result["verdicts"],{"pass":1,"fail":1,"blocked":0})
        self.assertEqual(result["verified_attempts"],2)
        self.assertEqual(result["unverified_attempts"],1)
        self.assertEqual(result["inspection_usage"]["nucbox-qc"]["input_tokens"],20)
        self.assertTrue(all(call.kwargs["read_only"] for call in verify.call_args_list))

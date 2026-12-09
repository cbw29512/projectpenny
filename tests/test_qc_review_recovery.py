"""Recovery uses real gate and storage, simulated native terminal records."""
from types import SimpleNamespace as Row
import unittest

from penny.qc.review_recovery import reconcile_review
import test_qc_review_finalize as fixtures


class RecoveryTests(unittest.TestCase):
    def setup_case(self, fail=False):
        self.case = fixtures.FinalizationTests()
        self.case.setup_case(fail=fail)
        self.addCleanup(self.case.doCleanups)
        self.kb = self.case.kb

    def recover(self, *, read_only=False):
        c = self.case
        return reconcile_review(c.case.conn, "task-1", submission_lane=c.lane,
            review_lane=c.case.lane, reviewer_run_id=2, receipt_root=c.receipts,
            good_root=c.good, limits=c.evidence["limits"], now=1000, read_only=read_only)

    def terminal(self, action):
        c = self.case
        run = c.case.reviewer
        run.ended_at = 970
        if action == "pass":
            args = self.kb.complete_task.call_args.kwargs
            run.outcome, run.status = "completed", "done"
            run.summary, run.metadata = args["summary"], args["metadata"]
            kind, payload = "completed", {}
        elif action == "fail":
            args = self.kb.request_changes.call_args.kwargs
            run.outcome, run.status = "changes_requested", "ready"
            run.summary = args["reason"]
            self.kb.redact_review_value.side_effect = lambda value: value
            kind, payload = "changes_requested", {"reason": run.summary,
                "implementer":"penny", "reviewer":"qc", "status":"ready"}
        else:
            args = self.kb.block_task.call_args.kwargs
            run.outcome, run.status = "blocked", "blocked"
            run.summary = args["reason"]
            kind, payload = "blocked", {"reason":run.summary, "source_status":"review"}
        self.kb.list_events.return_value.append(Row(id=12, run_id=2, kind=kind, payload=payload))

    def remove_applied(self):
        for path in self.case.receipts.glob("*.json"):
            if b'"schema":"penny.review-applied/v1"' in path.read_bytes():
                path.unlink()

    def test_lost_completion_receipt_recovered_without_second_completion(self):
        self.setup_case()
        original = self.case.finish()
        self.terminal("pass")
        self.remove_applied()
        recovered = self.recover()
        self.assertEqual(recovered["receipt_sha256"], original["receipt_sha256"])
        self.assertFalse(recovered["native_mutation"])
        self.assertEqual(self.recover(), recovered)
        self.kb.complete_task.assert_called_once()

    def test_rework_receipt_recovered_even_after_new_task_claim(self):
        self.setup_case(fail=True)
        original = self.case.finish()
        self.terminal("fail")
        self.remove_applied()
        self.kb.get_task.return_value.current_run_id = 3
        self.assertEqual(self.recover()["receipt_sha256"], original["receipt_sha256"])
        self.kb.request_changes.assert_called_once()

    def test_block_receipt_recovered(self):
        from dataclasses import replace
        self.setup_case(fail=True)
        self.case.case.lane = replace(self.case.case.lane, correction_limit=0)
        original = self.case.finish()
        self.terminal("block")
        self.remove_applied()
        self.assertEqual(self.recover()["receipt_sha256"], original["receipt_sha256"])
        self.kb.block_task.assert_called_once()

    def test_pending_intent_does_not_retry_native_mutation(self):
        self.setup_case()
        self.kb.complete_task.return_value = False
        with self.assertRaises(RuntimeError):
            self.case.finish()
        self.assertEqual(self.recover()["status"], "pending")
        self.kb.complete_task.assert_called_once()

    def test_wrong_terminal_digest_refused(self):
        self.setup_case()
        self.case.finish()
        self.terminal("pass")
        self.remove_applied()
        self.case.case.reviewer.metadata["penny_qc_result_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "exact review"):
            self.recover()
        self.kb.complete_task.assert_called_once()

    def test_good_bytes_missing_refuses_recovery(self):
        self.setup_case()
        self.case.finish()
        self.terminal("pass")
        self.remove_applied()
        (self.case.good / self.case.key / self.case.f.path).unlink()
        with self.assertRaises((OSError, ValueError)):
            self.recover()
        self.kb.complete_task.assert_called_once()

    def test_extra_good_entry_refuses_recovery(self):
        self.setup_case()
        self.case.finish()
        self.terminal("pass")
        self.remove_applied()
        root = self.case.good / self.case.key
        extra = root / "unexpected.txt"
        extra.write_bytes(b"unreviewed content")
        extra.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.recover()
        self.assertTrue(extra.is_file())
        self.assertEqual(len(self.case.records()), 1)
        extra.unlink()
        (root / "unexpected-dir").mkdir(mode=0o700)
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.recover()
        self.kb.complete_task.assert_called_once()

    def test_public_good_directory_refuses_recovery(self):
        self.setup_case()
        self.case.finish()
        self.terminal("pass")
        self.remove_applied()
        root = self.case.good / self.case.key
        root.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private"):
            self.recover()
        self.assertEqual(len(self.case.records()), 1)
        self.kb.complete_task.assert_called_once()

    def test_read_only_requires_existing_applied_receipt(self):
        self.setup_case()
        self.case.finish()
        self.terminal("pass")
        before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in self.case.receipts.glob("*.json")}
        proof = self.recover(read_only=True)
        self.assertEqual(proof["verdict"], "pass")
        self.assertEqual(proof["action"], "prepare_promotion")
        self.assertEqual(proof["observations"], len(self.case.evidence["observations"]))
        self.assertEqual(proof["input_tokens"], sum(
            row["prompt_eval_count"] for row in self.case.evidence["observations"]))
        self.assertEqual(before, {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
                                  for p in self.case.receipts.glob("*.json")})
        self.remove_applied()
        with self.assertRaises(FileNotFoundError):
            self.recover(read_only=True)
        self.assertEqual(len(self.case.records()), 1)
        self.kb.complete_task.assert_called_once()

    def test_read_only_fail_verdict_survives_block_action(self):
        from dataclasses import replace
        self.setup_case(fail=True)
        self.case.case.lane = replace(self.case.case.lane, correction_limit=0)
        self.case.finish()
        self.terminal("block")
        proof = self.recover(read_only=True)
        self.assertEqual(proof["verdict"], "fail")
        self.assertEqual(proof["action"], "block")
        self.kb.block_task.assert_called_once()

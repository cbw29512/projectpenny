"""Proposal worker output is bound to actual input and native identity."""
from contextlib import contextmanager
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from hashlib import sha256

from penny.runtime.bound_proposal_worker import ProposalTurn, apply_turn
from penny.runtime.native_decision_history import DecisionLane


class ProposalWorkerTests(unittest.TestCase):
    def setUp(self):
        self.policy=SimpleNamespace(lane=DecisionLane("penny-business","/db","task",
            "/workspace","proposal","authority","penny-research","qc",2),
            archive_root="/archive",max_result_bytes=1000)
        self.context={"profile":"penny-research","task_id":"task","run_id":1}
        self.turn=ProposalTurn("research",None,"approved input")

    @contextmanager
    def connect(self,path):
        yield object()

    def apply(self,content):
        return apply_turn(self.context,self.policy,self.turn,content,
                          connect=self.connect,clock=lambda:1000)

    def test_research_output_cannot_nominate_identity_or_approval(self):
        with patch("penny.runtime.bound_proposal_worker.prepare_turn",return_value=self.turn), \
             patch("penny.runtime.bound_proposal_worker.run_bound_company") as run:
            self.apply('{"proposal":"sample","research_claims":"unverified claims"}')
            msg=run.call_args.args[2]
            self.assertEqual(msg["action"],"submit")
            self.assertEqual(msg["recipient"],"qc")
            self.assertEqual(msg["revision_sha256"],sha256(b"sample").hexdigest())
            with self.assertRaises(ValueError):
                self.apply('{"proposal":"sample","research_claims":"claims","action":"verify"}')
            run.assert_called_once()

    def test_changed_context_refuses_output(self):
        with patch("penny.runtime.bound_proposal_worker.prepare_turn",
                   return_value=ProposalTurn("research","a"*64,"different")), \
             patch("penny.runtime.bound_proposal_worker.run_bound_company") as run:
            with self.assertRaisesRegex(ValueError,"changed"):
                self.apply('{"proposal":"sample","research_claims":"claims"}')
            run.assert_not_called()

    def test_expired_source_after_inference_cannot_handoff(self):
        from penny.runtime.proposal_source_review import parse_source_review
        content = "Synthetic source"
        self.policy.source_review = parse_source_review({
            "sources": [{"source_id": "s", "url": "https://example.org/",
                         "captured_at": 899, "content": content,
                         "sha256": sha256(content.encode()).hexdigest()}],
            "max_source_age": 100, "max_receipt_age": 60, "key_hex": "ab"*32})
        with patch("penny.runtime.bound_proposal_worker.prepare_turn",
                   return_value=self.turn), \
             patch("penny.runtime.bound_proposal_worker.run_bound_company") as run:
            with self.assertRaisesRegex(RuntimeError, "stale or future"):
                self.apply('{"proposal":{},"research_claims":[]}')
            run.assert_not_called()

    def test_qc_model_output_cannot_issue_receipt(self):
        self.turn=ProposalTurn("qc","a"*64,"approved input")
        self.context["profile"]="qc"
        with self.assertRaisesRegex(ValueError,"Only Research"):
            self.apply('{"action":"verify"}')

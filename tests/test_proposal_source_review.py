"""Verify actual quote comparison and trusted receipt routing."""
from contextlib import contextmanager
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.common import canonical_bytes
from penny.runtime.bound_proposal_inputs import ProposalInputs
from penny.runtime.bound_proposal_review import run_proposal_review
from penny.runtime.native_decision_history import DecisionLane
from penny.runtime.proposal_qc_receipt import verify_qc_receipt
from penny.runtime.proposal_source_review import parse_source_review, inspect_sources, PROPOSAL_FIELDS


class SourceReviewTests(unittest.TestCase):
    def setUp(self):
        content="Sample observed price: 5 USD\nAnother line."
        self.cfg={"sources":[{"source_id":"source-1","url":"https://example.org/product",
            "captured_at":990,"content":content,"sha256":sha256(content.encode()).hexdigest()}],
            "max_source_age":100,"max_receipt_age":60,"key_hex":"ab"*32}
        self.review=parse_source_review(self.cfg)
        self.revision=canonical_bytes({k:"Hypothesis or proposed test" for k in PROPOSAL_FIELDS})
        self.evidence=canonical_bytes([{"source_id":"source-1","quote":"Sample observed price: 5 USD"}])
        self.lane=DecisionLane("penny-business","/db","task","/work","proposal",
            "authority","penny-research","qc",2)
        self.context={"profile":"qc","task_id":"task","run_id":2}

    def inspect(self,evidence=None):
        return inspect_sources(self.review,self.revision,
                               self.evidence if evidence is None else evidence,now=1000)

    def test_exact_quote_and_scope(self):
        report=self.inspect()
        self.assertEqual(report["status"],"passed")
        self.assertFalse(report["hypotheses_verified"])
        self.assertFalse(report["production_authorized"])
        self.assertEqual(len(report["checked"]),1)

    def test_fabricated_quote_and_missing_source(self):
        for claims in ([{"source_id":"source-1","quote":"Sample observed price: 50 USD"}],
                       [{"source_id":"foreign","quote":"Another line."}],[]):
            self.assertEqual(self.inspect(canonical_bytes(claims))["status"],"failed")

    def test_structural_failure_logs_only_fixed_validator_location(self):
        invalid = (
            (dict.fromkeys(PROPOSAL_FIELDS, ["private-value"]), self.evidence,
             "proposal.hypothesis"),
            (dict.fromkeys(PROPOSAL_FIELDS, "valid"), b"{}", "research-claims-array"),
            (dict.fromkeys(PROPOSAL_FIELDS, "valid"),
             canonical_bytes([{"source_id":"source-1","quote":"private-value\nsecond line"}]),
             "research_claims[0].quote"),
        )
        for proposal, evidence, stage in invalid:
            with self.subTest(stage=stage), self.assertLogs(
                    "penny.runtime.proposal_source_review", level="WARNING") as logs:
                result=inspect_sources(self.review,canonical_bytes(proposal),evidence,now=1000)
                self.assertEqual(result["status"],"failed")
                self.assertEqual(result["findings"],
                                 [{"source_id":None,"code":"invalid-structured-proposal-or-claims"}])
                self.assertIn(stage,logs.output[0])
                self.assertNotIn("private-value",logs.output[0])

    def test_tampered_source_and_stale_snapshot_never_approve(self):
        with self.assertRaises(RuntimeError):
            inspect_sources(self.review,self.revision,self.evidence,now=1200)
        self.cfg["sources"][0]["content"]="tampered"
        with self.assertRaises(ValueError):
            parse_source_review(self.cfg)

    def test_policy_requires_at_least_one_eligible_exact_line(self):
        source = self.cfg["sources"][0]
        for content in ("x" * 1001, "   ", " padded ", "bad\x00line"):
            with self.subTest(content=content[:20]):
                source.update(content=content, sha256=sha256(content.encode()).hexdigest())
                with self.assertRaisesRegex(ValueError, "no eligible exact quote"):
                    parse_source_review(self.cfg)
        for content in ("x" * 1000, "x" * 1001 + "\nValid exact line"):
            with self.subTest(length=len(content)):
                source.update(content=content, sha256=sha256(content.encode()).hexdigest())
                review = parse_source_review(self.cfg)
                quote = content.splitlines()[-1]
                claims = canonical_bytes([{"source_id": "source-1", "quote": quote}])
                self.assertEqual(inspect_sources(review, self.revision, claims, now=1000)["status"],
                                 "passed")

    @contextmanager
    def connect(self,path):
        yield object()

    def test_review_routes_and_authenticates_exact_evidence(self):
        policy=SimpleNamespace(lane=self.lane,archive_root="/archive",source_review=self.review)
        for evidence,expected in ((self.evidence,"verify"),(b"[]","request_changes")):
            inputs=ProposalInputs(sha256(self.revision).hexdigest(),"a"*64,self.revision,evidence)
            with patch("penny.runtime.bound_proposal_review.read_bound_inputs",return_value=inputs), \
                 patch("penny.runtime.bound_proposal_review.run_bound_company") as run:
                run_proposal_review(self.context,policy,connect=self.connect,clock=lambda:1000)
                message=run.call_args.args[2]
                kw=run.call_args.kwargs
                self.assertEqual(message["action"],expected)
                verify_qc_receipt(self.lane,message,kw["evidence"],kw["qc_receipt"],
                                  key=self.review.key,now=1000,max_age=60)

    def test_source_expires_between_inspection_and_receipt(self):
        policy=SimpleNamespace(lane=self.lane,archive_root="/archive",source_review=self.review)
        inputs=ProposalInputs(sha256(self.revision).hexdigest(),"a"*64,self.revision,self.evidence)
        # Source remains fresh during inspection and provenance recheck,
        # then expires immediately before the trusted signer is invoked.
        ticks=iter((1000,1000,1090,1091))
        with patch("penny.runtime.bound_proposal_review.read_bound_inputs",return_value=inputs), \
             patch("penny.runtime.bound_proposal_review.issue_qc_receipt") as issue, \
             patch("penny.runtime.bound_proposal_review.run_bound_company") as run:
            with self.assertRaisesRegex(RuntimeError,"stale or future"):
                run_proposal_review(self.context,policy,connect=self.connect,
                                    clock=lambda:next(ticks))
            issue.assert_not_called()
            run.assert_not_called()

    def test_stale_source_never_issues_receipt(self):
        policy=SimpleNamespace(lane=self.lane,archive_root="/archive",source_review=self.review)
        inputs=ProposalInputs(sha256(self.revision).hexdigest(),"a"*64,self.revision,self.evidence)
        with patch("penny.runtime.bound_proposal_review.read_bound_inputs",return_value=inputs), \
             patch("penny.runtime.bound_proposal_review.issue_qc_receipt") as issue:
            with self.assertRaises(RuntimeError):
                run_proposal_review(self.context,policy,connect=self.connect,clock=lambda:1200)
            issue.assert_not_called()

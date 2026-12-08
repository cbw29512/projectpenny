"""Private evidence and native bound company bridge integration regressions."""
from contextlib import contextmanager
from hashlib import sha256
from unittest.mock import patch
import unittest

from penny.runtime.bound_company import run_bound_company
from penny.runtime.proposal_evidence import archive_evidence, load_evidence
from penny.runtime.proposal_qc_receipt import issue_qc_receipt
import test_native_proposal as fixtures


class BoundCompanyTests(unittest.TestCase):
    def setUp(self):
        self.case = c = fixtures.ProposalTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.base = c.case
        self.revision = b"synthetic proposal"
        self.evidence = b"synthetic retrieval evidence"
        self.connections = 0
        self.active = False
        p = patch("penny.runtime.bound_company._claim")
        self.claim = p.start()
        self.addCleanup(p.stop)

    @contextmanager
    def connect(self, path):
        self.assertFalse(self.active)
        self.connections += 1
        self.active = True
        try:
            yield self.base.conn
        finally:
            self.active = False

    def start(self, role, action, recipient):
        c = self.case
        c.start(role,action,recipient,sha256(self.revision).hexdigest())
        c.message["evidence_sha256"] = sha256(self.evidence).hexdigest()

    def apply(self, **kwargs):
        c = self.case
        return run_bound_company(c.context,self.base.lane,c.message,
            archive_root=self.base.archive,connect=self.connect,
            clock=lambda:c.run.started_at,**kwargs)

    def test_research_and_qc_preserve_exact_bytes(self):
        self.start("research","submit","qc")
        self.assertEqual(self.apply(revision=self.revision,evidence=self.evidence)["state"],"review")
        self.start("qc","verify","penny")
        c = self.case
        self.evidence = b"independent QC review"
        c.message["evidence_sha256"] = sha256(self.evidence).hexdigest()
        key = b"q"*32
        receipt = issue_qc_receipt(self.base.lane,c.message,self.evidence,
                                    key=key,now=c.run.started_at)
        self.assertEqual(self.apply(evidence=self.evidence,qc_receipt=receipt,
                         qc_key=key,max_qc_age=60)["state"],"decision")
        self.assertEqual(load_evidence(self.base.archive,self.base.lane,"revision",
                         c.message["revision_sha256"]),self.revision)
        self.assertEqual(load_evidence(self.base.archive,self.base.lane,"qc-evidence",
                         c.message["evidence_sha256"]),self.evidence)

    def test_bad_bytes_never_advance(self):
        self.start("research","submit","qc")
        with self.assertRaisesRegex(ValueError,"bytes differ"):
            self.apply(revision=b"wrong",evidence=self.evidence)
        self.base.kb.request_review.assert_not_called()

    def test_ack_loss_recovers_on_fresh_connection(self):
        self.start("research","submit","qc")
        c = self.case
        def interrupted(*args,**kwargs):
            c.review(*args,**kwargs)
            raise OSError("lost acknowledgement")
        self.base.kb.request_review.side_effect = interrupted
        # Simulated native end timestamp is started_at+1, so the prepared
        # intent must use started_at and recovery must observe ended_at.
        ticks = iter((c.run.started_at,c.run.started_at+2))
        result = run_bound_company(c.context,self.base.lane,c.message,
            archive_root=self.base.archive,connect=self.connect,clock=lambda:next(ticks),
            revision=self.revision,evidence=self.evidence)
        self.assertEqual(result["state"],"review")
        self.assertFalse(result["native_mutation"])
        self.assertEqual(self.connections,2)
        self.base.kb.request_review.assert_called_once()

    def test_failed_claim_does_not_archive_or_recover(self):
        self.start("research","submit","qc")
        self.claim.side_effect = ValueError("stale claim")
        with self.assertRaisesRegex(ValueError,"stale claim"):
            self.apply(revision=self.revision,evidence=self.evidence)
        self.assertEqual(list(self.base.archive.iterdir()),[])
        self.assertEqual(self.connections,1)

    def test_evidence_cannot_cross_proposal_scope(self):
        from dataclasses import replace
        lane = self.base.lane
        digest = sha256(self.revision).hexdigest()
        archive_evidence(self.base.archive,lane,"revision",digest,self.revision)
        with self.assertRaises(FileNotFoundError):
            load_evidence(self.base.archive,replace(lane,proposal_id="other"),"revision",digest)

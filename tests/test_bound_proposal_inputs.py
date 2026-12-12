"""Role-scoped evidence tests against existing native handoff fixtures."""
from hashlib import sha256
import unittest
from unittest.mock import patch

import test_bound_company as fixture
from penny.runtime.bound_proposal_inputs import read_bound_inputs
from penny.runtime.proposal_qc_receipt import issue_qc_receipt


class ProposalInputTests(unittest.TestCase):
    def setUp(self):
        self.fixture = f = fixture.BoundCompanyTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        p = patch("penny.runtime.bound_proposal_inputs._claim",f.claim)
        p.start()
        self.addCleanup(p.stop)
        p = patch("penny.runtime.bound_proposal_inputs.kernel",return_value=f.base.kb)
        p.start()
        self.addCleanup(p.stop)
        f.start("research","submit","qc")
        f.apply(revision=f.revision,evidence=f.evidence)
        self.research_evidence = f.evidence

    def inputs(self):
        f = self.fixture
        return read_bound_inputs(f.base.conn,f.base.lane,f.case.context,
            archive_root=f.base.archive,now=f.case.run.started_at)

    def qc(self,action,recipient):
        f = self.fixture
        f.start("qc",action,recipient)

    def finish_qc(self):
        f = self.fixture
        c = f.case
        f.evidence = b"independent findings"
        c.message["evidence_sha256"] = sha256(f.evidence).hexdigest()
        key = b"q"*32
        receipt = issue_qc_receipt(f.base.lane,c.message,f.evidence,
                                  key=key,now=c.run.started_at)
        f.apply(evidence=f.evidence,qc_receipt=receipt,qc_key=key,max_qc_age=60)

    def test_qc_and_ceo_inputs(self):
        f = self.fixture
        self.qc("verify","penny")
        inputs = self.inputs()
        self.assertEqual(inputs.revision,f.revision)
        self.assertEqual(inputs.research_evidence,self.research_evidence)
        self.assertIsNone(inputs.qc_evidence)
        self.finish_qc()
        f.start("penny","select","research")
        inputs = self.inputs()
        self.assertEqual(inputs.research_evidence,self.research_evidence)
        self.assertEqual(inputs.qc_evidence,f.evidence)

    def test_research_correction_inputs(self):
        f = self.fixture
        self.qc("request_changes","research")
        self.finish_qc()
        f.start("research","revise","qc")
        self.assertEqual(self.inputs().qc_evidence,f.evidence)

    def test_reject_stale_claim(self):
        f = self.fixture
        self.qc("verify","penny")
        f.claim.side_effect = ValueError("stale claim")
        with self.assertRaisesRegex(ValueError,"stale claim"):
            self.inputs()

    def test_reject_missing_terminal(self):
        self.qc("verify","penny")
        self.fixture.base.events.pop(-2)
        with self.assertRaises(ValueError):
            self.inputs()

    def test_recheck_claim_before_release(self):
        f = self.fixture
        self.qc("verify","penny")
        f.claim.side_effect = [None,ValueError("lost claim")]
        with self.assertRaisesRegex(ValueError,"lost claim"):
            self.inputs()

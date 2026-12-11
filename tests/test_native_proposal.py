"""Exercise the complete native handoff chain with real private intents."""
from hashlib import sha256
import unittest
from types import SimpleNamespace as Row
from unittest.mock import patch

from penny.qc.common import canonical_sha256
from penny.runtime.native_proposal import apply_native_handoff, reconcile_native_handoff
from penny.runtime.native_decision import apply_native_decision
from penny.runtime.proposal_qc_receipt import issue_qc_receipt
import test_native_decision as fixtures


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.case = c = fixtures.NativeDecisionTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        c.events.clear()
        for record in c.archive.glob("*.json"):
            record.unlink()  # Start the separate synthetic lifecycle from new.
        c.kb.list_runs.return_value = []
        c.kb.request_review.side_effect = self.review
        c.kb.request_changes.side_effect = self.correct
        for name in ("native_proposal", "native_proposal_history"):
            p = patch("penny.runtime." + name + ".kernel", return_value=c.kb)
            p.start()
            self.addCleanup(p.stop)
        p = patch("penny.runtime.native_proposal._claim")
        self.claim = p.start()
        self.addCleanup(p.stop)

    def start(self, role, action, recipient, revision="a"*64, previous=None):
        c = self.case
        runs = c.kb.list_runs.return_value
        rid = len(runs)+1
        profile = {"research":"penny-research","qc":"qc","penny":"penny"}[role]
        run = Row(id=rid, profile=profile, started_at=rid*10,
                  ended_at=None, outcome=None)
        runs.append(run)
        c.events.append(Row(id=len(c.events)+1,run_id=rid,kind="claimed",
            payload={"source_status":"ready" if role=="research" else "review"}))
        self.run = run
        self.context = dict(c.context,run_id=rid,profile=profile)
        self.message = dict(c.message, message_id=f"m{rid}",run_id=str(rid),
            sender=role,recipient=recipient,action=action,revision_sha256=revision,
            previous_revision_sha256=previous)
        self.qc_args = {}
        if role == "qc":
            evidence = b"synthetic independent QC evidence"
            self.message["evidence_sha256"] = sha256(evidence).hexdigest()
            key = b"q" * 32  # Synthetic fixture, never a deployment secret.
            self.qc_args = {"qc_evidence":evidence, "qc_key":key, "max_qc_age":60,
                "qc_receipt":issue_qc_receipt(c.lane, self.message, evidence,
                                              key=key, now=run.started_at)}

    def review(self, conn, task_id, **kw):
        r = self.run
        self.assertEqual(kw["expected_run_id"],r.id)
        r.outcome,r.status,r.ended_at="review_requested","review",r.started_at+1
        r.summary,r.metadata=kw["summary"],kw["metadata"]
        self.case.events.append(Row(id=len(self.case.events)+1,run_id=r.id,
            kind="review_requested",payload={"implementer":r.profile,"reviewer":kw["reviewer"]}))
        return True

    def correct(self, conn, task_id, **kw):
        r = self.run
        self.assertEqual(kw["expected_run_id"],r.id)
        r.outcome,r.status,r.ended_at="changes_requested","ready",r.started_at+1
        r.summary=kw["reason"]
        self.case.events.append(Row(id=len(self.case.events)+1,run_id=r.id,
            kind="changes_requested",payload={"reason":r.summary,"implementer":"penny-research",
                                               "reviewer":"qc","status":"ready"}))
        return True,"penny-research"

    def apply(self):
        c = self.case
        return apply_native_handoff(c.conn,c.lane,self.context,self.message,
            archive_root=c.archive,now=self.run.started_at,**self.qc_args)

    def recover(self):
        c = self.case
        return reconcile_native_handoff(c.conn,c.lane,self.run.id,
            archive_root=c.archive,now=self.run.started_at+2)

    def test_research_rework_qc_and_ceo_decision(self):
        # Match the real owner-staged native board lifecycle.
        self.case.events.extend([
            Row(id=1,run_id=None,kind="created",payload={"status":"blocked"}),
            Row(id=2,run_id=None,kind="blocked",payload={
                "reason":"initial_status","status":"blocked","actor":"owner"}),
            Row(id=3,run_id=None,kind="unblocked",payload={}),
        ])
        self.start("research","submit","qc")
        self.assertEqual(self.apply()["state"],"review")
        self.start("qc","request_changes","research")
        self.assertEqual(self.apply()["state"],"correction")
        self.start("research","revise","qc","b"*64,"a"*64)
        self.assertEqual(self.apply()["state"],"review")
        self.start("qc","verify","penny","b"*64)
        self.assertEqual(self.apply()["state"],"decision")
        self.start("penny","reject","research","b"*64)
        c = self.case
        def finish(conn,task_id,**kw):
            r=self.run
            r.outcome,r.status,r.ended_at="completed","done",r.started_at+1
            r.summary,r.metadata=kw["summary"],kw["metadata"]
            c.events.append(Row(id=len(c.events)+1,run_id=r.id,kind="completed",payload={}))
            return True
        c.kb.complete_task.side_effect=finish
        result=apply_native_decision(c.conn,c.lane,self.context,self.message,c.detail,
            archive_root=c.archive,now=self.run.started_at)
        self.assertEqual(result["state"],"rejected")
        self.assertEqual(c.kb.request_review.call_count,3)
        c.kb.request_changes.assert_called_once()
        c.kb.complete_task.assert_called_once()

    def test_evidence_only_correction_preserves_proposal_and_requires_new_review(self):
        self.start("research","submit","qc")
        original_evidence=self.message["evidence_sha256"]
        self.apply()
        self.start("qc","request_changes","research")
        self.apply()
        self.start("research","revise","qc","a"*64,"a"*64)
        self.message["evidence_sha256"]=original_evidence
        with self.assertRaisesRegex(ValueError,"Unchanged correction"):
            self.apply()
        self.message["evidence_sha256"]=sha256(b"corrected quotation").hexdigest()
        self.assertEqual(self.apply()["state"],"review")
        self.assertEqual(self.recover()["state"],"review")
        self.start("qc","verify","penny")
        self.assertEqual(self.apply()["state"],"decision")
        self.case.kb.request_changes.assert_called_once()
        self.assertEqual(self.case.kb.request_review.call_count,3)

    def test_interrupted_acknowledgement_recovered_without_replay(self):
        self.start("research","submit","qc")
        def interrupted(*a,**kw):
            self.review(*a,**kw)
            raise OSError("ack lost")
        self.case.kb.request_review.side_effect=interrupted
        with self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.recover()["state"],"review")
        self.case.kb.request_review.assert_called_once()

    def test_unverified_qc_cannot_forward(self):
        self.start("research","submit","qc")
        self.apply()
        self.start("qc","verify","penny")
        self.qc_args={}
        with self.assertRaisesRegex(ValueError,"receipt"):
            self.apply()
        self.case.kb.request_review.assert_called_once()

    def test_stale_revision_cannot_forward(self):
        self.start("research","submit","qc")
        self.apply()
        self.start("qc","verify","penny","b"*64)
        with self.assertRaisesRegex(ValueError,"revision"):
            self.apply()
        self.case.kb.request_review.assert_called_once()

    def test_forged_receipt_cannot_forward(self):
        self.start("research","submit","qc")
        self.apply()
        self.start("qc","verify","penny")
        self.qc_args["qc_receipt"]["tag"] = "0"*64
        with self.assertRaisesRegex(ValueError,"authentication"):
            self.apply()
        self.case.kb.request_review.assert_called_once()

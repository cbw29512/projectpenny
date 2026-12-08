"""Native lifecycle evidence with real private storage and simulated Hermes rows."""
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, patch

from penny.qc.common import canonical_sha256
from penny.runtime.decision_archive import load_decision
from penny.runtime.native_decision import apply_native_decision, reconcile_native_decision
from penny.runtime.native_decision_history import DecisionLane, metadata


class NativeDecisionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.root.chmod(0o700)
        db = self.root / "native.db"
        self.conn = sqlite3.connect(db)
        self.addCleanup(self.conn.close)
        self.archive = self.root / "archive"
        self.archive.mkdir(mode=0o700)
        workspace = self.root / "workspace"
        workspace.mkdir()
        self.lane = DecisionLane("company", str(db), "t_research", str(workspace),
                                 "proposal-1", "approved", "penny-research", "qc", 2)
        self.detail = {"topic":"coloring", "rationale":"Demand not established",
                       "next_research_question":"Find evidence of demand"}
        common = {"proposal_id":"proposal-1", "task_id":"t_research",
                  "authority_ref":"approved", "revision_sha256":"a"*64,
                  "previous_revision_sha256":None}
        self.qc = dict(common, message_id="qc-1", run_id="2", sender="qc",
                       recipient="penny", action="verify", evidence_sha256="b"*64)
        self.message = dict(common, message_id="decision-1", run_id="3", sender="penny",
                            recipient="research", action="reject",
                            evidence_sha256=canonical_sha256(self.detail))
        self.context = {"task_id":"t_research", "run_id":3, "profile":"penny",
                        "board":"company", "db":str(db), "workspace":str(workspace)}
        self.run = Row(id=3, profile="penny", started_at=90, ended_at=None, outcome=None)
        self.qc_run = Row(id=2, profile="qc", started_at=70, ended_at=80,
                          outcome="review_requested", status="review", metadata=metadata(self.qc))
        self.research = Row(id=1, profile="penny-research", started_at=10, ended_at=60,
                            outcome="review_requested",
                            metadata={"penny_proposal_revision_sha256":"a"*64})
        self.events = [Row(id=1, run_id=1, kind="review_requested",
                          payload={"implementer":"penny-research","reviewer":"qc"}),
                       Row(id=2, run_id=2, kind="claimed", payload={"source_status":"review"}),
                       Row(id=3, run_id=2, kind="review_requested",
                           payload={"implementer":"qc","reviewer":"penny"}),
                       Row(id=4, run_id=3, kind="claimed", payload={"source_status":"review"})]
        self.kb = Mock()
        self.kb.list_runs.return_value = [self.research, self.qc_run, self.run]
        self.kb.list_events.return_value = self.events
        self.kb.complete_task.side_effect = self.complete
        for name in ("native_decision", "native_decision_history"):
            patcher = patch("penny.runtime." + name + ".kernel", return_value=self.kb)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("penny.runtime.native_decision._claim")
        self.claim = patcher.start()
        self.addCleanup(patcher.stop)

    def complete(self, conn, task_id, **kw):
        self.assertEqual(kw["expected_run_id"], 3)
        self.run.outcome, self.run.status, self.run.ended_at = "completed", "done", 100
        self.run.metadata, self.run.summary = kw["metadata"], kw["summary"]
        self.events.append(Row(id=5, run_id=3, kind="completed", payload={}))
        return True

    def apply(self):
        return apply_native_decision(self.conn, self.lane, self.context, self.message,
            self.detail, self.qc, verified_qc_sha256=canonical_sha256(self.qc),
            archive_root=self.archive, now=99)

    def recover(self):
        return reconcile_native_decision(self.conn, self.lane, 3,
                                         archive_root=self.archive, now=101)

    def test_native_completion_and_durable_feedback(self):
        result = self.apply()
        self.assertEqual(result["state"], "rejected")
        self.assertTrue(result["native_mutation"])
        self.assertEqual(self.recover(), {**result, "native_mutation":False})
        self.assertIn("Demand not established",
                      load_decision(self.archive, result["receipt"], now=101)["lesson"])
        self.kb.complete_task.assert_called_once()
        self.assertEqual(self.claim.call_count, 2)

    def test_acknowledgement_loss_recovers_without_repeat(self):
        def interrupted(*args, **kw):
            self.complete(*args, **kw)
            raise OSError("ack lost")
        self.kb.complete_task.side_effect = interrupted
        with self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.recover()["state"], "rejected")
        self.kb.complete_task.assert_called_once()

    def test_no_transition_proof_pending_not_replayed(self):
        self.kb.complete_task.side_effect = OSError("before commit")
        with self.assertRaises(OSError):
            self.apply()
        self.assertEqual(self.recover()["status"], "pending")
        with self.assertRaisesRegex(RuntimeError, "Existing"):
            self.apply()
        self.kb.complete_task.assert_called_once()

    def test_stale_revision_and_missing_native_qc_proof_refused(self):
        self.research.metadata["penny_proposal_revision_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "Research revision"):
            self.apply()
        self.research.metadata["penny_proposal_revision_sha256"] = "a"*64
        self.qc_run.metadata["penny_proposal_message_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.apply()
        self.kb.complete_task.assert_not_called()

    def test_unowned_worker_cannot_create_intent(self):
        self.claim.side_effect = ValueError("stale claim")
        with self.assertRaisesRegex(ValueError, "stale claim"):
            self.apply()
        self.assertEqual(list(self.archive.iterdir()), [])
        self.kb.complete_task.assert_not_called()

    def test_tampered_terminal_refuses_recovery(self):
        self.apply()
        self.run.metadata["penny_proposal_message_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "terminal"):
            self.recover()
        self.kb.complete_task.assert_called_once()

    def test_producer_workspace_cannot_hold_private_decision_archive(self):
        self.archive = Path(self.lane.workspace)
        with self.assertRaisesRegex(ValueError, "overlaps"):
            self.apply()
        self.kb.complete_task.assert_not_called()

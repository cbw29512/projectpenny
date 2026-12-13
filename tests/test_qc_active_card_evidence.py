"""Card receipt evidence never mutates native tasks or treats status as proof."""
from pathlib import Path
from types import SimpleNamespace as R
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from active_card_evidence import card_evidence


class CardEvidenceTests(unittest.TestCase):
    def test_actual_terminal_receipt_and_input_scope(self):
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"fixture.db"
            with sqlite3.connect(db) as conn:
                card=dict(id="one",status="done",assignee="qc")
                task=R(status="done",assignee="qc",current_run_id=None,block_kind=None)
                kb=Mock()
                kb.get_task.return_value=task
                kb.list_runs.return_value=[R(id=4,profile="qc",ended_at=90,outcome="completed")]
                policy=R(db=str(db),submission=object(),review=R(reviewer_profile="qc"),
                    receipt_root="receipt",good_root="good",limits=object())
                load=Mock(return_value=policy)
                proof=Mock(return_value=dict(status="reconciled",native_mutation=False,
                    reviewer_run_id=4,task_id="one",verdict="pass"))
                def read():
                    return card_evidence(conn,card,100,kb=kb,load=load,reconcile=proof)
                self.assertEqual(read()["receipt"],"pass")
                self.assertTrue(proof.call_args.kwargs["read_only"])
                proof.return_value["native_mutation"]=True
                self.assertEqual(read()["receipt"],"unverified")
                proof.return_value.update(native_mutation=False,verdict="fail")
                card.update(status="ready",assignee="penny")
                task.status="ready";task.assignee="penny"
                kb.list_runs.return_value[0].outcome="changes_requested"
                self.assertEqual(read()["receipt"],"fail")
                card["status"]=task.status="blocked"
                task.block_kind="needs_input"
                self.assertTrue(read()["input_requested"])
                task.block_kind="capability"
                self.assertFalse(read()["input_requested"])

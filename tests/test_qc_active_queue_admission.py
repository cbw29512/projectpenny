"""Regression: native held queue presentation never mutates the scheduler."""
from contextlib import redirect_stdout
from io import StringIO
import json
import logging
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from patch_active_queue_admission import patch_python, patch_js, PLANNED


class QueueAdmissionTests(unittest.TestCase):
    def test_read_only_missing_policy_projection(self):
        ns={"__name__":"queue_test"}
        exec(patch_python((ROOT/"scripts/active_company_cards.py").read_text()),ns)
        with TemporaryDirectory() as tmp:
            home=Path(tmp).resolve()
            db=home/".hermes/kanban/boards/penny-business/kanban.db"
            db.parent.mkdir(parents=True)
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE tasks(id TEXT,title TEXT,status TEXT,assignee TEXT,idempotency_key TEXT)")
                conn.executemany("INSERT INTO tasks VALUES(?,?,?,?,?)",[
                    (PLANNED[0],"Planned","blocked","penny",None),
                    ("t_7ebe22d4","Maintenance","blocked","penny",None),
                    ("t_15b3dc44","Active","running","penny",None),
                    ("t_c8e1a50b","Underdark","blocked","penny","owner-backlog-v1:monster-underdark"),
                    ("t_b2925ab7","Aesop","blocked","penny","owner-backlog-v1:aesop-catalog"),
                    ("t_11111111","Other failure","blocked","penny","other:job"),
                    ("t_22222222","Other role","blocked","qc","owner-backlog-v1:other")])
            before=db.read_bytes()
            out=StringIO()
            level=logging.root.manager.disable
            try:
                with patch("pathlib.Path.home",return_value=home),redirect_stdout(out), \
                     patch("penny.qc.bound_runtime_policy.load_policy",side_effect=FileNotFoundError):
                    exec(ns["REMOTE"],{})
            finally:
                logging.disable(level)
            row=json.loads(out.getvalue())
            self.assertEqual(db.read_bytes(),before)
            self.assertEqual(row["schema"],"penny-native-cards/v2")
            self.assertIsNotNone(ns["validate"](row,row["sampled_at"]))
            cards={r["id"]:r for r in row["cards"]}
            self.assertEqual(cards[PLANNED[0]]["admission"],"policy_missing")
            self.assertEqual(cards[PLANNED[0]]["status"],"blocked")
            self.assertEqual(cards["t_7ebe22d4"]["admission"],"not_applicable")
            self.assertEqual(cards["t_15b3dc44"]["admission"],"not_applicable")
            for tid in ("t_c8e1a50b","t_b2925ab7"):
                self.assertEqual(cards[tid]["admission"],"policy_missing")
                self.assertEqual(cards[tid]["status"],"blocked")
            for tid in ("t_11111111","t_22222222"):
                self.assertEqual(cards[tid]["admission"],"not_applicable")

    def test_render_preserves_native_status(self):
        js=patch_js((ROOT/"scripts/active_company_cards.js").read_text())
        self.assertIn("row.admission==='policy_missing'",js)
        self.assertIn("HELD · awaiting QC policy",js)
        self.assertIn("penny-native-cards/v2",js)
        self.assertIn("if(status==='running')",js)

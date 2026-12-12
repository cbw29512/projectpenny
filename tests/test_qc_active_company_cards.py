"""Native card feed validates actual read-only SQLite projection and freshness."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import active_company_cards as cards
from active_company_cards import REMOTE,validate


class ActiveCompanyCardsTests(unittest.TestCase):
    def test_read_only_native_board(self):
        with TemporaryDirectory() as folder:
            home=Path(folder).resolve()
            db=home/".hermes/kanban/boards/penny-business/kanban.db"
            db.parent.mkdir(parents=True)
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE tasks (id TEXT,title TEXT,status TEXT,assignee TEXT,body TEXT)")
                conn.executemany("INSERT INTO tasks VALUES(?,?,?,?,?)",[
                    ("t_1","Queued","ready","penny","private body"),
                    ("t_2","Finished","done","qc","private body"),
                    ("t_3","Hidden","archived","penny","private body")])
            old=db.read_bytes()
            # Synthetic isolated home; run exactly the fixed remote code.
            from contextlib import redirect_stdout
            from io import StringIO
            out=StringIO()
            with patch("pathlib.Path.home",return_value=home),redirect_stdout(out):
                exec(REMOTE,{})
            result=json.loads(out.getvalue())
            self.assertEqual(db.read_bytes(),old)
            self.assertEqual([r["id"] for r in result["cards"]],["t_1","t_2"])
            self.assertNotIn("private body",out.getvalue())
            self.assertIsNotNone(validate(result,result["sampled_at"]))

    def test_reject_stale_duplicate_and_foreign_fields(self):
        row={"schema":"penny-native-cards/v1","sampled_at":100,
             "cards":[{"id":"t_1","title":"Product","status":"blocked","assignee":"penny"}]}
        self.assertIsNotNone(validate(row,100))
        self.assertIsNone(validate(row,146))
        row["cards"].append(dict(row["cards"][0]))
        self.assertIsNone(validate(row,100))
        row["cards"].pop()
        row["cards"][0]["body"]="Private"
        self.assertIsNone(validate(row,100))


    def test_classified_ssh_failure_does_not_expose_raw_output(self):
        self.assertEqual(cards.classify_failure(255,b"Connection timed out; PRIVATE"),
                         "MacBook SSH unreachable")
        self.assertEqual(cards.classify_failure(1,b"sqlite3.OperationalError: no such column: private"),
                         "Native board schema differs")
        self.assertEqual(cards.classify_failure(255,b"unknown PRIVATE"),"SSH transport failed")

    def test_offline_feed_returns_immediately_and_recovers(self):
        from threading import Lock
        # An actual asynchronous read is exercised deterministically by
        # capturing the worker callback, then running it explicitly.
        with patch.object(cards,"_lock",Lock()), patch.object(cards,"_last",None), \
             patch.object(cards,"_last_attempt",None), patch.object(cards,"Thread") as worker:
            self.assertIsNone(cards.observe_cards())
            worker.return_value.start.assert_called_once()
            self.assertIsNone(cards.observe_cards())
            self.assertEqual(worker.call_count,1)
            row={"schema":"penny-native-cards/v1","sampled_at":int(cards.time()),"cards":[]}
            with patch.object(cards,"fetch",return_value=row):
                worker.call_args.kwargs["target"]()
            self.assertEqual(cards.observe_cards(),row)


if __name__=="__main__":
    unittest.main()

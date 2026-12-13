"""Offline native delivery event regressions; no email or live board."""
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as R
import unittest
from unittest.mock import Mock, patch

from penny.qc.common import canonical_bytes
from penny.qc.nas_delivery_receipt import from_export, delivery_key
from penny.qc.nas_delivery_event import EVENT, publish, delivery_message
from scripts.owner_alert_notifier import HELPER, patch_notifier


class DeliveryEventTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE task_events(task_id,run_id,kind,payload)")
        self.conn.execute("BEGIN IMMEDIATE")
        self.task = "t_195fa06f"
        self.row = {"schema":"penny.owner-good-export/v1","task_id":self.task,
                    "review_run_id":42,"request_sha256":"a"*64,"receipt_sha256":"b"*64,
                    "revision":"c"*64,"files":[{"path":"index.html","sha256":"d"*64,"size_bytes":1}]}
        self.ack = from_export(self.row)
        self.kb = Mock()
        self.kb._append_event.side_effect = lambda c,t,k,p,run_id: c.execute(
            "INSERT INTO task_events VALUES(?,?,?,?)",(t,run_id,k,json.dumps(p)))
        self.sub = {"task_id":self.task,"platform":"email","chat_id":"owner@example.org",
                    "delivery_mode":"notify","notifier_profile":"default",
                    "delivery_metadata":{"penny_owner_alerts":"v1"}}
        self.subscriptions = Mock(return_value=[self.sub])
        self.loader = Mock(return_value=R(receipt_root=str(self.root)))

    def publish(self, ack=None):
        return publish(self.conn,self.ack if ack is None else ack,self.row,self.root,
                       kb=self.kb,subscriptions=self.subscriptions,recipient="owner@example.org")

    def test_exact_replay_appends_one_event(self):
        result = self.publish()
        self.assertEqual(self.publish(),result)
        self.kb._append_event.assert_called_once()
        self.assertEqual(self.conn.execute("SELECT count(*) FROM task_events").fetchone()[0],1)
        self.assertIn(self.ack["revision"],delivery_message(self.task,42,self.ack,load_policy=self.loader))
        self.assertIn(self.task+"-"+self.ack["request_sha256"],
                      delivery_message(self.task,42,self.ack,load_policy=self.loader))

    def test_missing_route_recovers_on_next_ack(self):
        self.subscriptions.return_value=[]
        with self.assertRaises(ValueError):
            self.publish()
        self.kb._append_event.assert_not_called()
        self.assertTrue((self.root/(delivery_key(self.ack)+".json")).is_file())
        self.subscriptions.return_value=[self.sub]
        self.publish()
        self.kb._append_event.assert_called_once()

    def test_transaction_rollback_replays_receipt_without_duplicate(self):
        self.publish()
        self.conn.rollback()
        self.conn.execute("BEGIN IMMEDIATE")
        self.publish()
        self.assertEqual(self.conn.execute("SELECT count(*) FROM task_events").fetchone()[0],1)

    def test_foreign_ack_and_unbacked_event_refused(self):
        self.assertIsNone(delivery_message(self.task,42,self.ack,load_policy=self.loader))
        with self.assertRaises(ValueError):
            self.publish({**self.ack,"revision":"e"*64})
        self.kb._append_event.assert_not_called()
        self.publish()
        for payload,run in (({**self.ack,"revision":"e"*64},42),(self.ack,43),
                            ({**self.ack,"text":"untrusted"},42)):
            self.assertIsNone(delivery_message(self.task,run,payload,load_policy=self.loader))

    def test_native_filter_only_after_delivery_and_no_wake(self):
        self.publish()
        ns={"logger":Mock(),"_safe_review_reason":lambda s,n:s[:n]}
        exec(HELPER,ns)
        event=R(id=12,kind=EVENT,payload=self.ack,run_id=42)
        n=R(sub=self.sub,board_slug="penny-business",platform_str="email",
            task_id=self.task,task=R(status="done",current_run_id=None),
            d={"events":[event]},platform_cls=lambda s:s,runner=R(config=R(platforms={
                "email":R(enabled=True,home_channel=R(chat_id="owner@example.org"))})))
        fmt=ns["_penny_owner_alert_message"]
        with patch("penny.qc.bound_runtime_policy.load_policy",self.loader):
            self.assertIn("NAS delivery verified",fmt(n,event))
            self.assertIsNone(fmt(n,R(id=12,kind="completed",payload={})))
            n.task.status="review"
            self.assertIsNone(fmt(n,event))
            n.task.status="done"
            n.d["events"].append(R(id=13,kind="completed"))
            self.assertIsNone(fmt(n,event))
            n.d["events"]=[event]
            self.sub["delivery_mode"]="notify+wake"
            self.assertIsNone(fmt(n,event))

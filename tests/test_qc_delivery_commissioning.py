"""Commissioning must distinguish event claims from successful sends."""
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace as R
import unittest
from unittest.mock import Mock

from penny.qc.nas_delivery_event import owner_subscription
from scripts.verify_delivery_commissioning import check_source, checkpoint


class CommissioningTests(unittest.TestCase):
    def setUp(self):
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE task_events(id,task_id,run_id,kind,payload)")
        self.task="t_195fa06f"
        self.kb=Mock()
        self.kb.get_task.return_value=R(status="blocked")
        self.kb.list_runs.return_value=[R(id=42,outcome="completed")]
        self.sub={"platform":"email","chat_id":"owner@example.org","notifier_profile":"default",
                  "delivery_mode":"notify","delivery_metadata":{"penny_owner_alerts":"v1"},
                  "last_event_id":10,"last_ping_event_id":0}
        self.subs=Mock(return_value=[self.sub])
        self.verify=Mock(return_value=True)

    def report(self):
        return checkpoint(self.conn,self.task,kb=self.kb,subscriptions=self.subs,
            recipient="owner@example.org",verify_receipt=self.verify,
            owner_subscription=owner_subscription)

    def event(self):
        self.kb.get_task.return_value.status="done"
        self.conn.execute("INSERT INTO task_events VALUES(?,?,?,?,?)",
                          (11,self.task,42,"penny_nas_delivered","{}"))

    def test_pending_requires_approved_route(self):
        self.assertEqual(self.report()["notification"],"awaiting_acceptance")
        self.verify.assert_not_called()
        self.sub["delivery_mode"]="notify+wake"
        with self.assertRaises(ValueError):
            self.report()
        self.sub["delivery_mode"]="notify"
        self.subs.return_value=[]
        with self.assertRaises(ValueError):
            self.report()

    def test_completion_not_delivery_and_claim_not_send(self):
        self.kb.get_task.return_value.status="done"
        self.assertEqual(self.report()["notification"],"awaiting_delivery_event")
        self.event()
        self.assertEqual(self.report()["notification"],"queued")
        self.sub["last_event_id"]=11
        self.assertEqual(self.report()["notification"],"claimed_or_consumed_without_send_checkpoint")
        self.sub["last_ping_event_id"]=11
        self.assertEqual(self.report()["notification"],"adapter_send_checkpointed")
        self.sub["last_ping_event_id"]=12
        self.assertEqual(self.report()["notification"],"checkpoint_superseded")

    def test_missing_receipt_duplicate_event_refused(self):
        self.event()
        self.verify.return_value=False
        with self.assertRaises(ValueError):
            self.report()
        self.verify.return_value=True
        self.event()
        with self.assertRaises(ValueError):
            self.report()

    def test_exact_source_and_symlink_refusal(self):
        with TemporaryDirectory() as folder:
            live=Path(folder).resolve()
            target=live/"module.py"
            target.write_bytes(b"expected")
            expected=sha256(b"expected").hexdigest()
            check_source(live,"module.py",expected)
            target.write_bytes(b"foreign")
            with self.assertRaises(ValueError):
                check_source(live,"module.py",expected)
            target.unlink()
            (live/"other").write_bytes(b"expected")
            target.symlink_to(live/"other")
            with self.assertRaises(ValueError):
                check_source(live,"module.py",expected)

    def test_timer_requires_preflight_before_first_pass(self):
        source=(Path(__file__).resolve().parents[1]/
                "scripts/install_accepted_delivery_timer.sh").read_text()
        self.assertIn("verify_delivery_commissioning.py",source)
        self.assertLess(source.index("--receipt-sha256"),source.index("# First pass"))
        self.assertIn("--task-id '$task'",source)
        self.assertIn('REMOTE_DIR="$REMOTE_BASE/$REV-$ATTEMPT"',source)
        self.assertIn('APP="$BASE/$REV-$ATTEMPT"',source)
        self.assertIn("TimeoutStartSec=600",source)

    def test_direct_owner_tools_bootstrap_default_home_before_gateway_config(self):
        root=Path(__file__).resolve().parents[1]/"scripts"
        for name in ("install_owner_alert_route.py","verify_delivery_commissioning.py",
                     "export_accepted_product.py"):
            with self.subTest(name=name):
                source=(root/name).read_text()
                self.assertLess(source.index('os.environ["HERMES_HOME"]'),
                                source.index("load_hermes_dotenv("))
                self.assertLess(source.index("load_hermes_dotenv("),
                                source.index("from gateway.config"))
                self.assertIn("load_external_secrets=False",source)
                if name=="export_accepted_product.py":
                    self.assertIn("if args.record_delivery:\n            from hermes_cli.env_loader",source)
                    self.assertLess(source.index("load_hermes_dotenv("),
                                    source.index('conn.execute("BEGIN IMMEDIATE"'))

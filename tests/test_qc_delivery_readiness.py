"""Recurring delivery tests; no SSH, production board or live NAS."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from penny.qc.common import canonical_bytes
from scripts.export_accepted_product import export_ready
from scripts.deliver_accepted_product import deliver
from scripts.sync_accepted_products import delivery_pass


class DeliveryReadinessTests(unittest.TestCase):
    def setUp(self):
        self.task = "t_195fa06f"
        self.other = "t_36b0a252"
        self.db = Path("/approved/kanban.db")
        self.kb = Mock()
        self.loader = Mock(return_value=SimpleNamespace(db=str(self.db)))
        self.bundle = Mock(return_value={"verified":True})

    def export(self, ready=True):
        return export_ready(None, self.task, kb=self.kb, load_policy=self.loader,
                            bundle=self.bundle, db=self.db, if_ready=ready)

    def test_pending_never_loads_or_exports(self):
        self.kb.get_task.return_value = SimpleNamespace(status="blocked")
        self.assertEqual(self.export(), {"schema":"penny.owner-good-pending/v1",
                                         "task_id":self.task})
        self.loader.assert_not_called()
        self.bundle.assert_not_called()
        with self.assertRaises(ValueError):
            self.export(False)

    def test_missing_or_unverified_completed_is_error_not_pending(self):
        self.kb.get_task.return_value = None
        with self.assertRaises(ValueError):
            self.export()
        self.kb.get_task.return_value = SimpleNamespace(status="done")
        self.bundle.side_effect = ValueError("Missing verified receipt")
        with self.assertRaises(ValueError):
            self.export()
        self.bundle.assert_called_once()

    def test_completed_requires_existing_verified_export(self):
        self.kb.get_task.return_value = SimpleNamespace(status="done")
        self.assertEqual(self.export(), {"verified":True})
        self.bundle.assert_called_once_with(None, self.task, self.loader.return_value)

    def test_client_pending_requires_exact_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            identity, pin = root/"identity", root/"known_hosts"
            for path in (identity, pin):
                path.touch(mode=0o600)
            reply = {"schema":"penny.owner-good-pending/v1","task_id":self.task}
            exchange = Mock(return_value=canonical_bytes(reply))
            importer = Mock()
            opts = dict(root=root,python="/approved/python",
                exporter="/approved/export.py",identity=identity,known_hosts=pin,
                exchange=exchange,importer=importer)
            self.assertIsNone(deliver(self.task, **opts, if_ready=True))
            self.assertEqual(exchange.call_args.args[0][-1], "--if-ready")
            with self.assertRaises(ValueError):
                deliver(self.task, **opts)
            reply["task_id"] = self.other
            exchange.return_value = canonical_bytes(reply)
            with self.assertRaises(ValueError):
                deliver(self.task, **opts, if_ready=True)
            importer.assert_not_called()

    def test_batch_continues_after_failure_and_keeps_result(self):
        cfg = {"schema":"penny.accepted-delivery-scope/v1",
            "tasks":[self.task,self.other,"t_3992166d"],
            "root":"/approved/good","python":"/approved/python",
            "exporter":"/approved/export.py","identity":"/approved/key",
            "known_hosts":"/approved/pin"}
        sender = Mock(side_effect=[RuntimeError("offline"), None, Path("/good/product")])
        result = delivery_pass(cfg,sender=sender)
        self.assertEqual(result["outcomes"],{self.task:"failed",self.other:"pending",
                                             "t_3992166d":"delivered"})
        self.assertTrue(all(c.kwargs["if_ready"] for c in sender.call_args_list))
        sender.reset_mock()
        with self.assertRaises(ValueError):
            delivery_pass({**cfg,"tasks":[self.task,self.task]},sender=sender)
        sender.assert_not_called()


    def test_installer_generated_scope_requires_receipt(self):
        # Execute the installer's actual configuration generator in isolation;
        # do not run the host checks, SSH commands or systemd activation.
        installer = (Path(__file__).resolve().parents[1] /
                     "scripts/install_accepted_delivery_timer.sh").read_text()
        start = "<<'PY'\n"
        self.assertEqual(installer.count(start), 1)
        code = installer.split(start, 1)[1].split("\nPY\n", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory).resolve()
            subprocess.run([sys.executable, "-I", "-B", "-", str(app),
                            "/approved/good", "/approved/python",
                            "/approved/export.py", "/approved/key",
                            "/approved/pin", self.task], input=code, text=True,
                           check=True, timeout=10)
            cfg = json.loads((app / "delivery.json").read_text())
            self.assertEqual(cfg["schema"], "penny.accepted-delivery-scope/v2")
            self.assertEqual(cfg["tasks"], [self.task])
            sender = Mock(return_value=Path("/good/product"))
            self.assertEqual(delivery_pass(cfg, sender=sender)["outcomes"],
                             {self.task: "delivered"})
            self.assertIs(sender.call_args.kwargs["acknowledge"], True)
            # A receipt failure must not look like a successful delivery.
            sender.side_effect = ValueError("Remote delivery receipt differs")
            self.assertEqual(delivery_pass(cfg, sender=sender)["outcomes"],
                             {self.task: "failed"})
            # Preserve compatibility for already installed v1 configurations.
            sender.reset_mock(side_effect=True)
            delivery_pass({**cfg, "schema": "penny.accepted-delivery-scope/v1"},
                          sender=sender)
            self.assertNotIn("acknowledge", sender.call_args.kwargs)

    def test_installer_can_stage_second_explicit_assignment(self):
        source=(Path(__file__).resolve().parents[1]/
                "scripts/install_accepted_delivery_timer.sh").read_text()
        code=source.split("<<'PY'\n",1)[1].split("\nPY\n",1)[0]
        with tempfile.TemporaryDirectory() as folder:
            app=Path(folder).resolve()
            args=[sys.executable,"-I","-B","-",str(app),"/good","/python",
                  "/export.py","/key","/pin"]
            for invalid in ([self.task,self.task],["t_7ebe22d4"],["not-a-task"],[]):
                failed=subprocess.run(args+invalid,input=code,text=True,capture_output=True)
                self.assertNotEqual(failed.returncode,0)
                self.assertFalse((app/"delivery.json").exists())
            subprocess.run(args+[self.task,self.other],input=code,text=True,check=True)
            self.assertEqual(json.loads((app/"delivery.json").read_text())["tasks"],
                             [self.task,self.other])


if __name__ == "__main__":
    unittest.main()

import json
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from penny.brain.mac import MacBrain
from penny.brain.mac_route import MODEL, DIGEST, verify_model
from penny.brain.transport import exchange
from penny.scheduler.storage_state import Claim
from penny.scheduler.worker import run_once, WorkerResult


class PrivateRoutingTests(unittest.TestCase):
    def setUp(self):
        self.store = Mock(dsn="test")
        self.local = Mock()
        self.mac = Mock()
        self.local.generate.return_value = "Penny here."
        self.mac.generate.return_value = "Penny here."
        self.mac.generate_with_memory.return_value = "Penny here."
        self.finish = Mock(return_value=True)
        self.recall = Mock(return_value=())

    def execute(self, *, business=False, personal=False):
        self.store.claim.return_value = Claim(uuid4(), uuid4(),
            "Use the Mac please", 1120, business, personal)
        return run_once(self.store, self.local, finish=self.finish,
            clock=lambda: 1000, business_recall=self.recall,
            personal_recall=Mock(return_value=()), private_brain=self.mac)

    def test_prompt_cannot_route(self):
        self.assertEqual(self.execute(), WorkerResult.COMPLETED)
        self.local.generate.assert_called_once()
        self.mac.generate.assert_not_called()

    def test_personal_stays_local(self):
        self.assertEqual(self.execute(personal=True), WorkerResult.COMPLETED)
        self.local.generate.assert_called_once()
        self.mac.generate.assert_not_called()

    def test_business_recall_before_mac(self):
        self.recall.return_value = ("reviewed record",)
        self.assertEqual(self.execute(business=True), WorkerResult.COMPLETED)
        self.recall.assert_called_once()
        self.mac.generate_with_memory.assert_called_once_with(
            "Use the Mac please", 90.0, ("reviewed record",))
        self.local.generate.assert_not_called()
        self.finish.assert_called_once()

    def test_empty_recall_still_private(self):
        self.assertEqual(self.execute(business=True), WorkerResult.COMPLETED)
        self.mac.generate.assert_called_once()
        self.local.generate.assert_not_called()

    def test_mac_failure_never_falls_back(self):
        self.mac.generate.side_effect = TimeoutError
        self.assertEqual(self.execute(business=True), WorkerResult.BLOCKED)
        self.mac.generate.assert_called_once()
        self.local.generate.assert_not_called()
        self.finish.assert_not_called()

    def test_conflicting_scopes_fail(self):
        self.assertEqual(self.execute(business=True, personal=True), WorkerResult.BLOCKED)
        self.mac.generate.assert_not_called()
        self.local.generate.assert_not_called()

    @patch("penny.brain.local.subprocess.run")
    def test_fixed_child(self, run):
        run.return_value.stdout = '"Penny here."'
        self.assertEqual(MacBrain().generate("hello", 90), "Penny here.")
        self.assertEqual(run.call_args.args[0][-1], "penny.brain.mac_transport")
        with self.assertRaises(PermissionError):
            MacBrain().generate_with_preferences("hello", 90, ())

    @patch("penny.brain.mac_route.http.client.HTTPConnection")
    def test_exact_model_pin(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"models":[
            {"name":MODEL,"digest":DIGEST}]}).encode()
        verify_model()
        connection.assert_called_once_with("127.0.0.1", 21434, timeout=5)
        connection.return_value.request.assert_called_once_with("GET", "/api/tags")
        response.read.return_value = json.dumps({"models":[
            {"name":MODEL,"digest":"wrong"}]}).encode()
        with self.assertRaises(ValueError):
            verify_model()

    @patch("penny.brain.transport.http.client.HTTPConnection")
    @patch("penny.brain.mac_route.verify_model")
    def test_mac_chat(self, verify, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"model":MODEL,"done":True,
            "done_reason":"stop","message":{"role":"assistant","content":"Penny here."}}).encode()
        self.assertEqual(exchange("hello", mac=True), "Penny here.")
        verify.assert_called_once()
        connection.assert_called_once_with("127.0.0.1",21434,timeout=80)
        method,path,body,_ = connection.return_value.request.call_args.args
        self.assertEqual((method,path),("POST","/api/chat"))
        self.assertEqual(json.loads(body)["model"],MODEL)
        self.assertNotIn("tools",json.loads(body))

    @patch("penny.brain.transport.http.client.HTTPConnection")
    @patch("penny.brain.mac_route.verify_model", side_effect=ValueError)
    def test_pin_failure_prevents_chat(self, verify, connection):
        with self.assertRaises(ValueError):
            exchange("hello", mac=True)
        connection.assert_not_called()

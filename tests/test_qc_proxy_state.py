"""Exercise real proxy state transitions with mocked local Ollama replies."""
import json
from threading import Event, Thread
from unittest.mock import patch
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.qc.proxy_state import ProxyBusy, ProxyState, ProxyUnavailable
from penny.qc.semantic_adapter import SemanticAdapter

REVIEW = "00000000-0000-4000-8000-000000000001"
DIGEST = "a" * 64


class ProxyStateTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        self.steady = 0
        self.calls = []
        self.resident = True
        self.research_resident = False
        self.entered = Event()
        self.release = Event()
        self.slow = False
        self.cfg = AdapterConfig("qwen3:14b", DIGEST, 8192, True, 4000, 2048, 65536, 30)
        self.state = ProxyState(SemanticAdapter(self.cfg, self.transport, exclusive_residency=True),
            max_idle_age=10, max_operation_age=30,
            clock=lambda: self.now, steady=lambda: self.steady)

    def transport(self, path, payload, **kwargs):
        self.calls.append(path)
        if path == "/api/ps":
            rows = [{"name": self.cfg.model, "digest": DIGEST,
                     "context_length": 8192}] if self.resident else []
            if self.research_resident:
                rows.append({"name": "research:1", "digest": "b" * 64,
                             "context_length": 8192})
            return {"models": rows}
        if self.slow:
            self.entered.set()
            if not self.release.wait(3):
                raise RuntimeError("Test gate timed out")
        return {"model": self.cfg.model, "done": True, "done_reason": "stop",
                "prompt_eval_count": 10, "eval_count": 5,
                "message": {"role": "assistant", "content": json.dumps({
                    "status": "satisfied", "line": 1, "quote": "return a + b",
                    "reason": "Adds the operands"})}}

    def inspect(self):
        return self.state.inspect(REVIEW, "Return the sum", b"return a + b")

    def test_unprobed_worker_cannot_inspect(self):
        self.assertEqual(self.state.heartbeat()["status"], "failed")
        with self.assertRaises(ProxyUnavailable):
            self.inspect()
        self.assertEqual(self.calls, [])

    def test_real_probe_then_inspection(self):
        self.assertTrue(self.state.probe())
        self.assertEqual(self.state.heartbeat()["status"], "ready")
        self.assertIsNone(self.state.heartbeat()["last_success_at"])
        self.assertEqual(self.inspect()["observation"]["status"], "satisfied")
        self.assertEqual(self.state.heartbeat()["last_success_at"], 1000)
        self.assertEqual(self.calls, ["/api/ps", "/api/ps", "/api/chat", "/api/ps"])

    def test_dependency_loss_and_recovery(self):
        self.resident = False
        self.assertFalse(self.state.probe())
        self.assertEqual(self.state.heartbeat()["last_error_code"], "dependency")
        self.resident = True
        self.assertTrue(self.state.probe())
        self.assertEqual(self.state.heartbeat()["status"], "ready")

    def test_competing_research_blocks_ready_and_recovers(self):
        self.research_resident = True
        self.assertFalse(self.state.probe())
        self.assertEqual(self.state.heartbeat()["status"], "failed")
        with self.assertRaises(ProxyUnavailable):
            self.inspect()
        self.assertNotIn("/api/chat", self.calls)
        self.research_resident = False
        self.assertTrue(self.state.probe())
        self.assertEqual(self.inspect()["observation"]["status"], "satisfied")

    def test_research_arrives_after_ready_no_inference(self):
        self.assertTrue(self.state.probe())
        self.research_resident = True
        with self.assertRaises(ProxyUnavailable):
            self.inspect()
        self.assertNotIn("/api/chat", self.calls)
        self.assertIsNone(self.state.heartbeat()["last_success_at"])

    def test_research_arrives_during_inspection_discards_result(self):
        self.assertTrue(self.state.probe())
        self.slow = True
        errors = []

        def work():
            try:
                self.inspect()
            except Exception as exc:
                errors.append(exc)

        thread = Thread(target=work)
        thread.start()
        try:
            self.assertTrue(self.entered.wait(2))
            self.research_resident = True
        finally:
            self.release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ProxyUnavailable)
        self.assertIsNone(self.state.heartbeat()["last_success_at"])

    def test_active_dependency_probe_cannot_advertise_ready(self):
        self.assertTrue(self.state.probe())
        entered, release = Event(), Event()
        results = []
        original = self.state.adapter._check_resident

        def held_probe():
            entered.set()
            if not release.wait(3):
                raise RuntimeError("Test gate timed out")
            return original()

        with patch.object(self.state.adapter, "_check_resident", side_effect=held_probe):
            thread = Thread(target=lambda: results.append(self.state.probe()))
            thread.start()
            try:
                self.assertTrue(entered.wait(2))
                row = self.state.heartbeat()
                self.assertEqual(row["status"], "failed")
                self.assertEqual(row["last_error_code"], "probe-in-progress")
                self.assertIsNone(row["current_review_id"])
                self.assertIsNone(row["model"])
                with self.assertRaises(ProxyBusy):
                    self.inspect()
                self.assertNotIn("/api/chat", self.calls)
            finally:
                release.set()
                thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, [True])
        self.assertEqual(self.state.heartbeat()["status"], "ready")
        self.assertEqual(self.inspect()["observation"]["status"], "satisfied")

    def test_stale_sample_blocks_inspection(self):
        self.state.probe()
        self.steady = 11
        self.assertEqual(self.state.heartbeat()["last_error_code"], "stale-probe")
        with self.assertRaises(ProxyUnavailable):
            self.inspect()

    def test_failed_inspection_requires_fresh_probe(self):
        self.state.probe()
        self.resident = False
        with self.assertRaises(ProxyUnavailable):
            self.inspect()
        self.assertEqual(self.state.heartbeat()["status"], "failed")
        self.assertIsNone(self.state.heartbeat()["last_success_at"])

    def test_running_heartbeat_and_busy_rejection(self):
        self.state.probe()
        self.slow = True
        results = []
        def work():
            try:
                results.append(self.inspect())
            except Exception as exc:
                results.append(exc)
        thread = Thread(target=work)
        thread.start()
        try:
            self.assertTrue(self.entered.wait(2))
            self.assertEqual(self.state.heartbeat()["status"], "running")
            self.assertEqual(self.state.heartbeat()["current_review_id"], REVIEW)
            with self.assertRaises(ProxyBusy):
                self.inspect()
            self.assertFalse(self.state.probe())
        finally:
            self.release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]["observation"]["status"], "satisfied")
        self.assertEqual(self.state.heartbeat()["status"], "ready")

    def test_expired_operation_cannot_return_success(self):
        self.state.probe()
        self.slow = True
        errors = []
        def work():
            try:
                self.inspect()
            except Exception as exc:
                errors.append(exc)
        thread = Thread(target=work)
        thread.start()
        try:
            self.assertTrue(self.entered.wait(2))
            self.steady = 31
            self.now = 1031
            self.assertTrue(self.state.deadline_exceeded())
            self.assertEqual(self.state.heartbeat()["status"], "failed")
        finally:
            self.release.set()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertIsInstance(errors[0], ProxyUnavailable)
        self.assertIsNone(self.state.heartbeat()["last_success_at"])


if __name__ == "__main__":
    unittest.main()

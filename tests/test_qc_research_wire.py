"""No network connections or production credentials in these regressions."""
from copy import deepcopy
import unittest

from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_bytes
from penny.runtime.research_exchange import make_request
from penny.runtime.research_inference import ResearchInference
from penny.runtime.research_wire import decode_frame, exchange, handle_frame, wire_limit


class ResearchWireTests(unittest.TestCase):
    def setUp(self):
        self.cfg = AdapterConfig("fixture", "a"*64, 65536, None,
                                 20000, 4096, 2097152, 300)
        self.chats = 0
        self.sends = 0
        self.executor = ResearchInference(self.cfg, transport=self.transport)

    def transport(self, path, payload, **kwargs):
        if path == "/api/ps":
            return {"models": [{"name": self.cfg.model, "digest": self.cfg.model_digest,
                                "context_length": self.cfg.context}]}
        self.assertEqual(path, "/api/chat")
        self.chats += 1
        return {"model": self.cfg.model, "done": True, "done_reason": "stop",
                "prompt_eval_count": 100, "eval_count": 50,
                "message": {"role": "assistant", "content": "Synthetic result"}}

    def send(self, raw, *, max_response_bytes, timeout):
        self.sends += 1
        self.assertEqual(timeout, 315)
        self.assertEqual(max_response_bytes, wire_limit(1000))
        return handle_frame(self.executor, raw)

    def test_round_trip(self):
        result = exchange(self.cfg, "Test prompt", max_result_bytes=1000, send=self.send)
        self.assertEqual(result.content, "Synthetic result")
        self.assertEqual((self.sends, self.chats), (1, 1))

    def test_invalid_request_never_reaches_target(self):
        with self.assertRaises(ValueError):
            exchange(self.cfg, "x"*20001, max_result_bytes=1000, send=self.send)
        self.assertEqual((self.sends, self.chats), (0, 0))

    def test_malformed_or_oversized_request_rejected(self):
        raw = canonical_bytes(make_request(self.cfg, "Test prompt", max_result_bytes=1000))
        for value in (raw+b" ", b'{"schema":1,"schema":2}', b"x"*(wire_limit(20000)+1)):
            with self.subTest(size=len(value)), self.assertRaises(ValueError):
                handle_frame(self.executor, value)
        self.assertEqual(self.chats, 0)

    def test_timeout_not_retried(self):
        def timeout(*args, **kwargs):
            self.sends += 1
            raise TimeoutError("fixture")
        with self.assertRaises(TimeoutError):
            exchange(self.cfg, "Test prompt", max_result_bytes=1000, send=timeout)
        self.assertEqual(self.sends, 1)

    def test_foreign_response_refused(self):
        def wrong(raw, **kwargs):
            response = decode_frame(self.send(raw, **kwargs), wire_limit(1000))
            response["request_id"] = "b"*64
            return canonical_bytes(response)
        with self.assertRaises(ValueError):
            exchange(self.cfg, "Test prompt", max_result_bytes=1000, send=wrong)
        self.assertEqual((self.sends, self.chats), (1, 1))

    def test_large_response_refused(self):
        with self.assertRaises(ValueError):
            exchange(self.cfg, "Test prompt", max_result_bytes=1000,
                     send=lambda *a, **k: b"x"*(wire_limit(1000)+1))

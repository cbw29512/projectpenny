"""Offline tests for bounded semantic observation, using a fake Ollama API."""
import json
import unittest
from unittest.mock import patch
from penny.qc.adapter_config import AdapterConfig
from penny.qc.ollama_transport import local_request, strict_json, NoRedirect
from penny.qc.semantic_adapter import SemanticAdapter

DIGEST = "a" * 64


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.config = AdapterConfig("qwen3:14b", DIGEST, 8192, True, 4000, 2048, 65536, 30)
        self.resident = {"name": "qwen3:14b", "digest": DIGEST, "context_length": 8192}
        self.row = {"status": "satisfied", "line": 2, "quote": "    return a + b",
                    "reason": "Adds the two operands"}
        self.raw = {"model": "qwen3:14b", "done": True, "done_reason": "stop",
                    "prompt_eval_count": 32, "eval_count": 12}
        self.calls = []
        self.adapter = SemanticAdapter(self.config, self.transport)

    def transport(self, path, payload, **limits):
        self.calls.append((path, payload))
        if path == "/api/ps":
            return {"models": [self.resident]}
        return {**self.raw, "message": {"role": "assistant",
                                        "content": json.dumps(self.row)}}

    def inspect(self):
        return self.adapter.inspect("Return the sum.", b"def add(a, b):\n    return a + b")

    def test_valid_observation_and_fixed_settings(self):
        result = self.inspect()
        self.assertEqual(result["observation"], self.row)
        self.assertEqual([p for p, _ in self.calls], ["/api/ps", "/api/chat", "/api/ps"])
        payload = self.calls[1][1]
        self.assertEqual(payload["options"]["num_ctx"], 8192)
        self.assertTrue(payload["think"])
        self.assertNotIn("tools", payload)
        self.assertEqual(result["prompt_eval_count"], 32)
        self.assertEqual(result["eval_count"], 12)

    def test_nonresident_model_rejected_before_chat(self):
        self.resident["name"] = "different"
        with self.assertRaisesRegex(ValueError, "not uniquely resident"):
            self.inspect()
        self.assertEqual(len(self.calls), 1)

    def test_digest_mismatch(self):
        self.resident["digest"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.inspect()

    def test_context_mismatch(self):
        self.resident["context_length"] = 16384
        with self.assertRaisesRegex(ValueError, "context mismatch"):
            self.inspect()

    def test_invented_evidence(self):
        self.row["quote"] = "    return a + b / 1"
        with self.assertRaisesRegex(ValueError, "nonexistent evidence"):
            self.inspect()

    def test_wrong_line(self):
        self.row["line"] = 1
        with self.assertRaisesRegex(ValueError, "nonexistent evidence"):
            self.inspect()

    def test_boolean_line_rejected(self):
        self.row["line"] = True
        with self.assertRaises(ValueError):
            self.inspect()

    def test_blocked_observation(self):
        self.row.update(status="blocked", line=None, quote="", reason="Insufficient evidence")
        self.assertEqual(self.inspect()["observation"]["status"], "blocked")

    def test_truncation_rejected_and_lock_released(self):
        self.raw["done_reason"] = "length"
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.inspect()
        self.raw["done_reason"] = "stop"
        self.assertEqual(self.inspect()["observation"]["status"], "satisfied")

    def test_oversized_artifact_no_network(self):
        with self.assertRaisesRegex(ValueError, "budget"):
            self.adapter.inspect("Check", b"a" * 4001)
        self.assertFalse(self.calls)

    def test_concurrent_call_refused(self):
        with self.adapter._lock:
            with self.assertRaisesRegex(RuntimeError, "busy"):
                self.inspect()

    def test_duplicate_json_keys(self):
        with self.assertRaises(ValueError):
            strict_json('{"status":"blocked","status":"satisfied"}')

    def test_no_arbitrary_route(self):
        with patch("urllib.request.build_opener") as opener:
            with self.assertRaisesRegex(ValueError, "Disallowed"):
                local_request("/api/pull", {}, timeout=1, max_response_bytes=100)
            opener.assert_not_called()

    def test_redirect_rejected(self):
        with self.assertRaisesRegex(ValueError, "redirects"):
            NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.org")

    def test_prompt_byte_limit_is_not_context_token_limit(self):
        cfg = AdapterConfig("qwen3:14b", DIGEST, 8192, True, 16384, 2048, 65536, 30)
        self.assertEqual(cfg.max_prompt_bytes, 16384)

    def test_output_budget_must_fit_context(self):
        with self.assertRaisesRegex(ValueError, "smaller than context"):
            AdapterConfig("qwen3:14b", DIGEST, 1024, True, 4000, 1024, 65536, 30)

    def test_prompt_budget_has_independent_safety_cap(self):
        with self.assertRaisesRegex(ValueError, "byte budget"):
            AdapterConfig("qwen3:14b", DIGEST, 8192, True, 1048577, 2048, 65536, 30)

    def test_non_assistant_message_rejected(self):
        original = self.transport
        def wrong_role(path, payload, **limits):
            row = original(path, payload, **limits)
            if path == "/api/chat":
                row["message"]["role"] = "tool"
            return row
        self.adapter = SemanticAdapter(self.config, wrong_role)
        with self.assertRaisesRegex(ValueError, "message role"):
            self.inspect()

    def test_missing_token_usage_rejected(self):
        self.raw.pop("eval_count")
        with self.assertRaisesRegex(ValueError, "token usage"):
            self.inspect()

    def test_output_token_overrun_rejected(self):
        self.raw["eval_count"] = 2049
        with self.assertRaisesRegex(ValueError, "token usage"):
            self.inspect()

    def test_total_context_overrun_rejected(self):
        self.raw.update(prompt_eval_count=8190, eval_count=12)
        with self.assertRaisesRegex(ValueError, "token usage"):
            self.inspect()


if __name__ == "__main__":
    unittest.main()

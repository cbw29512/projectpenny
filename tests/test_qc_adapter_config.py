"""Configuration budget tests: bytes and model tokens are separate units."""
import unittest
from penny.qc.adapter_config import AdapterConfig

DIGEST = "a" * 64


class AdapterConfigTests(unittest.TestCase):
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

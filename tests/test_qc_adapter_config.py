"""Configuration budget tests: bytes and model tokens are separate units."""
import unittest
from penny.qc.adapter_config import AdapterConfig

DIGEST = "a" * 64


class AdapterConfigTests(unittest.TestCase):
    def test_prompt_byte_limit_is_not_context_token_limit(self):
        cfg = AdapterConfig("qwen3:14b", DIGEST, 8192, True, 16384, 2048, 65536, 30)
        self.assertEqual(cfg.max_prompt_bytes, 16384)

    def test_named_reasoning_levels_preserved(self):
        for level in ("low", "medium", "high"):
            cfg = AdapterConfig("gpt-oss:20b", DIGEST, 8192, level, 16384, 4096, 65536, 30)
            self.assertEqual(cfg.think, level)

    def test_reject_invalid_reasoning_controls(self):
        for value in ("Medium", "true", "auto", 1, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "thinking"):
                AdapterConfig("gpt-oss:20b", DIGEST, 8192, value, 16384, 4096, 65536, 30)

    def test_explicit_temperature_and_legacy_default(self):
        args = ("gpt-oss:20b", DIGEST, 8192, "high", 16384, 4096, 65536, 30)
        self.assertEqual(AdapterConfig(*args).temperature, 0.0)
        self.assertEqual(AdapterConfig(*args, temperature=0.2).temperature, 0.2)
        for value in (True, "0.2", -0.1, 1.1, float("nan"), float("inf"), None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "temperature"):
                AdapterConfig(*args, temperature=value)

    def test_output_budget_must_fit_context(self):
        with self.assertRaisesRegex(ValueError, "smaller than context"):
            AdapterConfig("qwen3:14b", DIGEST, 1024, True, 4000, 1024, 65536, 30)

    def test_prompt_budget_has_independent_safety_cap(self):
        with self.assertRaisesRegex(ValueError, "byte budget"):
            AdapterConfig("qwen3:14b", DIGEST, 8192, True, 1048577, 2048, 65536, 30)


if __name__ == "__main__":
    unittest.main()

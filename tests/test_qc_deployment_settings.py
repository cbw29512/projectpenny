"""Offline checks of the exact deployment parser, without network or inference."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from penny.qc.proxy_main import load_settings

class DeploymentSettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.config = root / "config.json"
        self.token = root / "token"
        self.token.write_text("a" * 64)
        self.row = {
            "adapter": {"model": "synthetic:1", "model_digest": "a" * 64,
                        "context": 8192, "think": False, "max_prompt_bytes": 4096,
                        "max_output_tokens": 128, "max_response_bytes": 65536,
                        "timeout_seconds": 20},
            "port": 18883, "max_body_bytes": 65536, "max_idle_age": 90,
            "probe_interval": 30, "max_operation_age": 60,
        }

    def settings(self):
        self.config.write_text(json.dumps(self.row))
        with patch("penny.qc.proxy_main.ProxyServer", side_effect=AssertionError("listener")), \
             patch("penny.qc.semantic_adapter.SemanticAdapter._check_resident", side_effect=AssertionError("inference")):
            return load_settings(self.config, self.token)

    def test_valid_configuration_without_listener(self):
        port, protocol, interval = self.settings()
        self.assertEqual((port, interval), (18883, 30))
        self.assertTrue(protocol.state.adapter.exclusive_residency)
        self.assertTrue(protocol.authenticated("Bearer " + "a" * 64))
        self.assertFalse(protocol.authenticated("Bearer " + "b" * 64))

    def test_no_implicit_model(self):
        del self.row["adapter"]["model"]
        with self.assertRaises(TypeError):
            self.settings()

    def test_no_stale_probe_schedule(self):
        self.row["probe_interval"] = 90
        with self.assertRaises(ValueError):
            self.settings()

    def test_bad_credential(self):
        self.token.write_text("short")
        with self.assertRaises(ValueError):
            self.settings()

    def test_unexpected_config_key(self):
        self.row["token"] = "not permitted in config"
        with self.assertRaises(ValueError):
            self.settings()

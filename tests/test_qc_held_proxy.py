"""Exercise the real held-state boundary with a synthetic resident model."""
from hashlib import sha256
import json
import unittest
from unittest.mock import Mock

from penny.qc.adapter_config import AdapterConfig
from penny.qc.proxy_protocol import ProxyProtocol
from penny.qc.proxy_state import ProxyState, ProxyUnavailable
from penny.qc.semantic_adapter import SemanticAdapter

class HeldProxyTests(unittest.TestCase):
    def test_successful_probe_never_enables_inspection(self):
        cfg = AdapterConfig("synthetic:1", "a" * 64, 8192, False,
                            4096, 128, 65536, 20)
        adapter = SemanticAdapter(cfg)
        adapter._check_resident = Mock()
        adapter.inspect = Mock(side_effect=AssertionError("inference forbidden"))
        state = ProxyState(adapter, max_idle_age=90, max_operation_age=60,
                           inspection_enabled=False)
        protocol = ProxyProtocol(state, token="a" * 64, max_body_bytes=65536)
        self.assertTrue(state.probe())
        row = state.heartbeat()
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["last_error_code"], "qualification-only")
        self.assertIsNone(row["model"])
        body = json.dumps({
            "schema": "penny-qc-inspect/v1",
            "review_id": "00000000-0000-4000-8000-000000000001",
            "criterion": "Check text", "artifact": "test",
            "artifact_sha256": sha256(b"test").hexdigest(),
        }).encode()
        with self.assertRaises(ProxyUnavailable):
            protocol.inspect(body)
        with self.assertRaises(ValueError):
            protocol.inspect(b"{}")
        adapter.inspect.assert_not_called()
        self.assertIsNone(state.heartbeat()["last_success_at"])

    def test_failed_dependency_is_not_disguised_as_hold(self):
        cfg = AdapterConfig("synthetic:1", "a" * 64, 8192, False,
                            4096, 128, 65536, 20)
        adapter = SemanticAdapter(cfg)
        adapter._check_resident = Mock(side_effect=ValueError("absent"))
        state = ProxyState(adapter, max_idle_age=90, max_operation_age=60,
                           inspection_enabled=False)
        self.assertFalse(state.probe())
        self.assertEqual(state.heartbeat()["last_error_code"], "dependency")

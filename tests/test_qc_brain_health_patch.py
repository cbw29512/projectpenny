"""Offline coverage for the staged dynamic dashboard health patch."""
import http.client
import json
import logging
import time
import unittest
from unittest.mock import Mock, patch

from scripts.brain_health_patch import PROBE, patch as stage_patch


class BrainHealthPatchTests(unittest.TestCase):
    def setUp(self):
        self.namespace = {"http": __import__("http"), "json": json,
                          "time": time, "logger": logging.getLogger(__name__),
                          "LIMIT": 262144}
        exec(PROBE, self.namespace)
        self.probe = self.namespace["probe"]

    def probe_rows(self, rows):
        conn = Mock()
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"models": rows}).encode()
        with patch("http.client.HTTPConnection", return_value=conn) as factory:
            result = self.probe(("mac", 21434))
        factory.assert_called_once_with("127.0.0.1", 21434, timeout=2)
        conn.request.assert_called_once_with("GET", "/api/ps")
        conn.close.assert_called_once()
        return result

    def test_actual_resident_name_and_metadata(self):
        result = self.probe_rows([{"name": "penny:latest", "digest": "a" * 64,
                                   "details": {"quantization_level": "Q8_0"},
                                   "context_length": 131072, "size_vram": 37030870383}])
        self.assertEqual(result["model"], "penny:latest")
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["context_length"], 131072)
        self.assertEqual(result["quantization_level"], "Q8_0")
        self.assertNotIn("qc_worker", result)

    def test_empty_and_multiple_models_not_ready(self):
        self.assertEqual(self.probe_rows([])["status"], "standby")
        self.assertEqual(self.probe_rows([{"name": "a"}, {"name": "b"}])["status"], "multiple")

    def test_duplicate_and_invalid_models_fail_closed(self):
        for rows in ([{"name": "a"}, {"name": "a"}], [{"name": "\\n"}], [None]):
            # Explicit control-character input, not a two-character backslash string.
            if rows == [{"name": "\\n"}]:
                rows = [{"name": chr(10)}]
            self.assertEqual(self.probe_rows(rows)["status"], "unknown")

    def test_unreachable_endpoint(self):
        with patch("http.client.HTTPConnection", side_effect=OSError):
            result = self.probe(("mac", 21434))
        self.assertEqual(result["status"], "unreachable")

    def test_unknown_deployed_source_rejected(self):
        with self.assertRaises(ValueError):
            stage_patch("def probe(spec): pass")

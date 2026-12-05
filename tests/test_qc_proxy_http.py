"""Exercise actual loopback HTTP framing and authentication without Ollama."""
from hashlib import sha256
import http.client
import json
from threading import Thread
import unittest
from unittest.mock import Mock

from penny.qc.adapter_config import AdapterConfig
from penny.qc.proxy_http import ProxyServer
from penny.qc.proxy_protocol import ProxyProtocol
from penny.qc.proxy_state import ProxyBusy, ProxyUnavailable

TOKEN = "test-only-" + "x" * 32
REVIEW = "00000000-0000-4000-8000-000000000001"


class ProxyHttpTests(unittest.TestCase):
    def setUp(self):
        self.state = Mock()
        self.state.adapter.config = AdapterConfig(
            "qwen3:14b", "a" * 64, 8192, True, 4000, 2048, 65536, 30)
        self.state.heartbeat.return_value = {"status": "ready"}
        self.state.inspect.return_value = {"observation": {"status": "satisfied"}}
        self.protocol = ProxyProtocol(self.state, token=TOKEN, max_body_bytes=2048)
        self.server = ProxyServer(0, self.protocol)
        self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05})
        self.thread.start()
        self.addCleanup(self.close_server)
        self.port = self.server.server_address[1]
        self.payload = {"schema": "penny-qc-inspect/v1", "review_id": REVIEW,
            "criterion": "Return the sum", "artifact": "return a + b",
            "artifact_sha256": sha256(b"return a + b").hexdigest()}

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)

    def request(self, method="POST", path="/v1/inspect", body=None, token=TOKEN,
                headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            hdr = {"Authorization": "Bearer " + token}
            if method == "POST":
                hdr["Content-Type"] = "application/json"
                if body is None:
                    body = json.dumps(self.payload).encode()
            hdr.update(headers or {})
            connection.request(method, path, body=body, headers=hdr)
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_valid_inspection_binds_review_and_artifact(self):
        status, row = self.request()
        self.assertEqual(status, 200)
        self.assertEqual(row["review_id"], REVIEW)
        self.assertEqual(row["artifact_sha256"], self.payload["artifact_sha256"])
        self.assertEqual(row["criterion_sha256"], sha256(b"Return the sum").hexdigest())
        self.state.inspect.assert_called_once_with(REVIEW, "Return the sum", b"return a + b")
        self.assertNotIn("verdict", row)

    def test_health_is_authenticated(self):
        self.assertEqual(self.request("GET", "/v1/health", token="wrong")[0], 401)
        self.state.heartbeat.assert_not_called()
        self.assertEqual(self.request("GET", "/v1/health"), (200, {"status": "ready"}))

    def test_unauthorized_inspection_does_not_run(self):
        self.assertEqual(self.request(token="wrong")[0], 401)
        self.state.inspect.assert_not_called()

    def test_arbitrary_routes_rejected(self):
        self.assertEqual(self.request(path="/api/pull")[0], 404)
        self.state.inspect.assert_not_called()

    def test_tampered_artifact_rejected(self):
        self.payload["artifact"] = "return a - b"
        self.assertEqual(self.request()[0], 400)
        self.state.inspect.assert_not_called()

    def test_model_override_rejected(self):
        self.payload["model"] = "different-model"
        self.assertEqual(self.request()[0], 400)
        self.state.inspect.assert_not_called()

    def test_duplicate_json_key_rejected(self):
        body = json.dumps(self.payload)[:-1] + ', "criterion":"weakened"}'
        self.assertEqual(self.request(body=body.encode())[0], 400)
        self.state.inspect.assert_not_called()

    def test_oversized_body_rejected(self):
        self.assertEqual(self.request(body=b"x" * 2049)[0], 413)
        self.state.inspect.assert_not_called()

    def test_transfer_encoding_rejected(self):
        self.assertEqual(self.request(headers={"Transfer-Encoding": "chunked"})[0], 400)
        self.state.inspect.assert_not_called()

    def test_wrong_content_type_rejected(self):
        self.assertEqual(self.request(headers={"Content-Type": "text/plain"})[0], 400)
        self.state.inspect.assert_not_called()

    def test_busy_not_queued(self):
        self.state.inspect.side_effect = ProxyBusy()
        self.assertEqual(self.request()[0], 409)

    def test_unavailable_fails_closed(self):
        self.state.inspect.side_effect = ProxyUnavailable()
        status, row = self.request()
        self.assertEqual(status, 503)
        self.assertNotIn("observation", row)

    def test_loopback_binding(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()

"""Regression tests for a review service started before the first render."""
import base64
import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from penny_originals.review_server import make_handler


class EmptyReviewQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.token = "t" * 48
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(self.root, self.token))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path):
        auth = base64.b64encode(("owner:" + self.token).encode()).decode()
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("GET", path, headers={
                "Authorization": "Basic " + auth})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_empty_queue_is_healthy_and_renders_empty_state(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"No videos waiting for review", body)

    def test_health_endpoint_works_without_review_packages(self):
        status, body = self.get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, b'{"status":"ok"}')


if __name__ == "__main__":
    unittest.main()

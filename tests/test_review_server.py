"""HTTP regression tests for the Penny review prototype."""
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from penny_originals.owner_review import create_package
from penny_originals.review_server import make_handler, safe_asset


class ReviewServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        record = create_package(
            "test-01", "Review candidate", "preview.mp4",
            "sheet.jpg", "captions.srt", "report.json",
        )
        (self.root / "review.json").write_text(json.dumps(record), encoding="utf-8")
        (self.root / "preview.mp4").write_bytes(b"0123456789")
        self.token = "x" * 40
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root, self.token))
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path, token=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            h = dict(headers or {})
            if token:
                h["Authorization"] = "Bearer " + token
            connection.request("GET", path, headers=h)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_unauthenticated_request_is_rejected(self):
        status, _, _ = self.request("/")
        self.assertEqual(status, 401)

    def test_authenticated_index(self):
        status, _, body = self.request("/", self.token)
        self.assertEqual(status, 200)
        self.assertIn(b"Review candidate", body)

    def test_range_video_stream(self):
        status, headers, body = self.request(
            "/asset/preview.mp4", self.token, {"Range": "bytes=2-5"},
        )
        self.assertEqual(status, 206)
        self.assertEqual(headers["Content-Range"], "bytes 2-5/10")
        self.assertEqual(body, b"2345")

    def test_unlisted_asset_rejected(self):
        (self.root / "secret.txt").write_text("secret", encoding="utf-8")
        status, _, _ = self.request("/asset/secret.txt", self.token)
        self.assertEqual(status, 404)

    def test_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / "secret.txt"
            target.write_text("secret", encoding="utf-8")
            (self.root / "link.txt").symlink_to(target)
            with self.assertRaises(ValueError):
                safe_asset(self.root, "link.txt")


if __name__ == "__main__":
    unittest.main()

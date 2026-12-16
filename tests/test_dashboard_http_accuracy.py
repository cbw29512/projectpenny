"""Test that the page and actual decision endpoint both reject incomplete reviews."""
import base64
import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from penny_originals.owner_review import create_package
from penny_originals.review_server import make_handler


class DashboardHTTPAccuracyTests(unittest.TestCase):
    def test_incomplete_assets_disable_decisions_even_on_direct_post(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            package = root / "garden-r1"
            package.mkdir()
            record = create_package("garden-r1", "Garden", "video.mp4", "sheet.jpg",
                                    "caption.srt", "report.json")
            (package / "review.json").write_text(json.dumps(record))
            for name in ("video.mp4", "caption.srt", "report.json"):
                (package / name).write_bytes(b"test")
            token = "x" * 40
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(root, token))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                headers = {"Authorization": "Basic " +
                           base64.b64encode(("owner:" + token).encode()).decode()}
                client.request("GET", "/", headers=headers)
                response = client.getresponse()
                self.assertEqual(response.status, 200)
                self.assertIn(b"review assets missing or inaccessible", response.read())
                client.request("GET", "/review/garden-r1", headers=headers)
                response = client.getresponse()
                page = response.read()
                self.assertEqual(response.status, 200)
                self.assertIn(b"Review assets are missing", page)
                self.assertNotIn(b"Regenerate with reason", page)
                headers.update({"Origin": "http://127.0.0.1:%d" % server.server_port,
                                "Content-Type": "application/x-www-form-urlencoded"})
                client.request("POST", "/decision", "job_id=garden-r1&action=approve", headers)
                response = client.getresponse()
                response.read()
                self.assertEqual(response.status, 409)
                self.assertEqual(json.loads((package / "review.json").read_text())["state"],
                                 "AWAITING_OWNER")
            finally:
                client.close()
                server.shutdown()
                server.server_close()

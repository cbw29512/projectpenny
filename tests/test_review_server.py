"""HTTP regression tests for the Penny review prototype."""
import http.client
import base64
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
        for name in ("sheet.jpg", "captions.srt", "report.json"):
            (self.root / name).write_bytes(b"fixture")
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

    def basic_auth(self):
        value = base64.b64encode(("owner:" + self.token).encode("utf-8")).decode("ascii")
        return {"Authorization": "Basic " + value}

    def test_unauthenticated_request_offers_browser_login(self):
        status, headers, _ = self.request("/")
        self.assertEqual(status, 401)
        self.assertIn('Basic realm="Penny Review"', headers.get("WWW-Authenticate", ""))

    def test_browser_basic_auth_shows_video_player_and_controls(self):
        status, _, body = self.request("/", headers=self.basic_auth())
        self.assertEqual(status, 200)
        self.assertIn(b"<video controls", body)
        self.assertIn(b"Approve", body)
        self.assertIn(b"Regenerate with reason", body)
        self.assertIn(b"Disapprove and delete outputs", body)

    def test_browser_basic_auth_can_stream_video(self):
        status, _, body = self.request("/asset/preview.mp4", headers=self.basic_auth())
        self.assertEqual(status, 200)
        self.assertEqual(body, b"0123456789")

    def test_browser_regenerate_posts_reason(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            body = "action=regenerate&reason=Improve+the+story+ending"
            headers = self.basic_auth()
            headers.update({
                "Origin": "http://127.0.0.1:%d" % self.server.server_port,
                "Content-Type": "application/x-www-form-urlencoded",
                "Content-Length": str(len(body)),
            })
            connection.request("POST", "/decision", body=body, headers=headers)
            response = connection.getresponse()
            response.read()
            self.assertEqual(response.status, 303)
            saved = json.loads((self.root / "review.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["state"], "CHANGES_REQUESTED")
            self.assertEqual(saved["owner_reason"], "Improve the story ending")
            status, _, page = self.request("/", self.token)
            self.assertEqual(status, 200)
            self.assertNotIn(b"Approve", page)
            self.assertNotIn(b"Regenerate with reason", page)
        finally:
            connection.close()

    def test_browser_decision_rejects_cross_origin(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            body = "action=approve"
            headers = self.basic_auth()
            headers.update({
                "Origin": "http://attacker.invalid",
                "Content-Type": "application/x-www-form-urlencoded",
                "Content-Length": str(len(body)),
            })
            connection.request("POST", "/decision", body=body, headers=headers)
            response = connection.getresponse()
            response.read()
            self.assertEqual(response.status, 403)
        finally:
            connection.close()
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

    def test_queue_lists_reviews_and_renders_selected_video(self):
        queue_root = self.root / "queue"
        package = queue_root / "job_queue_02"
        package.mkdir(parents=True)
        record = create_package("job_queue_02", "Second Candidate", "preview.mp4",
                                "sheet.jpg", "captions.srt", "report.json")
        (package / "review.json").write_text(json.dumps(record), encoding="utf-8")
        (package / "preview.mp4").write_bytes(b"queue-video")
        (package / "sheet.jpg").write_bytes(b"sheet")
        (package / "captions.srt").write_text("", encoding="utf-8")
        (package / "report.json").write_text("{}", encoding="utf-8")
        queue_server = ThreadingHTTPServer(
            ("127.0.0.1", 0), make_handler(queue_root, self.token))
        thread = threading.Thread(target=queue_server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(queue_server.server_close)
        self.addCleanup(queue_server.shutdown)
        def get(path):
            connection = http.client.HTTPConnection(
                "127.0.0.1", queue_server.server_port, timeout=5)
            try:
                connection.request("GET", path, headers=self.basic_auth())
                response = connection.getresponse()
                return response.status, response.read()
            finally:
                connection.close()
        status, body = get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"Second Candidate", body)
        self.assertIn(b"/review/job_queue_02", body)
        status, body = get("/review/job_queue_02")
        self.assertEqual(status, 200)
        self.assertIn(b"/asset/job_queue_02/preview.mp4", body)
        status, body = get("/asset/job_queue_02/preview.mp4")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"queue-video")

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

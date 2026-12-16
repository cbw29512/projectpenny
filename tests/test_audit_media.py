"""HTTP range/auth regressions and immutable-copy verification."""
import http.client
import json
import subprocess
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from penny_originals.owner_review import create_package
from penny_originals.owner_decisions import decide
from penny_originals.prepare_review import prepare
from penny_originals.render_validation import ValidatedRender
from penny_originals.review_media import byte_range
from penny_originals.review_server import make_handler
from penny_originals.state_io import file_digest


class MediaAuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.record = create_package("robot", "Robot", "video.mp4", "sheet.jpg", "caption.srt", "report.json")
        (self.root / "review.json").write_text(json.dumps(self.record))
        for key in ("video", "contact_sheet", "captions", "technical_report"):
            (self.root / self.record[key]).write_bytes(b"0123456789")

    def server(self):
        token = "x" * 48
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root, token))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        self.addCleanup(connection.close)
        return connection, {"Authorization": "Bearer " + token}

    def test_http_head_suffix_and_unsatisfiable_range(self):
        conn, auth = self.server()
        conn.request("HEAD", "/asset/video.mp4", headers=auth)
        response = conn.getresponse()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Length"), "10")
        self.assertEqual(response.read(), b"")
        conn.request("GET", "/asset/video.mp4", headers={**auth, "Range": "bytes=-4"})
        response = conn.getresponse()
        self.assertEqual(response.status, 206)
        self.assertEqual(response.read(), b"6789")
        conn.request("GET", "/asset/video.mp4", headers={**auth, "Range": "bytes=22-"})
        response = conn.getresponse()
        self.assertEqual(response.status, 416)
        self.assertEqual(response.getheader("Content-Range"), "bytes */10")
        response.read()

    def test_invalid_non_ascii_auth_fails_closed(self):
        conn, _ = self.server()
        conn.request("GET", "/", headers={"Authorization": "Bearer \xe9"})
        response = conn.getresponse()
        self.assertEqual(response.status, 401)
        response.read()

    def test_disapproved_asset_is_blocked_even_after_cleanup_failure(self):
        unlink = Path.unlink
        def deny_video(path, *args, **kwargs):
            if path == self.root / "video.mp4":
                raise PermissionError("simulated")
            return unlink(path, *args, **kwargs)
        with patch.object(Path, "unlink", deny_video):
            decide(self.root, "disapprove")
        self.assertTrue((self.root / "video.mp4").exists())
        conn, auth = self.server()
        conn.request("GET", "/asset/video.mp4", headers=auth)
        response = conn.getresponse()
        self.assertEqual(response.status, 404)
        response.read()

    def test_verified_render_copy_not_rehashed_at_source_and_changes_refused(self):
        video = self.root / "video.mp4"
        captions = self.root / "caption.srt"
        verified = ValidatedRender(video, captions, file_digest(video), file_digest(captions))

        def fake_run(command, **kwargs):
            if command[0] == "ffmpeg":
                Path(command[-1]).write_bytes(b"sheet")
                return subprocess.CompletedProcess(command, 0, "", "")
            return subprocess.CompletedProcess(command, 0, '{"format":{"duration":"3"},"streams":[{"codec_type":"video"}]}', "")

        with patch("penny_originals.prepare_review.subprocess.run", side_effect=fake_run):
            with patch("penny_originals.prepare_review.sha256", wraps=file_digest) as digest:
                result = prepare(video, captions, self.root / "queue", "job1", "Robot", "ffmpeg", "ffprobe",
                                 verified=verified)
                self.assertEqual(digest.call_count, 2)
                self.assertTrue(all(result in call.args[0].parents for call in digest.call_args_list))
            video.write_bytes(b"changed after verification")
            with self.assertRaisesRegex(ValueError, "does not match submitted render"):
                prepare(video, captions, self.root / "queue", "job2", "Robot", "ffmpeg", "ffprobe",
                        verified=verified)
        self.assertFalse((self.root / "queue/job2").exists())

    def test_byte_range_rejects_zero_suffix_and_multiple_ranges(self):
        for header in ("bytes=-0", "bytes=0-1,4-5", "bytes=9-8"):
            with self.assertRaises(ValueError):
                byte_range(header, 10)

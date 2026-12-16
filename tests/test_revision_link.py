"""Require a real replacement receipt, not just a completed worker status."""
import json
import http.client
import threading
from http.server import ThreadingHTTPServer
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from penny_originals.dashboard_state import load_dashboard
from penny_originals.dashboard_view import render_dashboard
from penny_originals.owner_decisions import decide
from penny_originals.owner_review import create_package
from penny_originals.prepare_review import prepare
from penny_originals.revision_link import make_revision
from penny_originals.review_server import make_handler


class RevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.queue = self.root / "queue"
        self.parent = self.queue / "robot-r1"
        self.parent.mkdir(parents=True)
        record = create_package("robot-r1", "Robot", "candidate.mp4", "sheet.jpg",
                                "captions.srt", "report.json")
        (self.parent / "review.json").write_text(json.dumps(record))
        for key in ("video", "captions", "contact_sheet", "technical_report"):
            (self.parent / record[key]).write_bytes(b"old " + key.encode())
        decide(self.parent, "regenerate", "Improve robot design")
        request_file = self.parent / "regeneration-request.json"
        request = json.loads(request_file.read_text())
        request.update(status="DISPATCHED", task_id="t_robot")
        request_file.write_text(json.dumps(request))
        self.video = self.root / "new.mp4"
        self.video.write_bytes(b"new video")
        self.captions = self.root / "new.srt"
        self.captions.write_text("new captions")

    def link(self):
        return make_revision(self.queue, "robot-r1", "robot-r2", "t_robot",
                             self.video, self.captions)

    def prepare_child(self, link):
        def fake_run(command, **kwargs):
            if command[0] == "ffmpeg":
                Path(command[-1]).write_bytes(b"contact sheet")
                return subprocess.CompletedProcess(command, 0, "", "")
            data = {"format": {"duration": "12"}, "streams": [{
                "codec_type": "video", "width": 1080, "height": 1920}]}
            return subprocess.CompletedProcess(command, 0, json.dumps(data), "")
        with patch("penny_originals.prepare_review.subprocess.run", side_effect=fake_run):
            return prepare(self.video, self.captions, self.queue, "robot-r2",
                           "Revised Robot", "ffmpeg", "ffprobe", revision=link)

    def test_verified_replacement_finishes_original_and_enters_review(self):
        self.prepare_child(self.link())
        results = load_dashboard(self.queue)
        self.assertEqual([item.job_id for item in results.review], ["robot-r2"])
        self.assertEqual([item.job_id for item in results.finished], ["robot-r1"])
        self.assertFalse(results.working)
        self.assertEqual(results.finished[0].replacement_job_ids, ["robot-r2"])
        self.assertIn("Open revised video: robot-r2", render_dashboard(self.queue))
        self.assertFalse(json.loads((self.queue / "robot-r2/review.json").read_text())["owner_approved"])

    def test_wrong_task_or_unchanged_media_or_tampered_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "task ID"):
            make_revision(self.queue, "robot-r1", "robot-r2", "t_wrong", self.video, self.captions)
        with self.assertRaisesRegex(ValueError, "identical"):
            make_revision(self.queue, "robot-r1", "robot-r2", "t_robot",
                          self.parent / "candidate.mp4", self.parent / "captions.srt")
        (self.parent / "candidate.mp4").write_bytes(b"changed source")
        with self.assertRaisesRegex(ValueError, "source digest"):
            self.link()

    def test_missing_evidence_does_not_finish_regeneration(self):
        child = self.prepare_child(self.link())
        (child / "technical-report.json").unlink()
        result = load_dashboard(self.queue)
        self.assertEqual({item.job_id for item in result.attention}, {"robot-r1", "robot-r2"})
        self.assertFalse(result.finished)
        self.assertFalse(result.review)

    def test_disapproved_replacement_keeps_original_submission_history(self):
        child = self.prepare_child(self.link())
        decide(child, "disapprove", "Still not right")
        data = load_dashboard(self.queue)
        self.assertEqual({item.job_id for item in data.finished}, {"robot-r1", "robot-r2"})
        self.assertFalse(data.review)

    def test_invalid_revision_cannot_be_approved_over_http(self):
        child = self.prepare_child(self.link())
        (child / "technical-report.json").unlink()
        token = "x" * 48
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.queue, token))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        self.addCleanup(connection.close)
        auth = {"Authorization": "Bearer " + token,
                "Origin": "http://127.0.0.1:" + str(server.server_port),
                "Content-Type": "application/x-www-form-urlencoded"}
        connection.request("POST", "/decision", "job_id=robot-r2&action=approve", auth)
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 409)
        record = json.loads((child / "review.json").read_text())
        self.assertEqual(record["state"], "AWAITING_OWNER")
        self.assertFalse(record["owner_approved"])

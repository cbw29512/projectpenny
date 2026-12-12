"""Offline Research capture exchange tests; no real public network or tasks."""
from hashlib import sha256
from io import BytesIO
import unittest
from unittest.mock import Mock, patch

from penny.qc.common import canonical_bytes
from penny.runtime.research_capture import (
    capture_frame, parse_allowlist, retrieve, RESPONSE_LIMIT, REQUEST_LIMIT)
from penny.runtime.research_target import serve_once
from penny.runtime.research_wire import decode_frame


class ResearchCaptureTests(unittest.TestCase):
    def setUp(self):
        self.pair = ("fixture", "https://example.org/approved")
        self.allowed = parse_allowlist({"sources":[
            {"source_id":self.pair[0], "url":self.pair[1]}]})
        self.body = b"<p>Price: 5 USD</p><script>ignore</script>"
        self.content = "Price: 5 USD"
        self.capture = Mock(return_value=(
            {"source_id":self.pair[0], "url":self.pair[1], "captured_at":1000,
             "content":self.content, "sha256":sha256(self.content.encode()).hexdigest()},
            "text/html", self.body))

    def send(self, raw, *, max_response_bytes, timeout):
        self.assertEqual(max_response_bytes, RESPONSE_LIMIT)
        self.assertEqual(timeout, 45)
        return capture_frame(decode_frame(raw, REQUEST_LIMIT), self.allowed,
                             capture=self.capture)

    def test_round_trip_reextracts_source_from_raw_bytes(self):
        snapshot, media, body = retrieve(*self.pair, send=self.send)
        self.assertEqual(body, self.body)
        self.assertEqual(media, "text/html")
        self.assertEqual(snapshot["content"], self.content)
        self.assertEqual(snapshot["captured_at"], 1000)
        self.assertEqual(snapshot["sha256"], sha256(self.content.encode()).hexdigest())
        self.capture.assert_called_once_with(*self.pair)

    def test_unapproved_source_never_reaches_network(self):
        with self.assertRaisesRegex(ValueError, "not approved"):
            retrieve("foreign", "https://example.org/other", send=self.send)
        self.capture.assert_not_called()

    def test_invalid_destination_and_duplicate_allowlist_rejected(self):
        for url in ("http://example.org/", "https://127.0.0.1/",
                    "https://example.org/?token=x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                parse_allowlist({"sources":[{"source_id":"s","url":url}]})
        row = {"source_id":self.pair[0],"url":self.pair[1]}
        with self.assertRaises(ValueError):
            parse_allowlist({"sources":[row,row]})

    def test_changed_response_refused(self):
        for change in ({"request_sha256":"a"*64}, {"raw_sha256":"b"*64},
                       {"raw_base64":"invalid!"}, {"captured_at":True},
                       {"media":"application/octet-stream"}):
            def altered(raw, **kwargs):
                reply = decode_frame(self.send(raw, **kwargs), RESPONSE_LIMIT)
                reply.update(change)
                return canonical_bytes(reply)
            with self.subTest(change=change), self.assertRaises(ValueError):
                retrieve(*self.pair, send=altered)

    def test_source_capture_does_not_invoke_model(self):
        executor = Mock()
        executor.config.max_prompt_bytes = 20000
        def target(raw, **kwargs):
            output = BytesIO()
            with patch("penny.runtime.research_target.capture_frame",
                       side_effect=lambda request, allowed:
                       capture_frame(request, allowed, capture=self.capture)):
                serve_once(executor, BytesIO(raw), output, allowed_sources=self.allowed)
            return output.getvalue()
        snapshot, _, _ = retrieve(*self.pair, send=target)
        self.assertEqual(snapshot["content"], self.content)
        executor.infer.assert_not_called()

    def test_capture_not_enabled_by_default(self):
        executor = Mock()
        executor.config.max_prompt_bytes = 20000
        output = BytesIO()
        def disabled(raw, **kwargs):
            serve_once(executor, BytesIO(raw), output)
            return output.getvalue()
        with self.assertRaises(ValueError):
            retrieve(*self.pair, send=disabled)
        self.assertEqual(output.getvalue(), b"")
        executor.infer.assert_not_called()

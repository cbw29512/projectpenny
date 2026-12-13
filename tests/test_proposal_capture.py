"""Protected acquisition reuses exact captures and rejects unapproved destinations."""
from dataclasses import replace
from hashlib import sha256
from http.client import HTTPResponse
from io import BytesIO
from time import monotonic
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, patch

from penny.runtime.bound_proposal_policy import ProposalPolicy
from penny.runtime.native_decision_history import DecisionLane
from penny.runtime.proposal_capture import parse_plan, resolve_capture
from penny.runtime.public_source_capture import extract_text, source_url, public_address, read_body


class CaptureTests(unittest.TestCase):
    def test_restricted_urls_and_dns(self):
        for url in ("http://example.org/","https://user@example.org/",
                    "https://127.0.0.1/","https://example.org:81/","https://example.org/?x=1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                source_url(url)
        with patch("socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",443))]):
            with self.assertRaises(ValueError):
                public_address("example.org")

    def test_http_body_framing(self):
        # Use the real HTTPResponse parser on in-memory wire bytes.
        for headers, body, expected in (
            (b"Content-Length: 4", b"data", b"data"),
            (b"Content-Length: 9", b"data", None),
            (b"Content-Length: 131073", b"data", None),
            (b"Content-Length: 4, 4", b"data", None),
            (b"Transfer-Encoding: chunked\r\nContent-Length: 4",
             b"4\r\ndata\r\n0\r\n\r\n", None),
            (b"Transfer-Encoding: gzip", b"data", None),
            (b"Transfer-Encoding: chunked", b"4\r\ndata\r\n0\r\n\r\n", b"data"),
            (b"Connection: close", b"data", b"data"),
        ):
            with self.subTest(headers=headers):
                wire = b"HTTP/1.1 200 OK\r\n" + headers + b"\r\n\r\n" + body
                sock = Mock()
                sock.makefile.return_value = BytesIO(wire)
                response = HTTPResponse(sock)
                response.begin()
                with response:
                    if expected is None:
                        with self.assertRaises(ValueError):
                            read_body(response, sock, monotonic() + 5)
                    else:
                        self.assertEqual(read_body(response, sock, monotonic() + 5), expected)

    def test_deterministic_text(self):
        self.assertEqual(extract_text(b"<p>Price: 5 USD</p><script>ignore</script>","text/html"),
                         "Price: 5 USD")

    def test_capture_reused_and_configuration_change_refused(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            root.chmod(0o700)
            lane=DecisionLane("penny-business","/db","task","/work","proposal",
                "authority","penny-research","qc",2)
            plan=parse_plan({"sources":[{"source_id":"s","url":"https://example.org/"}],
                "max_source_age":100,"max_receipt_age":60,"key_hex":"ab"*32})
            policy=ProposalPolicy(lane,str(root),10000,10000,capture_plan=plan)
            context={"profile":"penny-research","run_id":1}
            body=b"Price: 5 USD"
            snapshot={"source_id":"s","url":"https://example.org/","captured_at":990,
                      "sha256":sha256(body).hexdigest(),"content":body.decode()}
            with patch("penny.runtime.proposal_capture.validate_lane"), \
                 patch("penny.runtime.proposal_capture._claim"), \
                 patch("penny.runtime.proposal_capture.kernel") as kernel, \
                 patch("penny.runtime.proposal_capture.capture_source") as capture:
                kernel.return_value.list_events.return_value=[
                    Row(id=1,run_id=None,kind="created",payload={"status":"blocked"}),
                    Row(id=2,run_id=None,kind="blocked",payload={
                        "reason":"initial_status","status":"blocked","actor":"owner"}),
                    Row(id=3,run_id=None,kind="unblocked",payload={}),
                    Row(id=4,run_id=1,kind="claimed"),
                ]
                # Rejected initial capture must not poison the protected archive.
                bad_body=b"x"*1001
                bad=dict(snapshot,content=bad_body.decode(),
                         sha256=sha256(bad_body).hexdigest())
                for rejected,media,raw in (
                    (bad,"text/plain",bad_body),
                    (dict(snapshot,captured_at=800),"text/plain",body),
                    (dict(snapshot,content="Different text"),"text/plain",body),
                ):
                    capture.return_value=(rejected,media,raw)
                    with patch("penny.runtime.proposal_capture.persist_private_record") as persist:
                        with self.assertRaises(ValueError):
                            resolve_capture(None,context,policy,clock=lambda:1000,capture=capture)
                        persist.assert_not_called()
                # Valid source bytes can still be impossible to use within
                # the approved prompt. Refuse before creating any archive.
                capture.return_value=(snapshot,"text/plain",body)
                with self.assertRaisesRegex(ValueError,"prompt budget"):
                    resolve_capture(None,context,replace(policy,max_context_bytes=100),
                                    clock=lambda:1000,capture=capture)
                self.assertEqual(list(root.iterdir()),[])
                # Source-only budget succeeds but complete gateway admission
                # fails. No immutable record may survive this rejection.
                preflight=Mock(side_effect=ValueError("Complete proposal prompt exceeds approved byte budget"))
                with self.assertRaisesRegex(ValueError,"Complete proposal prompt"):
                    resolve_capture(None,context,policy,clock=lambda:1000,
                                    capture=capture,preflight=preflight)
                preflight.assert_called_once()
                self.assertIsNotNone(preflight.call_args.args[0].source_review)
                self.assertEqual(list(root.iterdir()),[])
                capture.reset_mock()
                admitted=Mock()
                first=resolve_capture(None,context,policy,clock=lambda:1000,
                                      capture=capture,preflight=admitted)
                second=resolve_capture(None,{"profile":"qc","run_id":2},policy,
                                       clock=lambda:1001,capture=capture,preflight=admitted)
                admitted.assert_called_once_with(first)
                self.assertEqual(first.source_review,second.source_review)
                capture.assert_called_once()
                changed=replace(policy,capture_plan=replace(plan,max_source_age=200))
                with self.assertRaisesRegex(ValueError,"identity"):
                    resolve_capture(None,context,changed,clock=lambda:1001,capture=capture)
                with self.assertRaisesRegex(ValueError,"stale"):
                    resolve_capture(None,context,policy,clock=lambda:1200,capture=capture)
                capture.assert_called_once()


    def test_configured_remote_capture_never_falls_back_and_qc_reuses_archive(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            root.chmod(0o700)
            lane=DecisionLane("penny-business","/db","task","/work","proposal",
                "authority","penny-research","qc",2)
            plan=parse_plan({"sources":[{"source_id":"s","url":"https://example.org/"}],
                "max_source_age":100,"max_receipt_age":60,"key_hex":"ab"*32})
            policy=ProposalPolicy(lane,str(root),10000,10000,capture_plan=plan,
                                  research_route=Row(credential_sha256="b"*64))
            context={"profile":"penny-research","task_id":"task","run_id":1}
            body=b"Price: 5 USD"
            snapshot={"source_id":"s","url":"https://example.org/","captured_at":990,
                      "sha256":sha256(body).hexdigest(),"content":body.decode()}
            with patch("penny.runtime.proposal_capture.validate_lane"), \
                 patch("penny.runtime.proposal_capture._claim"), \
                 patch("penny.runtime.proposal_capture.kernel") as kernel, \
                 patch("penny.runtime.research_route.capture_remote") as remote:
                kernel.return_value.list_events.return_value=[Row(id=1,run_id=1,kind="claimed")]
                remote.side_effect=TimeoutError("synthetic")
                with self.assertRaises(TimeoutError):
                    resolve_capture(None,context,policy,clock=lambda:1000)
                self.assertEqual(list(root.iterdir()),[])
                remote.side_effect=None
                remote.return_value=(snapshot,"text/plain",body)
                first=resolve_capture(None,context,policy,clock=lambda:1000)
                second=resolve_capture(None,{"profile":"qc","task_id":"task","run_id":2},
                                       policy,clock=lambda:1001)
                self.assertEqual(first.source_review,second.source_review)
                self.assertEqual(remote.call_count,2)
                # A local acquisition or different credential cannot adopt
                # the previously bound remote archive.
                for changed in (replace(policy,research_route=None),
                    replace(policy,research_route=Row(credential_sha256="c"*64))):
                    with self.assertRaisesRegex(ValueError,"identity"):
                        resolve_capture(None,context,changed,clock=lambda:1001)
                self.assertEqual(remote.call_count,2)

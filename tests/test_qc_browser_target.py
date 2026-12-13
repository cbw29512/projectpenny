"""Exercise the browser endpoint without executing untrusted HTML."""
import base64
from hashlib import sha256
from io import BytesIO
import unittest
from unittest.mock import Mock

from penny.qc.browser_target import serve_browser_once, MAX_REQUEST
from penny.qc.common import canonical_bytes


class BrowserTargetTests(unittest.TestCase):
    def setUp(self):
        self.html=b"<html>fixture</html>"
        self.digest=sha256(self.html).hexdigest()
        self.frame={"schema":"penny.browser-exchange/v1","mode":"layout",
                    "artifact_sha256":self.digest,
                    "html":base64.b64encode(self.html).decode("ascii")}
        self.result={"schema":"penny.profit-browser-trial/v1",
                     "mode":"layout","artifact_sha256":self.digest,
                     "network_namespace_verified":True,"physical_browser_trial":True,
                     "native_review_receipt":False,"product_accepted":False,
                     "untrusted_product_isolation_verified":False}
        self.runner=Mock(return_value=self.result)
        self.output=BytesIO()

    def serve(self,raw=None):
        serve_browser_once(BytesIO(canonical_bytes(self.frame) if raw is None else raw),
                           self.output,runner=self.runner)

    def test_exact_request_and_response(self):
        self.serve()
        self.runner.assert_called_once_with(self.html,mode="layout")
        self.assertEqual(self.output.getvalue(),canonical_bytes(self.result))

    def test_invalid_requests_do_not_execute(self):
        original=dict(self.frame)
        for change in ({"mode":"shell"},{"artifact_sha256":"0"*64},
                       {"html":"!"},{"command":"arbitrary"}):
            with self.subTest(change=change):
                self.frame={**original,**change}
                with self.assertRaises(ValueError):
                    self.serve()
        with self.assertRaises(ValueError):
            self.serve(b"x"*(MAX_REQUEST+1))
        self.runner.assert_not_called()
        self.assertEqual(self.output.getvalue(),b"")

    def test_wrong_response_never_written(self):
        for key,value in (("artifact_sha256","0"*64),("mode","functional"),
                          ("product_accepted",True),("native_review_receipt",True)):
            with self.subTest(key=key):
                self.runner.return_value={**self.result,key:value}
                with self.assertRaises(ValueError):
                    self.serve()
        self.assertEqual(self.output.getvalue(),b"")

    def test_versioned_request_checks_installed_revision_before_execution(self):
        frame={**self.frame,"schema":"penny.browser-exchange/v2","runtime_revision":"a"*40}
        for revision in (None,"b"*40):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                serve_browser_once(BytesIO(canonical_bytes(frame)), self.output,
                                   runner=self.runner,runtime_revision=revision)
        self.runner.assert_not_called()
        self.assertEqual(self.output.getvalue(),b"")
        serve_browser_once(BytesIO(canonical_bytes(frame)), self.output,
                           runner=self.runner,runtime_revision="a"*40)
        self.runner.assert_called_once_with(self.html,mode="layout")
        self.assertEqual(self.output.getvalue(),
                         canonical_bytes({**self.result,"runtime_revision":"a"*40}))

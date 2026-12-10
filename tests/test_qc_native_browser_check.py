"""Native browser checks must preserve archive identity and the review fence."""
from hashlib import sha256
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from penny.qc.native_browser_check import run_native_browser_check
from penny.qc.archived_browser_comparison import LAYOUT_CHECK


class NativeBrowserCheckTests(unittest.TestCase):
    def setUp(self):
        self.raw=b"<html>candidate</html>"
        self.request={"review_id":"review-1","submission":{
            "revision":"r","manifest_sha256":"a"*64}}
        self.lane=SimpleNamespace(approved_paths=frozenset({"index.html"}))
        self.limits=SimpleNamespace(max_file_bytes=10000,max_payload_bytes=10000,
                                    max_text_chars=200)
        self.runner=Mock(return_value={"diagnostic":"fixture"})
        self.report={"status":"passed","comparison":{"viewports":[]}}
        self.prefix="penny.qc.native_browser_check."

    def execute(self, *, changed=False, foreign=False, failed=False):
        if failed:
            self.report={"status":"failed","comparison":{"viewports":[
                {"findings":[{"code":"horizontal-overflow"}]}]}}
        with patch(self.prefix+"load_native_review",return_value=(
                self.request,{"index.html":self.raw})), \
             patch(self.prefix+"hermes_review._kernel"), \
             patch(self.prefix+"hermes_review._snapshot",side_effect=[
                 ("claim",1),("changed" if changed else "claim",1)]), \
             patch(self.prefix+"time",side_effect=[10,11]), \
             patch(self.prefix+"compare_archived_trial",return_value=self.report) as compare, \
             patch(self.prefix+"persist_private_record") as persist, \
             patch(self.prefix+"verify_check_log",return_value=True) as verify:
            result=run_native_browser_check(None,"task",submission_lane=self.lane,
                review_lane=None,reviewer_run_id=3,path="other.html" if foreign else "index.html",
                check_id=LAYOUT_CHECK,limits=self.limits,log_root="/fixture",
                trusted_runner=self.runner)
            self.runner.assert_called_once_with(self.raw,mode="layout")
            compare.assert_called_once()
            _,digest,encoded=persist.call_args.args
            self.assertEqual(digest,sha256(encoded).hexdigest())
            self.assertEqual(result[0]["log_sha256"],digest)
            self.assertEqual(result[1]["trial"],self.runner.return_value)
            verify.assert_called_once()
            return result

    def test_log_binding(self):
        record,report,summary=self.execute()
        self.assertEqual(record["status"],"passed")
        self.assertIsNone(summary)

    def test_measured_failure(self):
        record,report,summary=self.execute(failed=True)
        self.assertEqual(record["status"],"failed")
        self.assertIn("horizontal-overflow",summary)

    def test_changed_claim_refused(self):
        with self.assertRaises(ValueError):
            self.execute(changed=True)

    def test_foreign_path_never_executed(self):
        with self.assertRaises(ValueError):
            self.execute(foreign=True)
        self.runner.assert_not_called()

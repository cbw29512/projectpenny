"""The owner versioned replay must reject mismatched protocol evidence."""
from unittest.mock import Mock
import unittest

from penny.qc.common import canonical_bytes
from penny.qc.ollama_transport import strict_json
from penny.qc.browser_ssh import BrowserLink
from scripts.replay_browser_v2_controls import versioned_control, REV, BROWSER
from test_qc_browser_diagnostic_replay import pair


class VersionedReplayTests(unittest.TestCase):
    def test_versioned_control_recomputes_and_binds_exact_reply(self):
        request,result=pair("functional","passed")
        result.update(browser=BROWSER,runtime_revision=REV)
        exchange=Mock(return_value=canonical_bytes(result))
        cfg=BrowserLink("192.168.50.50","/owner/identity","/owner/pin")
        opts=dict(cfg=cfg,revision=REV,mode="functional",expected="passed",exchange=exchange)
        frame,reply,report=versioned_control(canonical_bytes(request),**opts)
        self.assertEqual(strict_json(frame)["runtime_revision"],REV)
        self.assertEqual(reply,canonical_bytes(result))
        self.assertEqual(report["cases"],8)
        self.assertEqual(report["runtime_revision"],REV)
        self.assertEqual(exchange.call_args.args[1],frame)
        for invalid in ({**result,"runtime_revision":"a"*40},
                        {**result,"browser":"Chrome/other"},
                        {**result,"comparison":{"status":"passed"}}):
            exchange.return_value=canonical_bytes(invalid)
            with self.assertRaises(ValueError):
                versioned_control(canonical_bytes(request),**opts)


if __name__=="__main__":
    unittest.main()

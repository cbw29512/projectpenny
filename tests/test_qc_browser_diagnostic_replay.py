"""Recorded control replay regressions; synthetic observations are not physical evidence."""
import base64
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from penny.qc.browser_diagnostic_replay import verify_control, verify_replay, CONTROLS
from penny.qc.browser_layout_comparison import compare_layout
from penny.qc.profit_browser_cases import compare_observations, specifications
from penny.qc.common import canonical_bytes
from test_qc_browser_layout_comparison import observations
from test_qc_profit_browser_cases import fixture


def pair(mode, expected):
    html = (mode + "-" + expected).encode()
    identity = sha256(html).hexdigest()
    spec = specifications()[0]
    rows = observations(spec) if mode == "layout" else fixture()
    if expected == "failed":
        for row in rows:
            if mode == "layout":
                row["geometry"]["scrollWidth"] += 2000
                row["findings"] = [{"code": "horizontal-overflow"}]
                row["status"] = "failed"
            else:
                row["error"] = {"visible": False, "text": ""}
                row["outputs"]["outProfit"]["text"] = "wrong"
    comparison = (compare_layout(rows, spec) if mode == "layout"
                  else compare_observations(rows))
    request = {"schema": "penny.browser-exchange/v1", "mode": mode,
               "artifact_sha256": identity, "html": base64.b64encode(html).decode()}
    result = {"schema": "penny.profit-browser-trial/v1", "browser": "Chrome/test",
              "artifact_sha256": identity, "mode": mode, "observations": rows,
              "comparison": comparison, "physical_browser_trial": True,
              "network_namespace_verified": True, "native_review_receipt": False,
              "untrusted_product_isolation_verified": False, "product_accepted": False}
    return request, result


class BrowserDiagnosticReplayTests(unittest.TestCase):
    def test_all_four_controls_and_no_authority(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            for name, mode, expected in CONTROLS:
                request, result = pair(mode, expected)
                (root / (name + ".request.json")).write_bytes(canonical_bytes(request))
                (root / (name + ".result.json")).write_bytes(canonical_bytes(result))
            report = verify_replay(root, runtime_revision="a"*40)
            self.assertEqual(report["cases"], 20)
            self.assertTrue(report["recorded_observations_verified"])
            self.assertFalse(report["origin_authenticated"])
            self.assertFalse(report["reviewer_isolation_verified"])
            self.assertFalse(report["production_authorized"])

    def test_forged_verdict_or_identity_refused(self):
        request, original = pair("functional", "passed")
        for field, value in (("artifact_sha256", "b"*64),
                             ("product_accepted", True),
                             ("comparison", {"status": "passed"})):
            result = deepcopy(original)
            result[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                verify_control(canonical_bytes(request), canonical_bytes(result),
                               mode="functional", expected="passed")
        with self.assertRaises(ValueError):
            verify_control(canonical_bytes(request)+b" ", canonical_bytes(original),
                           mode="functional", expected="passed")


if __name__ == "__main__":
    unittest.main()

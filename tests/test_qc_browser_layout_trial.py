"""Layout observations cannot imply full accessibility or product approval."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from run_profit_browser_trial import compare_layout


def rows():
    return [{"viewport":{"width":w,"height":800,"mobile":m,"deviceScaleFactor":1},
             "findings":[],"status":"passed"} for w,m in ((360,True),(1280,False))]


class LayoutTrialTests(unittest.TestCase):
    def test_exact_viewports_and_negative_controls(self):
        report=compare_layout(rows())
        self.assertEqual(report["status"],"passed")
        self.assertFalse(report["full_accessibility_verified"])
        self.assertFalse(report["product_accepted"])
        observed=rows()
        observed[0]["findings"]=[{"code":"horizontal-overflow"}]
        with self.assertRaises(ValueError):
            compare_layout(observed)
        observed[0]["status"]="failed"
        self.assertEqual(compare_layout(observed)["status"],"failed")
        with self.assertRaises(ValueError):
            compare_layout(observed[:1])
        with self.assertRaises(ValueError):
            compare_layout(list(reversed(observed)))

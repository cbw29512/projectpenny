"""Layout observations cannot imply full accessibility or product approval."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from run_profit_browser_trial import compare_layout, specifications


def rows():
    spec=specifications()[0]
    interactive=[r["id"] for r in spec["inputs"]]+[spec["button"]]
    ids=interactive+spec["outputs"]
    return [{"viewport":{"width":w,"height":800,"mobile":m,"deviceScaleFactor":1},
             "geometry":{"width":w,"innerWidth":w,"scrollWidth":w,"visualWidth":w,
                         "rows":[{"id":i,"left":10,"right":100,"width":90,
                                  "height":20,"visible":True} for i in ids]},
             "names":{i:{"name":i,"role":"button" if i==spec["button"] else "spinbutton"}
                      for i in interactive},
             "focus":interactive.copy(),"findings":[],"status":"passed"}
            for w,m in ((360,True),(1280,False))]


class LayoutTrialTests(unittest.TestCase):
    def test_exact_viewports_and_negative_controls(self):
        report=compare_layout(rows())
        self.assertEqual(report["status"],"passed")
        self.assertFalse(report["full_accessibility_verified"])
        self.assertFalse(report["product_accepted"])
        observed=rows()
        observed[0]["geometry"]["scrollWidth"]=400
        with self.assertRaises(ValueError):
            compare_layout(observed)
        observed[0]["findings"]=[{"code":"horizontal-overflow"}]
        observed[0]["status"]="failed"
        self.assertEqual(compare_layout(observed)["status"],"failed")
        with self.assertRaises(ValueError):
            compare_layout(observed[:1])
        with self.assertRaises(ValueError):
            compare_layout(list(reversed(observed)))

    def test_missing_or_contradictory_raw_evidence(self):
        for key in ("geometry","names","focus"):
            with self.subTest(key=key):
                observed=rows()
                del observed[0][key]
                with self.assertRaises(ValueError):
                    compare_layout(observed)
        for change in ("hidden","unnamed","unreachable","foreign"):
            with self.subTest(change=change):
                observed=rows()
                row=observed[0]
                if change=="hidden":
                    row["geometry"]["rows"][0]["visible"]=False
                elif change=="unnamed":
                    row["names"]["price"]["name"]=" "
                elif change=="unreachable":
                    row["focus"].remove("price")
                else:
                    row["geometry"]["rows"][0]["id"]="foreign"
                with self.assertRaises(ValueError):
                    compare_layout(observed)

    def test_desktop_scrollbar_and_measured_accessibility_failure(self):
        observed=rows()
        observed[1]["geometry"].update(width=1265,scrollWidth=1265,visualWidth=1265)
        self.assertEqual(compare_layout(observed)["status"],"passed")
        row=observed[0]
        row["names"]["price"]["name"]=""
        row["focus"].remove("price")
        row["findings"]=[{"id":"price","code":"missing-accessible-name"},
                         {"id":"price","code":"not-keyboard-reached"}]
        row["status"]="failed"
        self.assertEqual(compare_layout(observed)["status"],"failed")

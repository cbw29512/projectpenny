"""Archived browser evidence must match the exact candidate and check."""
from copy import deepcopy
from hashlib import sha256
import unittest

from penny.qc.archived_browser_comparison import compare_archived_trial, LAYOUT_CHECK, FUNCTIONAL_CHECK
from penny.qc.browser_layout_comparison import compare_layout, layout_controls
from penny.qc.profit_browser_cases import specifications
from penny.qc.common import ValidationLimits


class ArchivedBrowserTests(unittest.TestCase):
    def setUp(self):
        self.limits=ValidationLimits(100000,4,10000,40000,10,10,10,10,10,500,200)
        self.path="index.html"
        self.raw=b"<html>candidate</html>"
        h=sha256(self.raw).hexdigest()
        self.artifacts={self.path:self.raw}
        self.request={"review_id":"test-review","submission":{"manifest_sha256":"a"*64},
                      "artifacts":[{"relative_path":self.path,"sha256":h,"size_bytes":len(self.raw)}]}
        spec=specifications()[0]
        interactive,ids=layout_controls(spec)
        rows=[{"viewport":{"width":w,"height":800,"mobile":m,"deviceScaleFactor":1},
               "geometry":{"width":w,"innerWidth":w,"scrollWidth":w,"visualWidth":w,
                           "rows":[{"id":i,"left":10,"right":100,"width":90,"height":20,
                                    "visible":True} for i in ids]},
               "names":{i:{"name":i,"role":"textbox"} for i in interactive},
               "focus":interactive.copy(),"findings":[],"status":"passed"}
              for w,m in ((360,True),(1280,False))]
        self.trial={"schema":"penny.profit-browser-trial/v1","browser":"Chrome/test",
                    "artifact_sha256":h,"network_namespace_verified":True,"mode":"layout",
                    "observations":rows,"comparison":compare_layout(rows,spec),
                    "physical_browser_trial":True,"native_review_receipt":False,
                    "untrusted_product_isolation_verified":False,"product_accepted":False}

    def compare(self,trial=None,check=LAYOUT_CHECK):
        return compare_archived_trial(self.request,self.artifacts,path=self.path,
            check_id=check,trial=self.trial if trial is None else trial,limits=self.limits)

    def test_matching_archive_is_diagnostic_only(self):
        result=self.compare()
        self.assertEqual(result["status"],"passed")
        self.assertFalse(result["execution_authenticated"])
        self.assertFalse(result["product_accepted"])

    def test_other_revision_or_mode_refused(self):
        for key,value in (("artifact_sha256","b"*64),("product_accepted",True),
                          ("native_review_receipt",True),("mode","functional")):
            with self.subTest(key=key):
                trial=deepcopy(self.trial)
                trial[key]=value
                with self.assertRaises(ValueError):
                    self.compare(trial)
        with self.assertRaises(ValueError):
            self.compare(check=FUNCTIONAL_CHECK)
        self.artifacts[self.path]=b"<html>changed</html>"
        with self.assertRaises(ValueError):
            self.compare()

    def test_report_is_recomputed(self):
        trial=deepcopy(self.trial)
        trial["comparison"]["status"]="failed"
        with self.assertRaises(ValueError):
            self.compare(trial)
        trial=deepcopy(self.trial)
        trial["observations"][0]["geometry"]["scrollWidth"]=500
        with self.assertRaises(ValueError):
            self.compare(trial)

    def test_measured_failure_preserved(self):
        trial=deepcopy(self.trial)
        row=trial["observations"][0]
        row["geometry"]["scrollWidth"]=500
        row["findings"]=[{"code":"horizontal-overflow"}]
        row["status"]="failed"
        trial["comparison"]=compare_layout(trial["observations"],specifications()[0])
        self.assertEqual(self.compare(trial)["status"],"failed")

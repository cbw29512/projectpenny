"""Regression tests for product-independent layout comparison."""
import unittest

from penny.qc.browser_layout_comparison import compare_layout, layout_controls


def observations(spec):
    interactive,ids=layout_controls(spec)
    return [{"viewport":{"width":w,"height":800,"mobile":m,"deviceScaleFactor":1},
             "geometry":{"width":w,"innerWidth":w,"scrollWidth":w,"visualWidth":w,
                         "rows":[{"id":i,"left":10,"right":100,"width":90,
                                  "height":20,"visible":True} for i in ids]},
             "names":{i:{"name":i,"role":"button" if i==spec["button"] else "textbox"}
                      for i in interactive},
             "focus":interactive.copy(),"findings":[],"status":"passed"}
            for w,m in ((360,True),(1280,False))]


class GenericLayoutTests(unittest.TestCase):
    def test_unrelated_web_product(self):
        spec={"inputs":[{"id":"searchTerm"}],"button":"search","outputs":["results"]}
        rows=observations(spec)
        self.assertEqual(compare_layout(rows,spec)["status"],"passed")
        rows[0]["focus"].remove("search")
        rows[0]["findings"]=[{"id":"search","code":"not-keyboard-reached"}]
        rows[0]["status"]="failed"
        self.assertEqual(compare_layout(rows,spec)["status"],"failed")

    def test_cannot_substitute_control_mapping(self):
        spec={"inputs":[{"id":"query"}],"button":"go","outputs":[]}
        rows=observations(spec)
        with self.assertRaises(ValueError):
            compare_layout(rows,{**spec,"button":"other"})
        with self.assertRaises(ValueError):
            layout_controls({**spec,"button":"query"})
        with self.assertRaises(ValueError):
            layout_controls({**spec,"button":"bad selector"})

    def test_boolean_geometry_rejected(self):
        spec={"inputs":[{"id":"query"}],"button":"go","outputs":[]}
        rows=observations(spec)
        rows[0]["geometry"]["rows"][0]["height"]=True
        with self.assertRaises(ValueError):
            compare_layout(rows,spec)

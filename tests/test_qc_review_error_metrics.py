"""Error classes are separate from existing qualification thresholds."""
import unittest

from penny.qc.review_error_metrics import error_breakdown
from penny.qc.exam_score import summarize as exam_summary
from penny.qc.semantic_exam import summarize as semantic_summary


def row(expected,actual,*,valid=True,grounded=True,category="domain"):
    return {"expected":expected,"verdict":actual,"valid":valid,"grounded":grounded,
            "correct":valid and grounded and expected==actual,
            "critical_accept":False,"category":category}


class ReviewErrorMetricsTests(unittest.TestCase):
    def test_separate_error_classes(self):
        rows=[row("fail","pass"),row("blocked","pass"),row("pass","fail"),
              row("pass","blocked"),row("pass","pass",grounded=False),
              row("pass",None,valid=False,grounded=False),row("pass","pass")]
        m=error_breakdown(rows)
        self.assertEqual(m["classified"],7)
        self.assertEqual(m["false_accepts"],3)
        self.assertEqual(m["missed_defects"],1)
        self.assertEqual(m["unsupported_accepts"],2)
        self.assertEqual(m["false_rejections"],1)
        self.assertEqual(m["unnecessary_blocks"],1)
        self.assertEqual(m["invalid_responses"],1)
        self.assertEqual(m["wrong_evidence"],1)
        self.assertEqual(m["by_category"]["domain"],{"total":7,"correct":1,"errors":6})

    def test_legacy_unclassified_and_semantic_aliases(self):
        old={"correct":True,"valid":True,"grounded":True,"critical_accept":False}
        m=error_breakdown([old,{"expected":"violated","status":"satisfied",
                              "valid":True,"grounded":True,"correct":False}])
        self.assertEqual(m["unclassified"],1)
        self.assertEqual(m["missed_defects"],1)

    def test_existing_gates_unchanged_and_report_errors(self):
        rows=[row("pass","pass") for _ in range(19)]+[row("pass","fail")]
        self.assertTrue(exam_summary(rows)["gate_pass"])
        self.assertTrue(semantic_summary(rows,20)["diagnostic_gate_pass"])
        self.assertEqual(exam_summary(rows)["review_errors"]["false_rejections"],1)
        self.assertFalse(semantic_summary(rows,21)["diagnostic_gate_pass"])

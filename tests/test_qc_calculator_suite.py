"""Known calculator suite output cannot be replaced by an aggregate claim."""
import unittest

from penny.qc.calculator_suite import CASES, classify_output, verify_suite


def report(names, failed=(), summary=None):
    lines=["PASS: "+name for name in names]
    lines.extend("FAIL: "+name+": actual mismatch" for name in failed)
    return "\n".join([*lines,summary or f"{len(names)} passed, {len(failed)} failed"])


class CalculatorSuiteTests(unittest.TestCase):
    def test_exact_existing_suite_and_distinct_product_failure(self):
        result=classify_output(report(CASES),0)
        self.assertEqual((result["status"],result["passed"],result["failed"]),("passed",18,0))
        result=classify_output(report(CASES[1:],CASES[:1]),1)
        self.assertEqual((result["status"],result["passed"],result["failed"]),("failed",17,1))

    def test_missing_duplicate_or_contradictory_evidence_refused(self):
        for output,code in (("18 passed, 0 failed",0),
                            (report((*CASES[:-1],CASES[0])),0),
                            (report(CASES),1),
                            (report(CASES[1:],("unknown test",)),1),
                            (report(CASES,summary="19 passed, 0 failed"),0)):
            with self.subTest(code=code),self.assertRaises(ValueError):
                classify_output(output,code)
        with self.assertRaises(ValueError):
            verify_suite(b"substituted tests")


if __name__=="__main__":
    unittest.main()

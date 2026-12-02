"""Benchmark deltas must preserve quality/speed tradeoffs and exact evidence."""
import unittest
from dataclasses import replace
from penny.progress.upgrade_benchmark import Benchmark, compare_upgrade


class UpgradeBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.before=Benchmark("a"*64,"b"*64,"c"*64,20,12,3,10000)
        self.after=Benchmark("a"*64,"d"*64,"e"*64,20,16,1,8000)

    def test_improvement(self):
        result=compare_upgrade(self.before,self.after)
        self.assertEqual(result["direction"],"improved")
        self.assertEqual(result["correct_delta"],4)
        self.assertEqual(result["failures_avoided"],2)
        self.assertEqual(result["elapsed_ms_saved"],2000)
        self.assertFalse(result["purchase_authorized"])
        self.assertFalse(result["hardware_causality_verified"])

    def test_tradeoffs_not_hidden(self):
        result=compare_upgrade(self.before,replace(self.after,correct=10))
        self.assertEqual(result["direction"],"mixed")

    def test_unmatched_or_invalid_runs(self):
        for after in (replace(self.after,suite_sha256="f"*64),
                      replace(self.after,attempted=21),
                      replace(self.after,configuration_sha256="b"*64),
                      replace(self.after,evidence_sha256="c"*64),
                      replace(self.after,correct=20,failed=1),
                      replace(self.after,elapsed_ms=True)):
            with self.assertRaises(ValueError):
                compare_upgrade(self.before,after)

    def test_regression_and_unchanged(self):
        same=replace(self.after,correct=12,failed=3,elapsed_ms=10000)
        self.assertEqual(compare_upgrade(self.before,same)["direction"],"unchanged")
        worse=replace(same,correct=11,elapsed_ms=11000)
        self.assertEqual(compare_upgrade(self.before,worse)["direction"],"regressed")

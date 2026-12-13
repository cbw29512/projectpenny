"""Aggregate coverage and read-only native projection regressions."""
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from penny.qc.review_metrics_transport import validate_review_metrics
from scripts.read_product_review_metrics import read_metrics


def sample():
    return {"schema":"penny-product-review-metrics/v2","sampled_at":1000,
            "scope":"protected-product-policy-records","tasks":2,
            "validated_policies":2,"unavailable_policies":0,
            "candidate_attempts":3,"verified_attempts":2,"unverified_attempts":1,
            "verdicts":{"pass":1,"fail":1,"blocked":0},
            "inspection_usage":{"qc":{"observations":0,"input_tokens":0,"output_tokens":0},
                "nucbox-qc":{"observations":2,"input_tokens":100,"output_tokens":20}}}


class ReviewMetricsTests(unittest.TestCase):
    def test_strict_scope_coverage_and_privacy(self):
        row=sample()
        self.assertEqual(validate_review_metrics(row,1000),row)
        for extra in ({"verified_attempts":3},{"tasks":21},{"reason":"private"},
                      {"sampled_at":1005},{"verdicts":{"pass":2,"fail":1,"blocked":0}},
                      {"inspection_usage":{"qc":{"observations":0,"input_tokens":1,"output_tokens":0}}}):
            self.assertIsNone(validate_review_metrics({**row,**extra},1000))
        self.assertIsNone(validate_review_metrics(row,1046))
        missing={**row,"verified_attempts":0,"unverified_attempts":3,
                 "verdicts":None,"inspection_usage":None}
        self.assertEqual(validate_review_metrics(missing,1000),missing)
        self.assertIsNone(validate_review_metrics({**missing,"verdicts":{"pass":0,"fail":0,"blocked":0}},1000))

    def test_readonly_native_db(self):
        with TemporaryDirectory() as folder:
            path=Path(folder).resolve()/"native.db"
            with sqlite3.connect(path) as conn:
                conn.executescript("CREATE TABLE task_events(task_id TEXT); CREATE TABLE task_runs(task_id TEXT);")
            before=path.read_bytes()
            def project(conn, policies, *, now):
                self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0],1)
                with self.assertRaises(sqlite3.OperationalError):
                    conn.execute("INSERT INTO task_events VALUES ('test')")
                return sample()
            with patch("scripts.read_product_review_metrics.project_review_history",side_effect=project):
                self.assertEqual(read_metrics(["a","b"],now=1000,
                    loader=lambda _:SimpleNamespace(db=str(path))),sample())
            self.assertEqual(path.read_bytes(),before)
            self.assertIsNone(read_metrics(["a","a"],now=1000))

    def test_invalid_policy_does_not_invent_review_counts(self):
        def rejected(_):
            raise ValueError("Unsupported contract")
        row=read_metrics(["a","b"],now=1000,loader=rejected)
        self.assertEqual(row["tasks"],2)
        self.assertEqual(row["validated_policies"],0)
        self.assertEqual(row["unavailable_policies"],2)
        for name in ("candidate_attempts","verified_attempts","unverified_attempts",
                     "verdicts","inspection_usage"):
            self.assertIsNone(row[name])
        self.assertIsNone(validate_review_metrics({**row,"verified_attempts":0},1000))

    def test_partial_policy_scope_does_not_hide_valid_history(self):
        with TemporaryDirectory() as folder:
            path=Path(folder).resolve()/"native.db"
            with sqlite3.connect(path) as conn:
                conn.executescript("CREATE TABLE task_events(task_id TEXT); CREATE TABLE task_runs(task_id TEXT);")
            def loader(task_id):
                if task_id=="bad":
                    raise ValueError("Unsupported contract")
                return SimpleNamespace(db=str(path))
            with patch("scripts.read_product_review_metrics.project_review_history",return_value=sample()) as project:
                row=read_metrics(["good","bad"],now=1000,loader=loader)
            self.assertEqual(list(project.call_args.args[1]),["good"])
            self.assertEqual(row["validated_policies"],1)
            self.assertEqual(row["unavailable_policies"],1)
            self.assertEqual(row["verified_attempts"],2)
            self.assertEqual(row["verdicts"],sample()["verdicts"])

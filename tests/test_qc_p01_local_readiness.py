"""Owner-local release gate must verify residency and preserve native holds."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from p01_local_readiness import verify_local_review, check_held_card, check_producer_resume
from migrate_p01_local_qc import LOCAL
from penny.qc.adapter_config import AdapterConfig
from penny.qc.semantic_adapter import validate_residency


class P01LocalReadinessTests(unittest.TestCase):
    def setUp(self):
        self.policy=Row(submission=Row(contract_id="p01-web-source-baseline",
            contract_version="2",producer_profile="penny"),
            review=Row(reviewer_profile="qc",worker_id="qc"),remote=None,
            review_policy=Row(model=AdapterConfig(**LOCAL),semantic_map={"doc":["report"]}))
        self.rows=[{"name":LOCAL["model"],"digest":LOCAL["model_digest"],
                    "context_length":LOCAL["context"]}]
        self.request=Mock(return_value={"models":self.rows})
    def check(self):
        return verify_local_review(self.policy,expected=LOCAL,
            request=self.request,residency=validate_residency)
    def test_exact_local_residency(self):
        self.assertTrue(self.check()["exclusive_residency"])
        self.request.assert_called_once_with("/api/ps",timeout=10,max_response_bytes=2097152)
    def test_remote_or_wrong_model_refused_before_network(self):
        self.policy.remote=object()
        with self.assertRaisesRegex(ValueError,"exact qualified local"):
            self.check()
        self.policy.remote=None
        self.policy.review_policy.model=AdapterConfig(**{**LOCAL,"context":8192})
        with self.assertRaisesRegex(ValueError,"exact qualified local"):
            self.check()
        self.request.assert_not_called()
    def test_missing_wrong_context_or_second_model_refused(self):
        for rows in ([],[{**self.rows[0],"context_length":8192}],self.rows+[{"name":"other"}]):
            self.request.return_value={"models":rows}
            with self.assertRaises(ValueError):
                self.check()
    def test_live_claim_or_other_ready_card_refused(self):
        task=Row(status="blocked",assignee="penny",current_run_id=None,claim_lock=None)
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("CREATE TABLE tasks (id TEXT,status TEXT)")
            conn.execute("INSERT INTO tasks VALUES ('p01','blocked')")
            check_held_card(conn,task,"p01")
            task.claim_lock="stale"
            with self.assertRaisesRegex(ValueError,"idle held"):
                check_held_card(conn,task,"p01")
            task.claim_lock=None
            conn.execute("INSERT INTO tasks VALUES ('other','ready')")
            with self.assertRaisesRegex(ValueError,"Another business"):
                check_held_card(conn,task,"p01")

    def test_native_unblock_destination_must_be_producer_ready(self):
        native=Mock()
        native._resume_status_from_events.return_value="ready"
        native._landing_status_after_parents.return_value="ready"
        conn=object()
        check_producer_resume(conn,native,"p01")
        native._resume_status_from_events.assert_called_once_with(conn,"p01")
        native._landing_status_after_parents.assert_called_once_with(conn,"p01")
        native._resume_status_from_events.return_value="review"
        with self.assertRaisesRegex(ValueError,"review reconciliation"):
            check_producer_resume(conn,native,"p01")
        native._resume_status_from_events.return_value="ready"
        native._landing_status_after_parents.return_value="todo"
        with self.assertRaisesRegex(ValueError,"unfinished native dependencies"):
            check_producer_resume(conn,native,"p01")

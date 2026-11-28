"""Private board lifecycle projection; no commercial outcome inferred."""
import time
import unittest
from hashlib import sha256
from uuid import uuid4
import psycopg
from database_fixture import DSN, DatabaseFixture
from penny.business.store import stage
from penny.business.state import Category, Metric, Action
from penny.business.review import advance


@unittest.skipUnless(DSN, "disposable PostgreSQL not configured")
class KioskBoardTests(DatabaseFixture):
    def cards(self):
        with psycopg.connect(self.dsn) as conn:
            return conn.execute("SELECT snapshot->'business_board' FROM kiosk_snapshot").fetchone()[0]

    def test_board_lifecycle_and_unattributed_finances(self):
        self.assertEqual(self.cards(), [])
        evidence = b"synthetic board observation"
        reviewer = uuid4()
        q = stage(self.dsn, source_ref="board-test", category=Category.DIGITAL_PRODUCT,
                  title="Private checklist", hypothesis="PRIVATE_HYPOTHESIS",
                  metric=Metric.PROTOTYPE_CHECKS_PASSED, target=5,
                  duration_seconds=600, additional_cash_cents=0,
                  evidence_ref="private:board", evidence=evidence,
                  reviewer_id=reviewer, review_until=int(time.time())+3600).entry_id
        args = dict(expected_proposal_sha256=sha256(evidence).hexdigest(),
                    evidence_ref="private:board", evidence=evidence,
                    reviewer_id=reviewer, confirmed=True)
        self.assertEqual(self.cards()[0]["lane"], "new")
        self.assertTrue(advance(self.dsn,q,action=Action.APPROVE,**args))
        self.assertTrue(advance(self.dsn,q,action=Action.START,**args))
        self.assertEqual(self.cards()[0]["lane"], "working")
        self.assertTrue(advance(self.dsn,q,action=Action.MEASURE,observed_at=int(time.time()),
                                measured_count=5,**args))
        card = self.cards()[0]
        self.assertEqual(card["lane"], "target_met")
        self.assertEqual(card["finance_status"], "unavailable")
        self.assertIsNone(card["direct_result_cents"])
        self.assertNotIn("PRIVATE_HYPOTHESIS",str(card))
        self.assertNotIn("private:board",str(card))

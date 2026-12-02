"""Distinct successful trials count once, misses never award points."""
import time
import unittest
from hashlib import sha256
from uuid import uuid4
from database_fixture import DSN,DatabaseFixture
from penny.business.store import stage
from penny.business.state import Action,Category,Metric
from penny.business.review import advance
from penny.business.performance_rank import link_trial,ranked


@unittest.skipUnless(DSN,"disposable PostgreSQL not configured")
class BusinessRankTests(DatabaseFixture):
    def test_repeatable_success_and_miss(self):
        reviewer=uuid4()
        evidence=b"synthetic rank observation"
        def create(title):
            return stage(self.dsn,source_ref=str(uuid4()),category=Category.DIGITAL_PRODUCT,
                         title=title,hypothesis="Test",metric=Metric.PROTOTYPE_CHECKS_PASSED,
                         target=2,duration_seconds=600,additional_cash_cents=0,
                         evidence_ref="private:rank",evidence=evidence,reviewer_id=reviewer,
                         review_until=int(time.time())+3600).entry_id
        def finish(q,count):
            args=dict(expected_proposal_sha256=sha256(evidence).hexdigest(),
                      evidence_ref="private:rank",evidence=evidence,reviewer_id=reviewer,confirmed=True)
            for a in (Action.APPROVE,Action.START):
                self.assertTrue(advance(self.dsn,q,action=a,**args))
            self.assertTrue(advance(self.dsn,q,action=Action.MEASURE,
                            observed_at=int(time.time()),measured_count=count,**args))
            self.assertFalse(advance(self.dsn,q,action=Action.MEASURE,
                             observed_at=int(time.time()),measured_count=count,**args))
        root=create("Stickers")
        finish(root,2)
        for count in (3,0):
            child=create("Sticker trial")
            self.assertTrue(link_trial(self.dsn,child,root,reviewer_id=reviewer,confirmed=True))
            finish(child,count)
        other=create("Other business")
        finish(other,2)
        rows=ranked(self.dsn)
        self.assertEqual(rows[0]["root_id"],root)
        self.assertEqual(rows[0]["score"],2)
        self.assertEqual(rows[0]["missed"],1)
        self.assertEqual(rows[0]["trials"],3)
        self.assertEqual(rows[1]["score"],1)
